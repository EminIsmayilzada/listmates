"""The AI monthly report (issue #22). Everyone sees only their own reports."""
from fastapi import APIRouter, Depends, Query

from app import store
from app.auth import get_current_user
from app.envelope import report_not_found, success, validation_error
from app.report_stats import current_month, last_month, parse_month
from app.reports import generate_report

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])

MONTH_MESSAGE = "month must look like 2026-11."


def check_month(month: str) -> None:
    try:
        parse_month(month)
    except ValueError:
        raise validation_error([{"field": "month", "message": MONTH_MESSAGE}]) from None


@router.post("/generate", summary="Generate (or regenerate) your monthly report now")
async def generate(
    user: dict = Depends(get_current_user),
    month: str | None = Query(None, description="YYYY-MM (Baku time). Default: last month."),
):
    month = last_month() if month is None else month
    check_month(month)
    if month > current_month():  # "YYYY-MM" strings sort like the months they name
        raise validation_error([{"field": "month", "message": "month cannot be in the future."}])

    existed = await store.report_exists(user["id"], month)
    report = store.report_to_api(await generate_report(user["id"], month))
    message = f"Report for {month} {'regenerated' if existed else 'generated'}."
    if report["ai"] is None:
        message += " The AI summary isn't available right now; your numbers are below. Try again later."
    if existed:
        return success(report, message)
    return success(report, message, status_code=201, headers={"Location": f"/api/v1/reports/{month}"})


@router.get("", summary="List your monthly reports, newest first")
async def list_reports(user: dict = Depends(get_current_user)):
    found = await store.list_reports(user["id"])
    noun = "report" if len(found) == 1 else "reports"
    return success(found, f"Found {len(found)} {noun}.")


@router.get("/{month}", summary="Get one of your monthly reports")
async def get_report(month: str, user: dict = Depends(get_current_user)):
    check_month(month)
    report = await store.get_report(user["id"], month)
    if report is None:
        raise report_not_found(month)
    return success(report, "Report found.")
