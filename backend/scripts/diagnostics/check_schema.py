"""Read-only model/migration reconciliation. Never generates or applies DDL."""

import asyncio
import json
from pathlib import Path
import sys

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text

BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))

import app.model_registry  # noqa: E402,F401
from app.database import engine  # noqa: E402
from app.models.base import Base  # noqa: E402


def inspect_schema(connection):
    context = MigrationContext.configure(connection, opts={"compare_type": True, "compare_server_default": False})
    changes = compare_metadata(context, Base.metadata)
    summary = []
    for group in changes:
        for change in group if isinstance(group, list) else [group]:
            # Report schema object names only, not SQL values, rows or connection details.
            names = [value for value in change[1:4] if isinstance(value, str)]
            if len(change) > 1 and hasattr(change[1], "name"):
                names.append(change[1].name)
                table = getattr(change[1], "table", None)
                if table is not None:
                    names.append(table.name)
            summary.append({"change": change[0], "objects": names})
    return {"database_heads": list(context.get_current_heads()), "differences": summary}


async def run_check():
    async with engine.connect() as connection:
        async with connection.begin():
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            await connection.execute(text("SET LOCAL statement_timeout = '10s'"))
            return await connection.run_sync(inspect_schema)


async def main() -> int:
    scripts = ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))
    try:
        result = await asyncio.wait_for(run_check(), timeout=30)
        result["source_heads"] = scripts.get_heads()
        result["registered_tables"] = len(Base.metadata.tables)
        result["status"] = "pass" if result["database_heads"] == result["source_heads"] and not result["differences"] else "drift"
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "pass" else 2
    except Exception as exc:
        print(json.dumps({"status": "unverified", "error_type": type(exc).__name__}))
        return 1
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
