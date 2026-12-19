
from pathlib import Path
from app.core.config import settings

from app.infrastructure.storage.base import StorageBackend
from app.infrastructure.storage.local import LocalStorage


def create_storage_backend(
    backend: str | None = None,
    root: str | Path | None = None,
) -> StorageBackend:
    """Create the configured storage provider."""

    backend_name = (
        backend or settings.file_storage_backend
    ).strip().lower()

    if backend_name == "local":
        return LocalStorage(root=root)

    raise ValueError(
        f"Unsupported storage backend: {backend_name}"
    )
