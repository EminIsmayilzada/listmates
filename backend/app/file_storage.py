"""Where uploaded files (images, PDFs) are kept: GridFS in MongoDB (issue #3).

Routes get the storage through the get_file_storage() dependency, so tests can swap in
MemoryFileStorage (mongomock has no GridFS) with app.dependency_overrides.
"""
import io
from dataclasses import dataclass
from typing import AsyncIterator, Protocol

from bson import ObjectId
from gridfs.errors import NoFile

from app import db
from app.config import settings

MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB
BUCKET_NAME = "files"  # collections files.files and files.chunks


@dataclass
class StoredFile:
    file_id: str
    filename: str
    content_type: str
    length: int
    owner_id: str
    chunks: AsyncIterator[bytes]  # the content, read as it is sent


class FileStorage(Protocol):
    async def save(self, data: bytes, filename: str, content_type: str, owner_id: str) -> str:
        """Store the file and return its ID (24 hexadecimal characters)."""

    async def open(self, file_id: str) -> StoredFile | None:
        """The file, or None if there is none with this ID."""


class GridFsStorage:
    def __init__(self, database):
        from motor.motor_asyncio import AsyncIOMotorGridFSBucket

        self.bucket = AsyncIOMotorGridFSBucket(database, bucket_name=BUCKET_NAME)

    async def save(self, data: bytes, filename: str, content_type: str, owner_id: str) -> str:
        file_id = await self.bucket.upload_from_stream(
            filename, io.BytesIO(data), metadata={"ownerId": owner_id, "contentType": content_type})
        return str(file_id)

    async def open(self, file_id: str) -> StoredFile | None:
        try:
            stream = await self.bucket.open_download_stream(ObjectId(file_id))
        except NoFile:
            return None
        metadata = stream.metadata or {}

        async def chunks() -> AsyncIterator[bytes]:
            while chunk := await stream.readchunk():
                yield chunk

        return StoredFile(file_id=file_id, filename=stream.filename or "file",
                          content_type=metadata.get("contentType", "application/octet-stream"),
                          length=stream.length, owner_id=metadata.get("ownerId", ""), chunks=chunks())


class MemoryFileStorage:
    """Keeps files in a dict. For tests only."""

    def __init__(self):
        self.files: dict[str, dict] = {}

    async def save(self, data: bytes, filename: str, content_type: str, owner_id: str) -> str:
        file_id = str(ObjectId())
        self.files[file_id] = {"data": data, "filename": filename, "contentType": content_type,
                               "ownerId": owner_id}
        return file_id

    async def open(self, file_id: str) -> StoredFile | None:
        found = self.files.get(file_id)
        if found is None:
            return None

        async def chunks() -> AsyncIterator[bytes]:
            yield found["data"]

        return StoredFile(file_id=file_id, filename=found["filename"], content_type=found["contentType"],
                          length=len(found["data"]), owner_id=found["ownerId"], chunks=chunks())


def get_file_storage() -> FileStorage:
    """FastAPI dependency: GridFS on the database app/db.py connected."""
    return GridFsStorage(db.client[settings.MONGODB_DB])


# File types we accept, recognised from their first bytes (never from the name or the type the
# browser sends, so an HTML page can't be uploaded as "image/png").
def sniff_content_type(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None
