import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location("authorization_rehearsal", Path(__file__).resolve().parents[2] / "scripts/diagnostics/check_authorization.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


@pytest.mark.parametrize("key,value", [
    ("BEAUTY_REHEARSAL_ID", ""),
    ("APP_ENV", "production"),
    ("POSTGRES_HOST", "salon-db"),
    ("POSTGRES_DB", "beauty_saas"),
    ("POSTGRES_USER", "salon_admin"),
])
def test_rehearsal_refuses_non_disposable_configuration_before_importing_database(monkeypatch, key, value):
    settings = {"BEAUTY_REHEARSAL_ID": "a" * 32, "APP_ENV": "test", "POSTGRES_HOST": "127.0.0.1", "POSTGRES_DB": "phase0_rehearsal", "POSTGRES_USER": "phase0"}
    settings[key] = value
    for name, setting in settings.items():
        monkeypatch.setenv(name, setting)
    with pytest.raises(RuntimeError, match="disposable Phase 1"):
        runner.validate_environment()
