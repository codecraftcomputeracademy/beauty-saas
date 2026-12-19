"""Phase 10 portable runtime/tenant rehearsal, with existing branch regressions."""
import json
import sys
from uuid import uuid4
from verify_phase0_environment import ROOT,CheckFailed,command,rehearsal


def checks(docker,name,env,run_id):
    test_env={**env,'ALLOWED_HOSTS':'["*"]',
              'LOGIN_PEER_LIMIT':'5000','LOGIN_ACCOUNT_LIMIT':'500',
              'DATABASE_POOL_SIZE':'5','DATABASE_MAX_OVERFLOW':'10',
              'DATABASE_STATEMENT_TIMEOUT_MS':'30000','DATABASE_LOCK_TIMEOUT_MS':'5000',
              'DATABASE_IDLE_TRANSACTION_TIMEOUT_MS':'60000'}
    suites={}
    report={'status':'running','run_id':run_id,'cases_passed':0,'suites':suites}
    target=ROOT/'project-planning/evidence/phase10-enterprise-api.json'
    def save():
        target.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    save()
    for label,script in (('authorization','check_authorization.py'),('enterprise_runtime','check_enterprise_operations.py'),
                         ('staff_booking','check_front_desk.py'),('branch_reporting','check_dashboard.py')):
        # Retained fixtures need separate tenant identities for each suite.
        # Container ownership still uses the original run_id for cleanup.
        marker=uuid4().hex
        try:
            command([docker,'exec',name,'psql','-U','phase0','-d','phase0_rehearsal','-v','ON_ERROR_STOP=1','-c',
                     f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{marker}'"])
            result=command([sys.executable,'scripts/diagnostics/'+script],
                           env={**test_env,'BEAUTY_REHEARSAL_ID':marker},timeout=480)
            suite=json.loads(result.stdout)
            if suite.get('status')!='pass' or not isinstance(suite.get('cases_passed'),int):
                raise CheckFailed('Diagnostic did not report passing cases')
            suites[label]=suite
            report['cases_passed']+=suite['cases_passed']
            save()
        except Exception as exc:
            report.update(status='unverified',failed_suite=label,error_type=type(exc).__name__)
            save()
            raise CheckFailed(f'{label}: {exc}') from exc
    report['status']='pass'
    save()
    return report


if __name__=='__main__':
    result=rehearsal(post_migration_check=checks)
    report={'scope':'phase10A_portable_runtime_and_tenant_entry','live_database_used':False,
            'rehearsal':result,'status':result['status']}
    output=json.dumps(report,indent=2)
    (ROOT/'project-planning/evidence/phase10-enterprise.json').write_text(output+'\n',encoding='utf-8')
    print(output)
    sys.exit(0 if result['status']=='pass' else 1)
