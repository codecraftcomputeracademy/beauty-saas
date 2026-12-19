import hashlib
import importlib
from types import SimpleNamespace

import pytest

from app.core.config import BASE_DIR


@pytest.fixture
def recovery(monkeypatch):
    monkeypatch.syspath_prepend(str(BASE_DIR / 'scripts'))
    return importlib.import_module('verify_phase10_recovery')


@pytest.fixture
def referenced_file(tmp_path):
    key = 'organizations/tenant-a/organization-branding/image.png'
    file = tmp_path / key
    file.parent.mkdir(parents=True)
    file.write_bytes(b'synthetic-picture-bytes')
    return tmp_path, file, {'organization_id': 'tenant-a', 'key': key,
                           'sha256': hashlib.sha256(file.read_bytes()).hexdigest()}


def test_recovery_accepts_matching_owned_file_without_changing_it(recovery, referenced_file):
    root, file, entry = referenced_file
    before = file.read_bytes()
    assert recovery.verify_files(root, [entry]) == 1
    assert file.read_bytes() == before


@pytest.mark.parametrize('change', ['missing', 'tampered', 'foreign', 'traversal', 'absolute', 'backslash', 'duplicate'])
def test_recovery_rejects_incomplete_or_wrong_tenant_backup(recovery, referenced_file, change):
    root, file, entry = referenced_file
    if change == 'missing': file.unlink()
    if change == 'tampered': file.write_bytes(b'changed-bytes')
    if change == 'foreign': entry['organization_id'] = 'tenant-b'
    if change == 'traversal': entry['key'] = '../tenant-a/organization-branding/image.png'
    if change == 'absolute': entry['key'] = str(file.resolve())
    if change == 'backslash': entry['key'] = entry['key'].replace('/', '\\')
    entries = [entry, entry] if change == 'duplicate' else [entry]
    with pytest.raises(recovery.CheckFailed): recovery.verify_files(root, entries)


def test_recovery_refuses_an_unowned_container_before_any_write(recovery, monkeypatch, tmp_path):
    calls = []
    def command(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(stdout='different-owner')
    monkeypatch.setattr(recovery, 'command', command)
    monkeypatch.setattr(recovery, 'ROOT', tmp_path)
    with pytest.raises(recovery.CheckFailed, match='ownership label mismatch'):
        recovery.checks('docker', 'unowned', {}, 'a' * 32)
    assert len(calls) == 1 and calls[0][1] == 'inspect'
    assert list(tmp_path.iterdir()) == []
