"""Run dashboard authorization, aggregation and date checks in disposable PostgreSQL."""
import json
import sys
from verify_phase0_environment import ROOT, command, rehearsal

def dashboard_check(docker, name, env, run_id):
    command([docker, "exec", name, "psql", "-U", "phase0", "-d", "phase0_rehearsal", "-v", "ON_ERROR_STOP=1",
             "-c", f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{run_id}'"])
    result = command([sys.executable, "scripts/diagnostics/check_dashboard.py"],
                     env={**env, "BEAUTY_REHEARSAL_ID":run_id}, timeout=180)
    return json.loads(result.stdout)

if __name__ == "__main__":
    result = rehearsal(post_migration_check=dashboard_check)
    report = {"scope":"phase4_dashboard","live_database_used":False,"rehearsal":result,"status":result["status"]}
    output = json.dumps(report, indent=2)
    (ROOT / "project-planning/evidence/phase4-dashboard.json").write_text(output+"\n", encoding="utf-8")
    print(output)
    sys.exit(0 if result["status"] == "pass" else 1)
