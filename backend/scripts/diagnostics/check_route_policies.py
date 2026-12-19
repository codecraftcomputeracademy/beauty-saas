"""Inspect the registered OpenAPI operations and their permission references. No database connection."""
import ast
import inspect
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from main import app
from scripts.seeds.seed_permissions import PERMISSIONS

PUBLIC = {("GET", "/health"), ("GET", "/health/ready"), ("POST", "/auth/login")}
PUBLIC.update({
    ("GET", "/portal/context"), ("POST", "/portal/login"), ("POST", "/portal/activate"),
    ("POST", "/portal/recovery/request"), ("POST", "/portal/recovery/complete"),
    ("POST", "/portal/recovery/email"),
    ("POST", "/portal/invitation/preview"),
})
SELF = {("GET", "/users/me/access"), ("PATCH", "/users/me/password"), ("POST", "/auth/logout")}
CUSTOMER_SELF = {("GET", "/portal/me"), ("POST", "/portal/logout"), ("POST", "/portal/recovery-code")}
CUSTOMER_SELF.update({("POST", "/portal/recovery-email"), ("POST", "/portal/recovery-email/verify")})
CUSTOMER_SELF.add(("POST", "/portal/password"))
CODE = re.compile(r"^(BILLING_(PRICE_OVERRIDE|TAX_OVERRIDE|DEPOSIT_CORRECT|DISCOUNT|REFUND|CLOSE)|[A-Z][A-Z_]+_(VIEW|MANAGE|ASSIGN|CREATE|UPDATE|DELETE|RESET|APPROVE|APPLY|SUBMIT|REVIEW|CANCEL|READ|WRITE|MERGE))$")


def inventory():
    endpoints = {}
    for module in tuple(sys.modules.values()):
        for router in [getattr(module, "router", None)] if module and str(getattr(module, "__name__", "")).startswith("app.") else []:
            for route in getattr(router, "routes", []):
                if hasattr(route, "endpoint"):
                    for method in route.methods:
                        endpoints[(method, route.path)] = route
    known = {p["code"] for p in PERMISSIONS}
    for path in (ROOT / "app/migrations/versions").glob("*.py"):
        source = path.read_text(encoding="utf-8-sig")
        if "INSERT INTO permissions" in source:
            known.update(re.findall(r"['\"]([A-Z][A-Z0-9_]+)['\"]", source))
    issues, rows = [], []
    for path, operations in app.openapi()["paths"].items():
        for method, op in operations.items():
            key = (method.upper(), path)
            secure = any("HTTPBearer" in scheme for scheme in op.get("security", []))
            if secure == (key in PUBLIC):
                issues.append(f"{method} {path}: authentication declaration")
            route = endpoints.get(key)
            if route is None:
                issues.append(f"{method} {path}: no endpoint found")
                continue
            fn = route.endpoint
            if path.startswith("/portal/") and key not in PUBLIC:
                def dependency_names(dep):
                    return {getattr(dep.call, "__name__", "")} | set().union(*(dependency_names(child) for child in dep.dependencies))
                if "current_customer" not in dependency_names(route.dependant):
                    issues.append(f"{method} {path}: customer session ownership declaration")
            tree = ast.parse(inspect.getsource(fn))
            identifiers = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and CODE.fullmatch(n.value)}
            for dep in route.dependant.dependencies:
                if inspect.isfunction(dep.call):
                    bound = inspect.getclosurevars(dep.call).nonlocals.get("permission_code")
                    if bound:
                        identifiers.add(bound)
            missing = identifiers - known
            if missing:
                issues.append(f"{method} {path}: unknown codes {sorted(missing)}")
            guards = sorted({getattr(n.func, "id", getattr(n.func,"attr","")) for n in ast.walk(tree)
                             if isinstance(n, ast.Call)} & {"require_permission", "require_organization_permission", "require_any_branch_permission",
                             "ensure_branch_permission", "accessible_branch_ids", "has_permission", "_allowed", "_ensure_permission", "_ensure_resource_view"})
            rows.append({"method":key[0], "path":path, "access":"public" if key in PUBLIC else "own customer session" if key in CUSTOMER_SELF else "own session" if key in SELF else "authenticated",
                         "permission_references":sorted(identifiers), "guards":guards,
                         "handler":fn.__module__ + "." + fn.__name__})
    return {"status":"fail" if issues else "pass","operations":len(rows),"issues":issues,"routes":rows}


if __name__ == "__main__":
    report = inventory()
    if "--save" in sys.argv:
        (ROOT.parent / "project-planning/evidence/phase1-routes.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({key:report[key] for key in ("status","operations","issues")}))
    else:
        print(json.dumps(report, indent=2))
    raise SystemExit(int(bool(report["issues"])))
