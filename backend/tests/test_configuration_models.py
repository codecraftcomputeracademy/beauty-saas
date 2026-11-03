from app.model_registry import (  # noqa: F401
    BranchCapabilityOverride,
    CapabilityDefinition,
    CapabilityDependency,
    OrganizationCapability,
)
from app.models.base import Base


def test_configuration_models_are_registered_with_metadata():
    expected = {
        "capability_definitions",
        "capability_dependencies",
        "organization_capabilities",
        "branch_capability_overrides",
    }
    assert expected.issubset(Base.metadata.tables.keys())


def test_capability_definition_has_unique_key_and_classification_check():
    table = CapabilityDefinition.__table__
    assert any(
        constraint.name == "uq_capability_definitions_key"
        for constraint in table.constraints
    )
    assert any(
        constraint.name == "ck_capability_definitions_classification"
        for constraint in table.constraints
    )


def test_organization_capability_is_unique_per_organization_and_capability():
    table = OrganizationCapability.__table__
    unique = next(
        constraint
        for constraint in table.constraints
        if constraint.name == "uq_org_capabilities_org_capability"
    )
    assert {column.name for column in unique.columns} == {
        "organization_id",
        "capability_id",
    }


def test_branch_override_is_scoped_to_branch_organization_pair():
    table = BranchCapabilityOverride.__table__
    composite_fk = next(
        constraint
        for constraint in table.foreign_key_constraints
        if constraint.name == "fk_branch_capability_override_branch_org"
    )
    assert [column.name for column in composite_fk.columns] == [
        "branch_id",
        "organization_id",
    ]
    assert any(
        constraint.name == "uq_branch_capability_override"
        for constraint in table.constraints
    )


def test_capability_dependency_prevents_self_dependency():
    table = CapabilityDependency.__table__
    assert any(
        constraint.name == "ck_capability_dependency_not_self"
        for constraint in table.constraints
    )
