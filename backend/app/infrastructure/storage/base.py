
from abc import ABC, abstractmethod
from uuid import UUID


class StorageBackend(ABC):
    @abstractmethod
    async def save_image(
        self,
        organization_id: UUID | str,
        category: str,
        content: bytes,
    ) -> str:
        raise NotImplementedError

    @abstractmethod
    async def read_image(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> tuple[bytes, str]:
        """Return image bytes and MIME type.

        Raise FileNotFoundError if the image does not exist.
        """
        raise NotImplementedError

    @abstractmethod
    async def save_document(
        self,
        organization_id: UUID | str,
        content: bytes,
        extension: str,
    ) -> str:
        raise NotImplementedError

    @abstractmethod
    async def read_document(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> bytes:
        raise NotImplementedError

    @abstractmethod
    async def delete(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def exists(
        self,
        organization_id: UUID | str,
        file_key: str,
    ) -> bool:
        raise NotImplementedError
