import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


spec = importlib.util.spec_from_file_location("phase0_rehearsal", Path(__file__).resolve().parents[3] / "scripts/verify_phase0_environment.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


@pytest.mark.parametrize("binding", ["0.0.0.0:5432", "[::]:5432", "127.0.0.1:0", "127.0.0.1:65536", "127.0.0.1:5432\n0.0.0.0:5432"])
def test_rehearsal_rejects_public_or_invalid_port_bindings(binding):
    with pytest.raises(runner.CheckFailed):
        runner.published_port(binding)


def test_rehearsal_accepts_only_loopback_ephemeral_port():
    assert runner.published_port("127.0.0.1:55432\n") == "55432"


def test_cleanup_refuses_to_stop_a_container_with_another_ownership_label(monkeypatch):
    calls = []
    def fake(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout="another-run\n")
    monkeypatch.setattr(runner, "command", fake)
    with pytest.raises(runner.CheckFailed, match="ownership label mismatch"):
        runner.stop_owned_container("docker", "beauty-phase0-example", "this-run")
    assert len(calls) == 1
    assert calls[0][1] == "inspect"


def test_cleanup_stops_only_the_owned_container(monkeypatch):
    calls = []
    def fake(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout="this-run\n")
    monkeypatch.setattr(runner, "command", fake)
    assert runner.stop_owned_container("docker", "beauty-phase0-example", "this-run") == "stopped_owned_container"
    assert calls[-1] == ["docker", "stop", "--time", "5", "beauty-phase0-example"]
