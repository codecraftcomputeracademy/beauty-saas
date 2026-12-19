"""Operational probes; no tenant data, credentials or schema mutation."""

import asyncio
from functools import lru_cache

from alembic.config import Config
from alembic.script import ScriptDirectory

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.core.config import BASE_DIR, settings
from app.database import engine


router = APIRouter(tags=["Health"])


class SchemaNotReady(Exception):
    """Installed schema and packaged application do not describe one release."""


@lru_cache(maxsize=1)
def expected_schema_heads() -> tuple[str, ...]:
    scripts = ScriptDirectory.from_config(Config(str(BASE_DIR / "backend" / "alembic.ini")))
    heads = tuple(sorted(scripts.get_heads()))
    if len(heads) != 1:
        raise SchemaNotReady()
    return heads


async def require_current_schema(db: AsyncConnection | AsyncSession) -> None:
    """Use the caller's connection so login and readiness check the same release."""
    try:
        installed = tuple(sorted(await db.scalars(text("SELECT version_num FROM public.alembic_version"))))
    except ProgrammingError as exc:
        if getattr(exc.orig, "sqlstate", None) != "42P01":  # undefined table
            raise
        raise SchemaNotReady() from exc
    if installed != expected_schema_heads():
        raise SchemaNotReady()


async def check_database_ready() -> None:
    async with engine.connect() as connection:
        async with connection.begin():
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            await connection.execute(text("SELECT 1"))
            await require_current_schema(connection)


@router.get("/health")
def health_check():
    # Existing liveness contract stays compatible and never depends on the DB.
    return {"status": "ok"}


@router.get("/health/ready", responses={503: {"description": "Database unavailable"}})
async def readiness_check():
    try:
        await asyncio.wait_for(check_database_ready(), timeout=settings.readiness_timeout_seconds)
    except SchemaNotReady:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "checks": {"database": "ok", "schema": "incompatible"}},
            headers={"Cache-Control": "no-store"},
        )
    except Exception:
        # Connection exceptions can contain hostnames, credentials and SQL.
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "checks": {"database": "unavailable"}},
            headers={"Cache-Control": "no-store"},
        )
    return JSONResponse(
        content={"status": "ready", "checks": {"database": "ok", "schema": "ok"}},
        headers={"Cache-Control": "no-store"},
    )
