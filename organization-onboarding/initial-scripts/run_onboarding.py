"""Run the ordered, versioned organization onboarding manifest."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
ONBOARDING_DIR = SCRIPT_DIR.parent
REPOSITORY_ROOT = ONBOARDING_DIR.parent
BACKEND_DIR = REPOSITORY_ROOT / "backend"
MANIFEST_PATH = SCRIPT_DIR / "manifest.json"
ENVIRONMENT_CONFIG_DIR = ONBOARDING_DIR / "config" / "environments"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Provision repeatable defaults for a commissioned Beauty+ organization.")
    parser.add_argument("--organization-id", required=True, help="UUID of the existing organization to provision")
    parser.add_argument("--environment", choices=("development", "staging", "production"), required=True)
    parser.add_argument("--enable-optional-capability", action="append", default=[], dest="enabled_capabilities", help="Optional capability key to enable when first provisioning; repeat as needed")
    parser.add_argument("--plan-only", action="store_true", help="Print the ordered plan without connecting to or changing the database")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        organization_id = str(__import__("uuid").UUID(args.organization_id))
    except ValueError:
        print("ERROR: --organization-id must be a valid UUID.", file=sys.stderr)
        return 2

    if not BACKEND_DIR.is_dir():
        print(f"ERROR: backend directory not found: {BACKEND_DIR}", file=sys.stderr)
        return 2

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    profile_path = ENVIRONMENT_CONFIG_DIR / f"{args.environment}.json"
    try:
        environment_profile = json.loads(profile_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: unable to load environment profile {profile_path}: {exc}", file=sys.stderr)
        return 2
    enabled_capabilities = {
        str(key).strip().upper()
        for key in [*environment_profile.get("enabled_optional_capabilities", []), *args.enabled_capabilities]
        if str(key).strip()
    }
    print(f"Organization onboarding {manifest['onboarding_version']} | environment={args.environment} | organization_id={organization_id}")
    for step in manifest["steps"]:
        if "module" in step:
            command = [sys.executable, "-m", step["module"]]
        else:
            command = [sys.executable, str(SCRIPT_DIR / step["script"]), "--organization-id", organization_id]
            for capability in sorted(enabled_capabilities):
                command.extend(("--enable-optional-capability", capability))
        print(f"{step['id']} v{step['version']} [{step['scope']}]: {step['description']}")
        if args.plan_only:
            print("  command:", subprocess.list2cmdline(command))
            continue
        print(f"Starting {step['id']}...")
        try:
            subprocess.run(command, cwd=BACKEND_DIR, check=True)
        except subprocess.CalledProcessError as exc:
            print(f"ERROR: step {step['id']} failed with exit code {exc.returncode}; fix the cause and rerun the same command.", file=sys.stderr)
            return exc.returncode or 1
        print(f"Completed {step['id']}.")

    if args.plan_only:
        print("Plan only: no database connection was opened and no records were changed.")
    else:
        print("Organization onboarding completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
