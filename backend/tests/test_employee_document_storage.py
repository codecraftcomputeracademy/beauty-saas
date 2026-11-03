import asyncio
import tempfile
from uuid import uuid4

from app.infrastructure.storage.local import LocalStorage


async def main():
    org = uuid4()
    other_org = uuid4()
    with tempfile.TemporaryDirectory() as directory:
        storage = LocalStorage(directory)
        content = b"%PDF-1.4\nEmployee document test\n"
        key = await storage.save_document(org, content, ".pdf")
        assert key.endswith(".pdf")
        assert await storage.read_document(org, key) == content
        try:
            await storage.read_document(other_org, key)
        except ValueError:
            pass
        else:
            raise AssertionError("Cross-organization document read was accepted")
        try:
            await storage.save_document(org, b"x", ".exe")
        except ValueError:
            pass
        else:
            raise AssertionError("Unsupported document type was accepted")
        await storage.delete(org, key)
        assert not await storage.exists(org, key)
    print("All employee document storage checks passed.")


if __name__ == "__main__":
    asyncio.run(main())
