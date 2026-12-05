"""Object storage abstraction: local filesystem (dev) or S3-compatible (MinIO, Scaleway, AWS…).

Keys are always prefixed by the tenant id, so one tenant's files can never be addressed by another
(the key is never taken from user input: it is built server-side from tenant id + random uuid).
"""

import hashlib
import mimetypes
import re
import uuid
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings
from app.core.errors import ValidationFailed

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".csv",
    ".txt",
    ".odt",
    ".ods",
}


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...


class LocalStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if not p.is_relative_to(self.root):
            raise ValidationFailed("Clé de stockage invalide")
        return p

    def put(self, key: str, data: bytes, content_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()


class S3Storage:
    def __init__(self) -> None:
        import boto3  # imported lazily: only needed when STORAGE_BACKEND=s3

        s = get_settings()
        if not s.s3_bucket:
            raise RuntimeError("S3_BUCKET doit être défini quand STORAGE_BACKEND=s3")
        self.bucket = s.s3_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=s.s3_endpoint_url,
            region_name=s.s3_region,
            aws_access_key_id=s.s3_access_key,
            aws_secret_access_key=s.s3_secret_key,
        )

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket, Key=key, Body=data, ContentType=content_type, ServerSideEncryption="AES256"
        )

    def get(self, key: str) -> bytes:
        return bytes(self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read())


def get_storage() -> Storage:
    s = get_settings()
    return S3Storage() if s.storage_backend == "s3" else LocalStorage(s.storage_local_path)


def safe_filename(name: str) -> str:
    base = Path(name or "fichier").name
    base = re.sub(r"[^\w.\- ]", "_", base, flags=re.UNICODE).strip() or "fichier"
    return base[:200]


def validate_upload(filename: str, data: bytes) -> tuple[str, str, str]:
    """Return (safe_filename, content_type, sha256) or raise."""
    s = get_settings()
    name = safe_filename(filename)
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationFailed(
            f"Type de fichier non autorisé ({ext or 'sans extension'})", details={"allowed": sorted(ALLOWED_EXTENSIONS)}
        )
    if not data:
        raise ValidationFailed("Fichier vide")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise ValidationFailed(f"Fichier trop volumineux (max {s.max_upload_mb} Mo)")
    content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return name, content_type, hashlib.sha256(data).hexdigest()


def new_key(tenant_id: uuid.UUID, filename: str) -> str:
    return f"{tenant_id}/documents/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"
