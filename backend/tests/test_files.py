"""Image and PDF uploads (issue #3). GridFS is replaced by MemoryFileStorage: mongomock has none."""
import pytest

from app.file_storage import MAX_FILE_BYTES, MemoryFileStorage, get_file_storage, sniff_content_type
from app.main import app
from app.routes.files import clean_filename
from tests.conftest import auth

URL = "/api/v1/files"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100
GIF = b"GIF89a" + b"\x00" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 100
PDF = b"%PDF-1.7\n" + b"\x00" * 100


@pytest.fixture
def storage(client):
    fake = MemoryFileStorage()
    app.dependency_overrides[get_file_storage] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_file_storage, None)


def upload(client, data, name="photo.png", content_type="image/png", who="a"):
    return client.post(URL, files={"file": (name, data, content_type)}, headers=auth(who))


@pytest.mark.parametrize("data, content_type", [
    (PNG, "image/png"), (JPEG, "image/jpeg"), (GIF, "image/gif"), (WEBP, "image/webp"), (PDF, "application/pdf"),
])
def test_upload_and_download(client, storage, data, content_type):
    response = upload(client, data, content_type="application/octet-stream")
    assert response.status_code == 201
    body = response.json()["data"]
    assert body["url"] == f"{URL}/{body['fileId']}"
    assert body["contentType"] == content_type
    assert body["size"] == len(data)
    assert response.headers["Location"] == body["url"]
    assert storage.files[body["fileId"]]["ownerId"] == "user-a"

    download = client.get(body["url"], headers=auth("b"))
    assert download.status_code == 200
    assert download.content == data
    assert download.headers["content-type"] == content_type
    assert download.headers["x-content-type-options"] == "nosniff"
    assert download.headers["content-disposition"] == "inline; filename*=UTF-8''photo.png"


def test_html_named_png_is_rejected(client, storage):
    response = upload(client, b"<html><script>alert(1)</script></html>", name="x.png")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"
    assert storage.files == {}


def test_too_large_is_413(client, storage):
    response = upload(client, PNG + b"\x00" * MAX_FILE_BYTES)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert storage.files == {}


def test_exactly_10_mb_is_fine(client, storage):
    data = PNG + b"\x00" * (MAX_FILE_BYTES - len(PNG))
    assert upload(client, data).status_code == 201


def test_missing_file_is_400(client, storage):
    response = client.post(URL, data={"other": "x"}, headers=auth("a"))
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "file"


def test_json_body_is_400(client, storage):
    assert client.post(URL, json={"file": "x"}, headers=auth("a")).status_code == 400


def test_upload_needs_sign_in(client, storage):
    assert client.post(URL, files={"file": ("a.png", PNG, "image/png")}).status_code == 401
    assert storage.files == {}


def test_download_needs_sign_in(client, storage):
    file_id = upload(client, PNG).json()["data"]["fileId"]
    assert client.get(f"{URL}/{file_id}").status_code == 401


def test_unknown_file_is_404(client, storage):
    response = client.get(f"{URL}/{'a' * 24}", headers=auth("a"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "FILE_NOT_FOUND"


def test_bad_file_id_is_400(client, storage):
    assert client.get(f"{URL}/nope", headers=auth("a")).status_code == 400


@pytest.mark.parametrize("name, cleaned", [
    ("photo.png", "photo.png"), ("C:\\Users\\me\\cat.jpg", "cat.jpg"), ("../../etc/passwd", "passwd"),
    ("", "file"), (None, "file"), ("a\nb.pdf", "ab.pdf"), ("x" * 200, "x" * 100),
])
def test_clean_filename(name, cleaned):
    assert clean_filename(name) == cleaned


def test_sniff_unknown():
    assert sniff_content_type(b"") is None
    assert sniff_content_type(b"RIFF\x00\x00\x00\x00WAVE") is None
