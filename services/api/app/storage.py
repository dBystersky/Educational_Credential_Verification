"""Upload validation and persistence to the shared uploads volume."""

import hashlib
import os
import uuid

import aiofiles
from fastapi import HTTPException, UploadFile, status

from app.config import get_settings

CHUNK = 1024 * 1024


class StoredFile:
    def __init__(self, document_id: str, path: str, size: int, sha256: str) -> None:
        self.document_id = document_id
        self.path = path
        self.size = size
        self.sha256 = sha256


async def save_upload(upload: UploadFile, analysis_id: str) -> StoredFile:
    settings = get_settings()

    if upload.content_type not in settings.allowed_content_types:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"'{upload.content_type}' is not accepted. Allowed: "
                + ", ".join(settings.allowed_content_types)
            ),
        )

    document_id = uuid.uuid4().hex
    directory = os.path.join(settings.upload_dir, analysis_id)
    os.makedirs(directory, exist_ok=True)
    extension = os.path.splitext(upload.filename or "")[1][:10]
    path = os.path.join(directory, f"{document_id}{extension}")

    digest = hashlib.sha256()
    size = 0
    async with aiofiles.open(path, "wb") as out:
        while chunk := await upload.read(CHUNK):
            size += len(chunk)
            if size > settings.max_upload_bytes:
                await out.close()
                os.remove(path)
                raise HTTPException(
                    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=(
                        f"'{upload.filename}' exceeds the "
                        f"{settings.max_upload_bytes // (1024 * 1024)} MB limit."
                    ),
                )
            digest.update(chunk)
            await out.write(chunk)

    if size == 0:
        os.remove(path)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Empty file uploaded.")

    return StoredFile(document_id, path, size, digest.hexdigest())
