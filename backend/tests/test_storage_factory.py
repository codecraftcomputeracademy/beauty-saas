
import asyncio
import os
import tempfile

from app.infrastructure.storage.factory import create_storage_backend
from app.infrastructure.storage.local import LocalStorage

async def main():
    with tempfile.TemporaryDirectory() as directory:
        # Explicit provider selection
        storage = create_storage_backend(
            backend="local",
            root=directory,
        )
        assert isinstance(storage, LocalStorage)
        print("PASS: Local provider selected")

        # Provider selection from environment
        previous_backend = os.environ.get("FILE_STORAGE_BACKEND")

        try:
            os.environ["FILE_STORAGE_BACKEND"] = "local"

            storage = create_storage_backend(root=directory)
            assert isinstance(storage, LocalStorage)
            print("PASS: Environment configuration works")
        finally:
            if previous_backend is None:
                os.environ.pop("FILE_STORAGE_BACKEND", None)
            else:
                os.environ["FILE_STORAGE_BACKEND"] = previous_backend

        # Unsupported providers should fail clearly
        try:
            create_storage_backend(backend="unknown")
        except ValueError:
            print("PASS: Unsupported provider rejected")
        else:
            raise AssertionError("Unsupported provider was accepted")

    print("\nAll storage factory tests passed.")


if __name__ == "__main__":
    asyncio.run(main())
