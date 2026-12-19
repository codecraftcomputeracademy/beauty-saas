"""Run the Phase 0 safe gate with this Python interpreter; no database writes."""

from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    npm = shutil.which("npm.cmd" if sys.platform == "win32" else "npm")
    if npm is None:
        print("Node/npm is required for frontend verification.", file=sys.stderr)
        return 1
    commands = [
        (ROOT / "backend", [sys.executable, "-m", "pytest", "-q"]),
        # build already runs TypeScript checking before bundling.
        (ROOT, [sys.executable, "scripts/build_frontend.py"]),
    ]
    for cwd, command in commands:
        print(f"Checking {cwd.name}: {' '.join(command[1:])}", flush=True)
        try:
            result = subprocess.run(command, cwd=cwd, timeout=300)
        except subprocess.TimeoutExpired:
            print(f"{cwd.name} verification timed out; gate failed.", file=sys.stderr)
            return 1
        if result.returncode:
            return result.returncode
    print("Safe baseline passed. Live DB/migration, concurrency, restore and role UAT gates are separate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
