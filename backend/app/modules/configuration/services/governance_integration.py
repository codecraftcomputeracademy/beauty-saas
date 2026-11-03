"""Application wiring for configuration governance.

The domain-specific callbacks are intentionally supplied by the host application:
this module must not guess how each configuration subject is persisted.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable
from uuid import UUID

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.configuration.services.change_execution_service import ChangeExecutionService

CurrentValuesLoader = Callable[[UUID, UUID | None, str], Awaitable[dict]]
ImpactAnalyzer = Callable[[UUID, UUID | None, str, dict], Awaitable[tuple[list[dict], list[dict]]]]
SensitiveChangeChecker = Callable[[str, dict, dict], Awaitable[bool]]
ApplyHandler = Callable[[AsyncSession, object], Awaitable[None]]


@dataclass(frozen=True)
class ConfigurationGovernanceHandlers:
    """Trusted server-side handlers; never construct these from request data."""
    current_values_loader: CurrentValuesLoader
    impact_analyzer: ImpactAnalyzer
    sensitive_change_checker: SensitiveChangeChecker
    apply_handler: ApplyHandler


def configure_configuration_governance(app: FastAPI, handlers: ConfigurationGovernanceHandlers) -> None:
    """Register the request-scoped service factory on ``app.state``."""
    if not isinstance(handlers, ConfigurationGovernanceHandlers):
        raise TypeError("handlers must be ConfigurationGovernanceHandlers")

    def factory(session: AsyncSession) -> ChangeExecutionService:
        async def permission_checker(
            organization_id: UUID, user_id: UUID, permission_code: str, branch_id: UUID | None
        ) -> bool:
            return await AuthorizationService(session).has_permission(
                organization_id=organization_id,
                user_id=user_id,
                permission_code=permission_code,
                branch_id=branch_id,
            )

        return ChangeExecutionService(
            session,
            permission_checker=permission_checker,
            current_values_loader=handlers.current_values_loader,
            impact_analyzer=handlers.impact_analyzer,
            sensitive_change_checker=handlers.sensitive_change_checker,
            apply_handler=handlers.apply_handler,
        )

    app.state.configuration_change_service_factory = factory
