"""Image and PDF uploads, kept in GridFS (issue #3). At most 10 MB; any signed-in user can open a
file by its ID (they are linked from notes, which have their own visibility checks)."""
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from starlette.datastructures import UploadFile

from app.auth import get_current_user
from app.envelope import file_not_found, file_too_large, success, unsupported_file_type, validation_error
from app.file_storage import MAX_FILE_BYTES, FileStorage, get_file_storage, sniff_content_type
from app.validation import check_object_id

router = APIRouter(prefix="/api/v1/files", tags=["files"])

READ_CHUNK_BYTES = 1024 * 1024
MULTIPART_OVERHEAD_BYTES = 64 * 1024  # boundaries and part headers around the file
MAX_FILENAME_LENGTH = 100

UPLOAD_BODY_DOCS = {"requestBody": {"required": True, "content": {"multipart/form-data": {
    "schema": {"type": "object", "required": ["file"], "properties": {
        "file": {"type": "string", "format": "binary",
                 "description": "PNG, JPEG, GIF, WebP or PDF, at most 10 MB."}}}}}}}


def clean_filename(name: str | None) -> str:
    """The last part of the name, without control characters, at most 100 characters."""
    name = re.split(r"[\\/]", name or "")[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return name[:MAX_FILENAME_LENGTH] or "file"


async def read_limited(upload: UploadFile) -> bytes:
    """The whole upload, or 413 as soon as it passes MAX_FILE_BYTES."""
    data = bytearray()
    while chunk := await upload.read(READ_CHUNK_BYTES):
        data += chunk
        if len(data) > MAX_FILE_BYTES:
            raise file_too_large()
    return bytes(data)


@router.post("", status_code=201, summary="Upload an image or PDF (max 10 MB)", openapi_extra=UPLOAD_BODY_DOCS)
async def upload_file(request: Request, user: dict = Depends(get_current_user),
                      storage: FileStorage = Depends(get_file_storage)):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_FILE_BYTES + MULTIPART_OVERHEAD_BYTES:
        raise file_too_large()  # don't read a body that is clearly too big
    try:
        form = await request.form()
    except Exception:  # not valid multipart
        raise validation_error([{"field": "file", "message": "Send the file as multipart/form-data."}]) from None
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        raise validation_error([{"field": "file", "message": "file is required (multipart/form-data)."}])
    data = await read_limited(upload)
    content_type = sniff_content_type(data)
    if content_type is None:
        raise unsupported_file_type()
    file_id = await storage.save(data, clean_filename(upload.filename), content_type, user["id"])
    url = f"/api/v1/files/{file_id}"
    return success({"fileId": file_id, "url": url, "contentType": content_type, "size": len(data)},
                   "File uploaded.", status_code=201, headers={"Location": url})


@router.get("/{file_id}", summary="Open an uploaded file", response_class=StreamingResponse)
async def get_file(file_id: str, user: dict = Depends(get_current_user),
                   storage: FileStorage = Depends(get_file_storage)):
    check_object_id(file_id, "fileId", "File")
    found = await storage.open(file_id)
    if found is None:
        raise file_not_found(file_id)
    headers = {
        "Content-Length": str(found.length),
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(found.filename)}",
        "X-Content-Type-Options": "nosniff",  # the browser must use our Content-Type
        "Cache-Control": "private, max-age=86400",
    }
    return StreamingResponse(found.chunks, media_type=found.content_type, headers=headers)
