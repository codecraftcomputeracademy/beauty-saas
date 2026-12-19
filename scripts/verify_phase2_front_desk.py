"""Run the Phase 2 HTTP and concurrency scenarios in an owned PostgreSQL container."""
import json
import sys

from verify_phase0_environment import ROOT, command, rehearsal


def front_desk_check(docker, name, env, run_id):
    command([docker, "exec", name, "psql", "-U", "phase0", "-d", "phase0_rehearsal", "-v", "ON_ERROR_STOP=1",
             "-c", f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{run_id}'"])
    result = command([sys.executable, "scripts/diagnostics/check_front_desk.py"],
                     env={**env, "BEAUTY_REHEARSAL_ID": run_id}, timeout=180)
    return json.loads(result.stdout)


if __name__ == "__main__":
    result = rehearsal(post_migration_check=front_desk_check)
    report = {"scope": "phase2_front_desk", "live_database_used": False, "rehearsal": result, "status": result["status"]}
    output = json.dumps(report, indent=2)
    (ROOT / "project-planning/evidence/phase2-front-desk.json").write_text(output + "\n", encoding="utf-8")
    print(output)
    sys.exit(0 if result["status"] == "pass" else 1)
