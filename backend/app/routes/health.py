"""GET /health: is the API up and can it reach MongoDB? Used by Kubernetes probes and Uptime Kuma."""
import logging

from fastapi import APIRouter, Request

from app import db
from app.envelope import service_unavailable, success

logger = logging.getLogger("listmates")

router = APIRouter(tags=["health"])


@router.get("/health", summary="Health check (no sign-in needed)")
async def health(request: Request):
    try:
        await db.ping_db()
    except Exception as error:  # any failure, including the timeout, means "down"
        logger.warning("Health check: database ping failed (%s)", type(error).__name__)
        raise service_unavailable() from None
    return success({"status": "ok", "db": "ok", "version": request.app.version},
                   "ListMates API is healthy.")
