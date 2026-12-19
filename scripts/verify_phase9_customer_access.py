"""Customer identity acceptance. Owned disposable PostgreSQL only; never salon data."""
import json
import sys
from verify_phase0_environment import ROOT, command, rehearsal
from phase9_customer_access_upgrade_fixture import existing_customer_access_upgrade


def checks(docker, name, env, run_id):
    command([docker, "exec", name, "psql", "-U", "phase0", "-d", "phase0_rehearsal",
        "-v", "ON_ERROR_STOP=1", "-c", f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{run_id}'"])
    result = command([sys.executable, "scripts/diagnostics/check_customer_access.py"],
        env={**env, "BEAUTY_REHEARSAL_ID": run_id, "CUSTOMER_PORTAL_ENABLED": "true",
            "LOGIN_PEER_LIMIT": "1000", "LOGIN_ACCOUNT_LIMIT": "100"}, timeout=240)
    report = json.loads(result.stdout)
    report["existing_data_upgrade"] = existing_customer_access_upgrade(docker, name, env)
    (ROOT / "project-planning/evidence/phase9-customer-access-api.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = rehearsal(post_migration_check=checks)
    report = {"scope": "phase9A_customer_access", "live_database_used": False,
        "rehearsal": result, "status": result["status"]}
    output = json.dumps(report, indent=2)
    (ROOT / "project-planning/evidence/phase9-customer-access.json").write_text(output + "\n", encoding="utf-8")
    print(output)
    sys.exit(0 if result["status"] == "pass" else 1)
