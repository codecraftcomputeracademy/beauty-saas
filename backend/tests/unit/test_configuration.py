import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.core.config import Settings, settings


def test_database_url_preserves_reserved_characters_and_custom_endpoint():
    config = Settings(_env_file=None, postgres_password="p@ss:/%#?word", postgres_user="a@b", postgres_host="db.internal", postgres_port=5544, postgres_db="salon_test")
    parsed = make_url(config.database_url.render_as_string(hide_password=False))
    assert parsed.password == "p@ss:/%#?word"
    assert parsed.username == "a@b"
    assert (parsed.host, parsed.port, parsed.database) == ("db.internal", 5544, "salon_test")
    assert "p@ss" not in str(config.database_url)
    assert "p@ss" not in repr(config)


def test_old_config_import_is_the_same_settings_instance():
    from app.config import settings as legacy_settings
    assert legacy_settings is settings


def test_sql_logging_is_off_and_bind_parameters_are_hidden():
    from app.database import engine
    assert engine.echo is False
    assert engine.sync_engine.hide_parameters is True


@pytest.mark.parametrize("overrides", [
    {"app_env": "production", "database_echo": True},
    {"cors_origins": ["*"]},
    {"postgres_port": 0},
    {"readiness_timeout_seconds": 0},
])
def test_invalid_operational_configuration_is_rejected(overrides):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)


@pytest.mark.asyncio
async def test_safe_suite_blocks_actual_database_connections():
    from app.database import engine
    with pytest.raises(RuntimeError, match="Database connections are disabled"):
        async with engine.connect():
            pytest.fail("A database connection must never be opened by the safe suite")


def test_synthetic_settings_never_use_the_developer_database():
    assert settings.app_env == "test"
    assert settings.postgres_db == "beauty_saas_test_disabled"
    assert settings.postgres_port == 1
