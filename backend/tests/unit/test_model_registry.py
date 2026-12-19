import json
from pathlib import Path
import subprocess
import sys

from alembic.config import Config
from alembic.script import ScriptDirectory


BACKEND = Path(__file__).resolve().parents[2]


def test_fresh_registry_covers_every_domain_table_and_configures_mappers():
    # A fresh process prevents API/test imports from hiding missing registrations.
    result = subprocess.run([sys.executable, "-c", '''
import ast, json
from pathlib import Path
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import postgresql
import app.model_registry
from app.models.base import Base
declared = set()
for path in Path("app/modules").glob("*/models/*.py"):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in node.targets):
            declared.add(ast.literal_eval(node.value))
assert declared == set(Base.metadata.tables), {"missing": sorted(declared - set(Base.metadata.tables)), "extra": sorted(set(Base.metadata.tables) - declared)}
configure_mappers()
for table in Base.metadata.tables.values():
    str(CreateTable(table).compile(dialect=postgresql.dialect()))
    for fk in table.foreign_keys:
        assert fk.column is not None
print(json.dumps({"registered_tables": len(declared)}))
'''], cwd=BACKEND, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["registered_tables"] >= 77


def test_migration_graph_has_one_connected_head():
    scripts = ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))
    assert len(scripts.get_heads()) == 1
    revisions = list(scripts.walk_revisions())
    assert len(revisions) == len(list((BACKEND / "app/migrations/versions").glob("*.py")))
    assert len({r.revision for r in revisions}) == len(revisions)


def test_audit_branch_constraint_matches_existing_migration():
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent

    fk = next(c for c in ConfigurationAuditEvent.__table__.foreign_key_constraints if c.name == "fk_config_audit_branch_org")
    assert [c.name for c in fk.columns] == ["branch_id", "organization_id"]
    assert [e.target_fullname for e in fk.elements] == ["branches.id", "branches.organization_id"]
    assert fk.ondelete == "CASCADE"
