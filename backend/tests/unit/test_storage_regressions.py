from pathlib import Path
import runpy

import pytest


@pytest.mark.asyncio
@pytest.mark.parametrize("filename", ["test_local_storage.py", "test_storage_factory.py", "test_employee_document_storage.py"])
async def test_existing_storage_scenarios_use_temporary_files(filename):
    # These existing scenarios use temporary directories but were main() scripts,
    # so normal pytest discovery previously did not execute their assertions.
    namespace = runpy.run_path(str(Path(__file__).resolve().parents[1] / filename))
    await namespace["main"]()
