
import asyncio
import io
import tempfile
from uuid import uuid4

from PIL import Image

from app.infrastructure.storage.local import (
    LocalStorage,
    MAX_IMAGE_SIZE,
)


def create_test_image(format_name: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (2, 2), color="white").save(
        buffer,
        format=format_name,
    )
    return buffer.getvalue()


async def main():
    organization_a = uuid4()
    organization_b = uuid4()

    with tempfile.TemporaryDirectory() as directory:
        storage = LocalStorage(directory)
        png = create_test_image()

        # Save into the correct organization and category.
        file_key = await storage.save_image(
            organization_a,
            "employees",
            png,
        )

        assert file_key.startswith(
            f"organizations/{organization_a}/employees/"
        )
        assert file_key.endswith(".png")
        print("PASS: Image saved under organization/category")

        assert await storage.exists(organization_a, file_key)
        print("PASS: Stored image exists")

        # Another organization cannot use this key.
        try:
            await storage.exists(organization_b, file_key)
        except ValueError:
            pass
        else:
            raise AssertionError("Cross-organization access was accepted")

        print("PASS: Cross-organization access rejected")

        # Unsupported categories are rejected.
        try:
            await storage.save_image(
                organization_a,
                "../other",
                png,
            )
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid category was accepted")

        print("PASS: Invalid category rejected")

        # Invalid, corrupted, and empty images are rejected.
        for invalid_content in (
            b"not an image",
            b"\x89PNG\r\n\x1a\ncorrupted image data",
            b"",
        ):
            try:
                await storage.save_image(
                    organization_a,
                    "services",
                    invalid_content,
                )
            except ValueError:
                pass
            else:
                raise AssertionError("Invalid image was accepted")

        print("PASS: Invalid/corrupted/empty images rejected")

        # Enforce maximum file size.
        try:
            await storage.save_image(
                organization_a,
                "services",
                b"x" * (MAX_IMAGE_SIZE + 1),
            )
        except ValueError:
            pass
        else:
            raise AssertionError("Oversized image was accepted")

        print("PASS: Oversized image rejected")

        # Reject path traversal and malformed keys.
        for invalid_key in (
            "../outside.png",
            f"organizations/{organization_a}/employees/../secret.png",
            f"organizations/{organization_b}/employees/{'a' * 32}.png",
        ):
            try:
                await storage.exists(organization_a, invalid_key)
            except ValueError:
                pass
            else:
                raise AssertionError(
                    f"Invalid storage key was accepted: {invalid_key}"
                )

        print("PASS: Invalid and cross-organization keys rejected")

        # Delete the stored file.
        await storage.delete(organization_a, file_key)
        assert not await storage.exists(organization_a, file_key)

        # Repeated deletion is harmless.
        await storage.delete(organization_a, file_key)
        print("PASS: Delete and repeated delete")

    print("\nAll organization-scoped storage tests passed.")


if __name__ == "__main__":
    asyncio.run(main())
