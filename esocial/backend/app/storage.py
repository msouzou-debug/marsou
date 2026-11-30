"""File storage: a local folder in dev, MinIO (S3 API) on the server."""
import os
import shutil
import uuid
from typing import BinaryIO, Iterator

from .config import settings

CHUNK = 1024 * 1024


class LocalStorage:
    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)

    def _path(self, key: str) -> str:
        p = os.path.abspath(os.path.join(self.root, key))
        if not p.startswith(self.root + os.sep):
            raise ValueError("bad key")
        return p

    def put(self, key: str, fileobj: BinaryIO, mime: str = "") -> None:
        p = self._path(key)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as out:
            shutil.copyfileobj(fileobj, out, CHUNK)

    def stream(self, key: str) -> Iterator[bytes]:
        with open(self._path(key), "rb") as f:
            while chunk := f.read(CHUNK):
                yield chunk

    def delete(self, key: str) -> None:
        try:
            os.remove(self._path(key))
        except FileNotFoundError:
            pass


class S3Storage:
    def __init__(self):
        import boto3

        self.bucket = settings.s3_bucket
        self.s3 = boto3.client("s3", endpoint_url=settings.s3_endpoint or None,
                               aws_access_key_id=settings.s3_access_key, aws_secret_access_key=settings.s3_secret_key)
        try:
            self.s3.head_bucket(Bucket=self.bucket)
        except Exception:
            self.s3.create_bucket(Bucket=self.bucket)

    def put(self, key, fileobj, mime=""):
        self.s3.upload_fileobj(fileobj, self.bucket, key, ExtraArgs={"ContentType": mime} if mime else None)

    def stream(self, key):
        body = self.s3.get_object(Bucket=self.bucket, Key=key)["Body"]
        yield from body.iter_chunks(CHUNK)

    def delete(self, key):
        self.s3.delete_object(Bucket=self.bucket, Key=key)


_store = None


def store():
    global _store
    if _store is None:
        _store = S3Storage() if settings.storage == "s3" else LocalStorage(settings.storage_dir)
    return _store


def new_key(unit: str, filename: str, prefix: str = "assets") -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    ext = "".join(c for c in ext if c.isalnum())[:8] or "bin"
    return f"{prefix}/{unit}/{uuid.uuid4().hex}.{ext}"
