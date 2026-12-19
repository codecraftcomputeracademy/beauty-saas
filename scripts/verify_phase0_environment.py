"""Read-only live schema check plus a disposable PostgreSQL migration/restore drill.

Run from a normal terminal when the agent sandbox cannot access Docker's pipe.
Only the uniquely labelled container created here is stopped. No existing DB is
migrated, dumped, restored, seeded or deleted by this script.
"""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import time
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
LABEL = "beauty.phase0.run"


class CheckFailed(RuntimeError):
    pass


def command(args, *, env=None, timeout=60, check=True):
    result = subprocess.run(args, cwd=BACKEND, env=env, capture_output=True, text=True, timeout=timeout)
    if check and result.returncode:
        raise CheckFailed((result.stderr or result.stdout or "Command failed")[-4000:])
    return result


def schema_check(env=None):
    try:
        result = command([sys.executable, "scripts/diagnostics/check_schema.py"], env=env, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "unverified", "reason": type(exc).__name__}
    try:
        report = json.loads(result.stdout)
    except ValueError:
        return {"status": "unverified", "reason": "Schema diagnostic did not return JSON", "exit_code": result.returncode}
    report["exit_code"] = result.returncode
    return report


def published_port(output):
    match = re.fullmatch(r"127\.0\.0\.1:(\d+)", output.strip())
    if not match or not 1 <= int(match[1]) <= 65535:
        raise CheckFailed("Disposable database must be bound only to a valid loopback port")
    return match[1]


def stop_owned_container(docker, name, run_id):
    result = command([docker, "inspect", "--format", '{{ index .Config.Labels "' + LABEL + '" }}', name], check=False)
    if result.returncode:
        return "not_found_or_unavailable"
    if result.stdout.strip() != run_id:
        raise CheckFailed("Container ownership label mismatch; no cleanup was attempted")
    command([docker, "stop", "--time", "5", name], timeout=30)
    return "stopped_owned_container"


def rehearsal(post_migration_check=None):
    docker = shutil.which("docker")
    if docker is None:
        return {"status": "unverified", "reason": "Docker CLI unavailable"}
    run_id = uuid4().hex
    name = "beauty-phase0-" + run_id
    password = secrets.token_urlsafe(32)
    env = os.environ.copy()
    env.update({"POSTGRES_USER": "phase0", "POSTGRES_PASSWORD": password, "POSTGRES_DB": "phase0_rehearsal"})
    result = {"status": "unverified", "container": name, "checks": {}}
    attempted = False
    stage = "docker_access"
    try:
        command([docker, "info", "--format", "{{.ServerVersion}}"], timeout=20)
        stage = "start_disposable_postgres"
        attempted = True
        command([
            docker, "run", "--detach", "--rm", "--name", name,
            "--label", f"{LABEL}={run_id}",
            "--env", "POSTGRES_USER", "--env", "POSTGRES_PASSWORD", "--env", "POSTGRES_DB",
            "--publish", "127.0.0.1::5432",
            "--tmpfs", "/var/lib/postgresql/data:rw", "postgres:17",
        ], env=env, timeout=180)
        stage = "wait_for_postgres"
        for _ in range(30):
            ready = command([docker, "exec", name, "pg_isready", "-U", "phase0", "-d", "phase0_rehearsal"], check=False)
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            raise CheckFailed("Disposable PostgreSQL did not become ready")
        port = published_port(command([docker, "port", name, "5432/tcp"]).stdout)
        env.update({
            "APP_ENV": "test", "POSTGRES_HOST": "127.0.0.1", "POSTGRES_PORT": port,
            "JWT_SECRET_KEY": secrets.token_urlsafe(48), "DATABASE_ECHO": "false",
            "CORS_ORIGINS": '["http://localhost:5173"]',
        })
        stage = "migrate_empty_database"
        command([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, timeout=180)
        result["checks"]["migrate_empty_database"] = "pass"
        result["checks"]["migrated_schema"] = schema_check(env)
        if post_migration_check is not None:
            stage = "post_migration_check"
            result["checks"]["additional_checks"] = post_migration_check(docker, name, env, run_id)

        def sql(database, statement):
            return command([docker, "exec", name, "psql", "-U", "phase0", "-d", database, "-v", "ON_ERROR_STOP=1", "-At", "-c", statement]).stdout.strip()

        stage = "backup_and_restore"
        sql("phase0_rehearsal", "CREATE TABLE phase0_restore_probe (id integer PRIMARY KEY, value text NOT NULL); INSERT INTO phase0_restore_probe VALUES (1, 'synthetic-restore-evidence');")
        command([docker, "exec", name, "pg_dump", "-U", "phase0", "-d", "phase0_rehearsal", "-Fc", "-f", "/tmp/phase0.dump"])
        command([docker, "exec", name, "createdb", "-U", "phase0", "phase0_restore"])
        command([docker, "exec", name, "pg_restore", "--exit-on-error", "--no-owner", "-U", "phase0", "-d", "phase0_restore", "/tmp/phase0.dump"])
        restored = sql("phase0_restore", "SELECT value FROM phase0_restore_probe WHERE id=1")
        if restored != "synthetic-restore-evidence":
            raise CheckFailed("Synthetic restore marker did not match")
        source_head = sql("phase0_rehearsal", "SELECT version_num FROM alembic_version ORDER BY version_num")
        restored_head = sql("phase0_restore", "SELECT version_num FROM alembic_version ORDER BY version_num")
        if not source_head or source_head != restored_head:
            raise CheckFailed("Restored migration head did not match")
        sql("phase0_restore", "DROP TABLE phase0_restore_probe")
        restore_env = {**env, "POSTGRES_DB": "phase0_restore"}
        result["checks"]["restored_schema"] = schema_check(restore_env)
        result["checks"]["backup_restore_marker_and_head"] = "pass"
        schema_ok = all(result["checks"][key]["status"] == "pass" for key in ("migrated_schema", "restored_schema"))
        result["status"] = "pass" if schema_ok else "drift"
    except (CheckFailed, OSError, subprocess.TimeoutExpired) as exc:
        result.update(status="unverified", failed_stage=stage, reason=str(exc).replace(password, "[redacted]"))
    finally:
        if attempted:
            try:
                result["cleanup"] = stop_owned_container(docker, name, run_id)
                if result["cleanup"] != "stopped_owned_container":
                    result["status"] = "unverified"
            except (CheckFailed, OSError, subprocess.TimeoutExpired) as exc:
                result["cleanup"] = "unverified"
                result["cleanup_reason"] = str(exc).replace(password, "[redacted]")
                result["status"] = "unverified"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default="project-planning/evidence/phase0-environment.json")
    args = parser.parse_args()
    target = (ROOT / args.report).resolve()
    if not target.is_relative_to(ROOT / "project-planning" / "evidence") or target.suffix != ".json":
        parser.error("Report must be a JSON file under project-planning/evidence")
    report = {"live_database_policy": "read_only_schema_inspection", "live_schema": schema_check(), "disposable_rehearsal": rehearsal()}
    report["status"] = "pass" if report["live_schema"]["status"] == report["disposable_rehearsal"]["status"] == "pass" else "pending"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
