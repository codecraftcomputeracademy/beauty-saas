
import asyncio
import io
import os
import re
import uuid
import warnings
from pathlib import Path
from uuid import UUID

from PIL import Image, UnidentifiedImageError
from app.infrastructure.storage.base import StorageBackend

MAX_IMAGE_SIZE = 5 * 1024 * 1024

ALLOWED_CATEGORIES = {
    "employees",
    "services",
    "service-categories",
    "employee-documents",
    "organization-branding",
}

ALLOWED_FORMATS = {
    "JPEG": "jpg",
    "PNG": "png",
    "WEBP": "webp",
}

FILE_NAME_PATTERN = re.compile(
    r"^[0-9a-f]{32}\.(jpg|png|webp|pdf|docx|xlsx|txt)$"
)

def _normalize_organization_id(organization_id: UUID | str) -> str:
    try:
        return str(UUID(str(organization_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid organization ID") from exc

class LocalStorage(StorageBackend):
    """Store validated images in organization-specific directories."""

    def __init__(self, root: str | Path | None = None):
        configured_root = root or os.getenv(
            "FILE_STORAGE_ROOT",
            "var/uploads",
        )
        self.root = Path(configured_root).resolve()

    @staticmethod
    def _get_extension(content: bytes) -> str:
        if not content:
            raise ValueError("Image cannot be empty")

        if len(content) > MAX_IMAGE_SIZE:
            raise ValueError("Image must not exceed 5 MB")

        try:
            with warnings.catch_warnings():
                warnings.simplefilter(
                    "error",
                    Image.DecompressionBombWarning,
                )

                with Image.open(io.BytesIO(content)) as image:
                    image_format = image.format

                    if image_format not in ALLOWED_FORMATS:
                        raise ValueError(
                            "Only JPEG, PNG, and WebP images are supported"
                        )

                    image.verify()

                # verify() checks file structure; load() decodes pixels.
                with Image.open(io.BytesIO(content)) as image:
                    image.load()

        except (
            UnidentifiedImageError,
            OSError,
            SyntaxError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ) as exc:
            raise ValueError("Invalid or unsafe image file") from exc

        return ALLOWED_FORMATS[image_format]

    def _resolve_key(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> Path:
        org_id = _normalize_organization_id(organization_id)

        if not isinstance(file_key, str) or "\\" in file_key:
            raise ValueError("Invalid storage key")

        parts = file_key.split("/")

        if len(parts) != 4 or parts[0] != "organizations":
            raise ValueError("Invalid storage key")

        _, key_org_id, category, filename = parts

        if key_org_id != org_id:
            raise ValueError(
                "Storage key does not belong to this organization"
            )

        if category not in ALLOWED_CATEGORIES:
            raise ValueError("Invalid image category")

        if not FILE_NAME_PATTERN.fullmatch(filename):
            raise ValueError("Invalid storage filename")

        path = (self.root / Path(*parts)).resolve()

        if not path.is_relative_to(self.root):
            raise ValueError("Invalid storage key")

        return path

    async def save_image(
        self,
        organization_id: UUID | str,
        category: str,
        content: bytes,
    ) -> str:
        org_id = _normalize_organization_id(organization_id)

        if category not in ALLOWED_CATEGORIES:
            raise ValueError("Invalid image category")

        extension = self._get_extension(content)
        filename = f"{uuid.uuid4().hex}.{extension}"

        file_key = (
            f"organizations/{org_id}/{category}/{filename}"
        )
        destination = self._resolve_key(org_id, file_key)

        def write_file() -> None:
            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )
            with destination.open("xb") as file:
                file.write(content)

        await asyncio.to_thread(write_file)
        return file_key

    async def save_document(
        self,
        organization_id: UUID | str,
        content: bytes,
        extension: str,
    ) -> str:
        org_id = _normalize_organization_id(organization_id)
        allowed_extensions = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx", ".xlsx", ".txt"}
        extension = extension.lower()
        if extension == ".jpeg":
            extension = ".jpg"
        if extension not in allowed_extensions:
            raise ValueError("Unsupported document type")
        if not content:
            raise ValueError("Document cannot be empty")
        if len(content) > 10 * 1024 * 1024:
            raise ValueError("Document must not exceed 10 MB")
        filename = f"{uuid.uuid4().hex}{extension}"
        key = f"organizations/{org_id}/employee-documents/{filename}"
        destination = self._resolve_key(org_id, key)
        def write_file() -> None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as file:
                file.write(content)
        await asyncio.to_thread(write_file)
        return key

    async def read_document(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> bytes:
        destination = self._resolve_key(organization_id, file_key)
        if destination.parent.name != "employee-documents":
            raise ValueError("Storage key is not an employee document")
        return await asyncio.to_thread(destination.read_bytes)

    async def delete(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> None:
        destination = self._resolve_key(organization_id, file_key)

        def remove_file() -> None:
            try:
                destination.unlink()
            except FileNotFoundError:
                pass

        await asyncio.to_thread(remove_file)
    
    async def read_image(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> tuple[bytes, str]:
        destination = self._resolve_key(
            organization_id,
            file_key,
        )

        mime_types = {
            ".jpg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
        }

        content_type = mime_types.get(destination.suffix.lower())

        if content_type is None:
            raise ValueError("Unsupported image type")

        def read_file() -> bytes:
            return destination.read_bytes()

        content = await asyncio.to_thread(read_file)
        return content, content_type

    async def exists(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> bool:
        destination = self._resolve_key(organization_id, file_key)
        return await asyncio.to_thread(destination.is_file)
