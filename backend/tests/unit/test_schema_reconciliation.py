"""Compare repaired metadata to published migration definitions without a DB."""

import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest
import sqlalchemy as sa

import app.model_registry  # noqa: F401
from app.models.base import Base


VERSIONS = Path(__file__).resolve().parents[2] / "app/migrations/versions"


def recorded_tables(filename):
    spec = importlib.util.spec_from_file_location("published_schema", VERSIONS / filename)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    metadata = sa.MetaData()
    # No migration operation is executed against an engine or connection.
    migration.op = Mock()
    migration.op.create_table.side_effect = lambda name, *args, **kwargs: sa.Table(name, metadata, *args, **kwargs)
    migration.op.create_index.side_effect = lambda name, table, columns, **kwargs: sa.Index(name, *(metadata.tables[table].c[c] for c in columns), **kwargs)
    migration.upgrade()
    return metadata.tables


def foreign_keys(table):
    return {
        (fk.name, tuple(c.name for c in fk.columns), tuple(e.target_fullname for e in fk.elements), fk.ondelete)
        for fk in table.foreign_key_constraints
    }


def indexes(table):
    return {
        (i.name, tuple(c.name for c in i.columns), bool(i.unique), str(i.dialect_options["postgresql"]["where"]))
        for i in table.indexes
    }


@pytest.mark.parametrize("table", ["employee_employments", "employee_user_links"])
def test_employee_history_constraints_match_published_migration(table):
    published = recorded_tables("5bd8c301e740_employee_identity_and_employment_history.py")[table]
    actual = Base.metadata.tables[table]
    assert foreign_keys(actual) == foreign_keys(published)
    assert indexes(actual) == indexes(published)
    checks = lambda t: {(c.name, str(c.sqltext)) for c in t.constraints if isinstance(c, sa.CheckConstraint)}
    assert checks(actual) == checks(published)


def test_lead_indexes_match_published_migration():
    published = recorded_tables("4c7f2a9d1e30_add_customer_leads.py")["customer_leads"]
    assert indexes(Base.metadata.tables["customer_leads"]) == indexes(published)


def test_resource_validation_uses_the_migrated_branch_requirement_model():
    from app.modules.scheduling.services import resource_requirement_validation_service as validation

    assert "service_resource_requirements" not in Base.metadata.tables
    assert validation.BranchServiceResourceRequirement.__table__ is Base.metadata.tables["branch_service_resource_requirements"]
