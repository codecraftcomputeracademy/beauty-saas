"""Runner isolation checks use no subprocesses or database connections."""
import importlib
import json
from types import SimpleNamespace

import pytest

from app.core.config import BASE_DIR


@pytest.fixture
def runner(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(BASE_DIR / 'scripts'))
    module = importlib.import_module('verify_phase10_enterprise')
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    (tmp_path / 'project-planning/evidence').mkdir(parents=True)
    return module


def test_suites_keep_distinct_fixture_identities_with_matching_ownership_proof(runner, monkeypatch):
    markers, configured = [], []
    original_env = {'POSTGRES_PASSWORD': 'fixture-only'}

    def command(args, **kwargs):
        if args[0] == 'docker':
            configured.append(args[-1].split("'")[1])
        else:
            marker = kwargs['env']['BEAUTY_REHEARSAL_ID']
            assert marker == configured[-1]
            assert len(marker) == 32 and int(marker, 16) >= 0
            markers.append(marker)
        return SimpleNamespace(stdout=json.dumps({'status': 'pass', 'cases_passed': 2}))

    monkeypatch.setattr(runner, 'command', command)
    report = runner.checks('docker', 'owned-container', original_env, 'a' * 32)
    assert report['status'] == 'pass' and report['cases_passed'] == 8
    assert len(set(markers)) == 4 and 'a' * 32 not in markers
    assert original_env == {'POSTGRES_PASSWORD': 'fixture-only'}
    stored = json.loads((runner.ROOT / 'project-planning/evidence/phase10-enterprise-api.json').read_text())
    assert stored == report and report['run_id'] == 'a' * 32


@pytest.mark.parametrize('failure', ['command', 'invalid_json', 'failed_report'])
def test_failed_suite_preserves_prior_results_and_identifies_failure(runner, monkeypatch, failure):
    def command(args, **kwargs):
        if args[0] != 'docker' and args[-1].endswith('check_enterprise_operations.py'):
            if failure == 'command':
                raise runner.CheckFailed('synthetic failure')
            return SimpleNamespace(stdout='bad-json' if failure == 'invalid_json' else '{"status":"fail"}')
        return SimpleNamespace(stdout='{"status":"pass","cases_passed":3}')

    monkeypatch.setattr(runner, 'command', command)
    with pytest.raises(runner.CheckFailed, match='enterprise_runtime:'):
        runner.checks('docker', 'owned-container', {}, 'a' * 32)
    stored = json.loads((runner.ROOT / 'project-planning/evidence/phase10-enterprise-api.json').read_text())
    assert stored['status'] == 'unverified' and stored['failed_suite'] == 'enterprise_runtime'
    assert stored['cases_passed'] == 3 and list(stored['suites']) == ['authorization']
