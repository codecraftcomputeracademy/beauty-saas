"""Safe baseline: synthetic configuration and no database connections.

Existing seeded DB scripts are outside default testpaths until converted to
disposable fixtures. Explicitly selecting one still cannot access the salon DB.
"""

import os
import sys
import tempfile

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine


def deny_database_connection(*args, **kwargs):
    raise RuntimeError(
        "Database connections are disabled in the safe test suite. "
        "Convert this test to isolated fixtures before enabling integration coverage."
    )


def pytest_configure(config):
    if "app.core.config" in sys.modules or "app.database" in sys.modules:
        raise pytest.UsageError("Run tests in a fresh process before importing application settings")
    config._phase0_environment = os.environ.copy()
    config._phase0_storage = tempfile.TemporaryDirectory(prefix="beauty-test-storage-")
    os.environ.update({
        "APP_ENV": "test",
        "POSTGRES_DB": "beauty_saas_test_disabled",
        "POSTGRES_USER": "synthetic_test_user",
        "POSTGRES_PASSWORD": "synthetic-test-password",
        "POSTGRES_HOST": "127.0.0.1",
        "POSTGRES_PORT": "1",
        "JWT_SECRET_KEY": "synthetic-test-key-not-for-production-00000000",
        "JWT_ALGORITHM": "HS256",
        "JWT_ACCESS_TOKEN_EXPIRE_MINUTES": "30",
        "DATABASE_ECHO": "false",
        "DATABASE_CONNECT_TIMEOUT_SECONDS": "1",
        "DATABASE_POOL_TIMEOUT_SECONDS": "1",
        "READINESS_TIMEOUT_SECONDS": "1",
        "ALLOWED_HOSTS": '["*"]',
        "DATABASE_POOL_SIZE": "5",
        "DATABASE_MAX_OVERFLOW": "10",
        "DATABASE_STATEMENT_TIMEOUT_MS": "30000",
        "DATABASE_LOCK_TIMEOUT_MS": "5000",
        "DATABASE_IDLE_TRANSACTION_TIMEOUT_MS": "60000",
        "CORS_ORIGINS": '["http://localhost:5173","http://test-beauty.localhost:5173"]',
        "FILE_STORAGE_ROOT": config._phase0_storage.name,
        "FILE_STORAGE_BACKEND": "local",
    })
    # Registered before collection/imports, so even import-time SQL is blocked.
    event.listen(Engine, "do_connect", deny_database_connection)


def pytest_unconfigure(config):
    if event.contains(Engine, "do_connect", deny_database_connection):
        event.remove(Engine, "do_connect", deny_database_connection)
    if hasattr(config, "_phase0_storage"):
        config._phase0_storage.cleanup()
    if hasattr(config, "_phase0_environment"):
        os.environ.clear()
        os.environ.update(config._phase0_environment)


def pytest_report_header(config):
    return "Safe baseline: synthetic settings; DB connections blocked; seeded legacy scripts excluded by testpaths"
