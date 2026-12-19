"""Synthetic commissioning and coordinated database/files recovery; never salon data."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from time import perf_counter
from uuid import uuid4

from verify_phase0_environment import ROOT, LABEL, CheckFailed, command, rehearsal, schema_check


def verify_files(root, entries):
    """Validate referenced file ownership, containment and bytes without changing them."""
    root = Path(root).resolve()
    seen = set()
    for entry in entries:
        key = entry['key']
        parts = PurePosixPath(key).parts
        if ('\\' in key or len(parts) != 4 or parts[0] != 'organizations'
                or parts[1] != entry['organization_id'] or '..' in parts or key in seen):
            raise CheckFailed('Invalid or duplicate tenant-qualified file reference')
        target = (root / key).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise CheckFailed('Referenced recovery file is missing or outside the backup root')
        if hashlib.sha256(target.read_bytes()).hexdigest() != entry['sha256']:
            raise CheckFailed('Referenced recovery file hash differs')
        seen.add(key)
    return len(seen)


def snapshot(sql, database):
    # Quiescent synthetic fixtures only. These checksums detect accidental row
    # differences, not adversarial alteration; the dump/file manifest uses SHA256.
    return json.loads(sql(database, """
        CREATE TEMP TABLE recovery_snapshot(name text, row_count bigint, row_checksum text);
        DO $body$ DECLARE item record; BEGIN
          FOR item IN SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename LOOP
            EXECUTE format('INSERT INTO recovery_snapshot SELECT %L, count(*), md5(coalesce(string_agg(to_jsonb(t)::text, chr(10) ORDER BY to_jsonb(t)::text), %L)) FROM public.%I t', item.tablename, '', item.tablename);
          END LOOP;
        END $body$;
        SELECT jsonb_object_agg(name, jsonb_build_object('rows', row_count, 'checksum', row_checksum)) FROM recovery_snapshot;
    """))


def checks(docker, name, env, run_id):
    if not re.fullmatch(r'[0-9a-f]{32}', run_id):
        raise CheckFailed('Invalid disposable ownership marker')
    label = command([docker, 'inspect', '--format', '{{ index .Config.Labels "'+LABEL+'" }}', name]).stdout.strip()
    if label != run_id:
        raise CheckFailed('Container ownership label mismatch; no recovery was attempted')
    workspace = (ROOT / '.test-tmp' / ('phase10-recovery-' + run_id)).resolve()
    if not workspace.is_relative_to((ROOT / '.test-tmp').resolve()) or workspace.exists():
        raise CheckFailed('Recovery requires a new owned workspace')
    workspace.mkdir(parents=True)
    report = {'status': 'running', 'run_id': run_id, 'suites': {}}
    evidence = ROOT / 'project-planning/evidence/phase10-recovery-api.json'
    def save():
        evidence.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    def sql(database, statement):
        return command([docker, 'exec', name, 'psql', '-U', 'phase0', '-d', database,
                        '-v', 'ON_ERROR_STOP=1', '-qAt', '-c', statement], timeout=180).stdout.strip()
    stage = 'fixtures'
    save()
    try:
        # Existing production API scenarios create real immutable financial and
        # booking evidence before the recovery snapshot; never seed fake receipts.
        for title, script in (('financial', 'check_financial_integrity.py'), ('booking', 'check_front_desk.py'),
                              ('commissioning', 'check_commissioning.py')):
            stage = title
            marker = run_id if title == 'commissioning' else uuid4().hex
            sql('phase0_rehearsal', f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{marker}'")
            result = command([sys.executable, 'scripts/diagnostics/'+script],
                env={**env, 'BEAUTY_REHEARSAL_ID': marker, 'ALLOWED_HOSTS': '["*"]'}, timeout=480)
            suite = json.loads(result.stdout)
            if suite.get('status') != 'pass': raise CheckFailed('Fixture suite did not pass')
            report['suites'][title] = suite
            save()

        stage = 'backup_set'
        files = report['suites']['commissioning']['files']
        source = workspace / 'source-files'
        verify_files(source, files)
        before = snapshot(sql, 'phase0_rehearsal')
        for table in ('organizations', 'branches', 'invoices', 'invoice_payments', 'financial_commands', 'appointments'):
            if before.get(table, {}).get('rows', 0) == 0:
                raise CheckFailed('Representative recovery fixtures missing: '+table)
        started = perf_counter()
        command([docker, 'exec', name, 'pg_dump', '-U', 'phase0', '-d', 'phase0_rehearsal', '-Fc', '-f', '/tmp/phase10.dump'], timeout=180)
        archive = workspace / 'database.dump'
        command([docker, 'cp', name+':/tmp/phase10.dump', str(archive)])
        shutil.copytree(source, workspace / 'backup-files')
        verify_files(workspace / 'backup-files', files)
        manifest = {'schema_head': sql('phase0_rehearsal', 'SELECT version_num FROM alembic_version ORDER BY version_num'),
            'dump_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'files': files,
            'source_tables': before, 'consistency': 'quiescent owned synthetic database and generated files',
            'application_sources': {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in (
                'scripts/verify_phase10_recovery.py', 'backend/scripts/diagnostics/check_commissioning.py',
                'organization-onboarding/initial-scripts/provision_organization_defaults.py')}}
        (workspace / 'backup-manifest.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8')
        backup_seconds = perf_counter()-started

        stage = 'isolated_restore'
        started = perf_counter()
        # Restore the host-side backup artifact, not the original temporary dump.
        command([docker, 'cp', str(archive), name+':/tmp/phase10-restore.dump'])
        command([docker, 'exec', name, 'createdb', '-U', 'phase0', 'phase10_restore'])
        command([docker, 'exec', name, 'pg_restore', '--exit-on-error', '--no-owner', '-U', 'phase0',
                 '-d', 'phase10_restore', '/tmp/phase10-restore.dump'], timeout=180)
        restored = snapshot(sql, 'phase10_restore')
        if before != restored: raise CheckFailed('Restored table counts or row checksums differ')
        shutil.copytree(workspace / 'backup-files', workspace / 'restored-files')
        restored_files = verify_files(workspace / 'restored-files', files)
        references = json.loads(sql('phase10_restore', "SELECT coalesce(jsonb_agg(jsonb_build_object('organization_id',id,'key',logo_file_key)), '[]') FROM organizations WHERE logo_file_key IS NOT NULL"))
        if {(r['organization_id'], r['key']) for r in references} != {(f['organization_id'], f['key']) for f in files}:
            raise CheckFailed('Restored database file ownership differs from backup manifest')
        restored_schema = schema_check({**env, 'POSTGRES_DB': 'phase10_restore'})
        if restored_schema['status'] != 'pass': raise CheckFailed('Recovered database schema differs')
        restore_seconds = perf_counter()-started
        report['recovery'] = {'status': 'pass', 'tables_verified': len(restored), 'files_verified': restored_files,
            'restored_schema': restored_schema, 'backup_seconds': round(backup_seconds, 3),
            'restore_and_validation_seconds': round(restore_seconds, 3),
            'cases': ['all restored row counts and checksums retain tenant ownership and immutable financial/booking references',
                      'host-side database backup restores with the expected schema',
                      'restored referenced files match SHA256 hashes and organization ownership'],
            'scope': 'Quiescent synthetic backup; not a live backup, retention service or production RPO/RTO guarantee'}
        report.update(status='pass', cases_passed=sum(s['cases_passed'] for s in report['suites'].values()) + 3)
        save()
        return report
    except Exception as exc:
        report.update(status='unverified', failed_stage=stage, error_type=type(exc).__name__)
        save()
        raise CheckFailed(f'{stage}: {exc}') from exc


if __name__ == '__main__':
    result = rehearsal(post_migration_check=checks)
    report = {'scope': 'phase10C_commissioning_and_recovery', 'live_database_used': False,
              'rehearsal': result, 'status': result['status']}
    output = json.dumps(report, indent=2)
    (ROOT / 'project-planning/evidence/phase10-recovery.json').write_text(output+'\n', encoding='utf-8')
    print(output)
    sys.exit(0 if report['status'] == 'pass' else 1)
