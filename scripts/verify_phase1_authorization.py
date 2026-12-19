"""Verify security policy, account lifecycle and pre-existing owner migration in disposable PostgreSQL."""

import json
import sys

from verify_phase0_environment import ROOT, CheckFailed, command, rehearsal


def authorization_check(docker, name, env, run_id):
    # Mark only the container-owned database. The child verifies this marker
    # before creating any synthetic rows, and rolls its transaction back.
    command([docker, "exec", name, "psql", "-U", "phase0", "-d", "phase0_rehearsal", "-v", "ON_ERROR_STOP=1", "-c",
             f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{run_id}'"])
    child_env = {**env, "BEAUTY_REHEARSAL_ID": run_id}
    result = command([sys.executable, "scripts/diagnostics/check_authorization.py"], env=child_env, timeout=120)
    try:
        report = json.loads(result.stdout)
    except ValueError as exc:
        raise CheckFailed("Authorization rehearsal did not return JSON") from exc
    if report.get("status") != "pass":
        raise CheckFailed("Authorization rehearsal did not pass")
    lifecycle = command([sys.executable, "scripts/diagnostics/check_security_lifecycle.py"], env=child_env, timeout=200)
    lifecycle_report = json.loads(lifecycle.stdout)
    if lifecycle_report.get("status") != "pass":
        raise CheckFailed("Session lifecycle rehearsal failed")
    upgrade_report = verify_existing_owner(docker, name, env)
    return {"status": "pass", "owner_upgrade": upgrade_report, "cases_passed": report["cases_passed"] + lifecycle_report["cases_passed"],
            "authorization": report, "sessions_and_concurrency": lifecycle_report,
            "fixtures": "Grant scenarios rolled back. Lifecycle fixtures committed only inside the disposable container."}


def verify_existing_owner(docker, name, env):
    """Migrate an existing tenant at the previous head in a second owned database."""
    db_name = "phase1_existing_owner"
    command([docker, "exec", name, "createdb", "-U", "phase0", db_name])
    legacy_env = {**env, "POSTGRES_DB": db_name}
    command([sys.executable, "-m", "alembic", "upgrade", "f28a1d6c9b40"], env=legacy_env, timeout=180)

    def sql(statement):
        return command([docker, "exec", name, "psql", "-U","phase0","-d",db_name,
                        "-v","ON_ERROR_STOP=1","-At","-c",statement]).stdout.strip()

    sql("""
        INSERT INTO organizations(id,timezone,currency_code,locale,country_code,client_id,name,slug,code,hostname,status,validity_until)
        VALUES(gen_random_uuid(),'Asia/Kolkata','INR','en-IN','IN','upgrade-fixture','Fixture','upgrade-fixture','upgrade-fixture','upgrade.invalid','ACTIVE',current_date+1);
        INSERT INTO users(id,organization_id,username,password_hash,status)
        SELECT gen_random_uuid(),o.id,n,'fixture-no-login','ACTIVE' FROM organizations o
        CROSS JOIN (VALUES ('owner'),('delegate')) names(n) WHERE o.code='upgrade-fixture';
        UPDATE organizations o SET administrator_user_id=u.id FROM users u
        WHERE o.code='upgrade-fixture' AND u.organization_id=o.id AND u.username='owner';
        INSERT INTO roles (id,organization_id,code,name,role_type,status)
        SELECT gen_random_uuid(),id,'SHARED','Shared role','CUSTOM','ACTIVE' FROM organizations WHERE code='upgrade-fixture';
        INSERT INTO permissions (id,code,name,module,status)
        VALUES (gen_random_uuid(),'ROLE_ASSIGN','Assign roles','AUTHORIZATION','ACTIVE') ON CONFLICT (code) DO NOTHING;
        INSERT INTO role_permissions (role_id,permission_id)
        SELECT r.id,p.id FROM roles r JOIN organizations o ON o.id=r.organization_id
        CROSS JOIN permissions p WHERE o.code='upgrade-fixture' AND r.code='SHARED' AND p.code='ROLE_ASSIGN';
        INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),r.organization_id,u.id,r.id,'ACTIVE' FROM roles r JOIN users u ON u.organization_id=r.organization_id
        WHERE r.code='SHARED';
    """)
    command([sys.executable, "-m", "alembic", "upgrade", "3a71d4be920c"], env=legacy_env, timeout=180)
    result = sql("""
        SELECT u.username || ':' || r.code || ':' || coalesce(a.branch_id::text, 'org') || ':' || string_agg(p.code, ',' ORDER BY p.code)
        FROM role_assignments a JOIN users u ON u.id=a.user_id JOIN roles r ON r.id=a.role_id
        JOIN role_permissions rp ON rp.role_id=r.id JOIN permissions p ON p.id=rp.permission_id WHERE u.organization_id IN
        (SELECT id FROM organizations WHERE code='upgrade-fixture') AND a.status='ACTIVE'
        GROUP BY u.username,r.code,a.branch_id ORDER BY u.username,r.code
    """)
    if set(result.splitlines()) != {
        "owner:PLATFORM_OWNER_SECURITY:org:ROLE_MANAGE,ROLE_PERMISSION_MANAGE,ROLE_VIEW,USER_PASSWORD_RESET",
        "owner:SHARED:org:ROLE_ASSIGN", "delegate:SHARED:org:ROLE_ASSIGN",
    }:
        raise CheckFailed("Existing owner migration changed unexpected assignments")
    return {"status":"pass","owner_security_permissions":4,"shared_role_assignments_preserved":2,
            "new_delegate_permissions":0}


def main():
    result = rehearsal(post_migration_check=authorization_check)
    report = {"scope": "phase1_security_and_rbac", "live_database_used": False, "disposable_rehearsal": result, "status": result["status"]}
    target = ROOT / "project-planning/evidence/phase1-security.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
