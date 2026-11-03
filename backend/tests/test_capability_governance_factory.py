import inspect

from fastapi import FastAPI

from app.modules.configuration.services.capability_governance import (
    build_capability_change_service,
    configure_capability_governance,
)


class _UnusedSession:
    """Factory construction must not execute database operations."""


def test_capability_service_factory_is_synchronous():
    service = build_capability_change_service(_UnusedSession())
    assert not inspect.isawaitable(service)
    assert service is not None


def test_capability_governance_registration_sets_app_factory():
    app = FastAPI()
    configure_capability_governance(app)
    assert callable(app.state.configuration_change_service_factory)


def test_registered_factory_returns_service_synchronously():
    app = FastAPI()
    configure_capability_governance(app)
    service = app.state.configuration_change_service_factory(_UnusedSession())
    assert not inspect.isawaitable(service)
    assert service is not None
