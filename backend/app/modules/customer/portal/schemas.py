from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from datetime import datetime
from uuid import UUID

from app.modules.customer.portal.security import login_key


class PortalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class LoginInput(PortalInput):
    username: str = Field(min_length=1, max_length=80)
    password: SecretStr = Field(min_length=1, max_length=128)


class InvitationProofInput(PortalInput):
    account_id: UUID
    challenge_id: UUID
    token: SecretStr = Field(min_length=32, max_length=100)


class ActivationInput(InvitationProofInput):
    username: str = Field(min_length=3, max_length=80)
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def normalized_username(cls, value):
        return login_key(value)

    @field_validator("password")
    @classmethod
    def nonblank_password(cls, value):
        if not value.get_secret_value().strip():
            raise ValueError("Choose a password containing non-space characters")
        return value


class RemoteRecoveryInput(PortalInput):
    username: str = Field(min_length=1, max_length=80)
    recovery_code: SecretStr = Field(min_length=1, max_length=80)


class PasswordResetInput(PortalInput):
    account_id: UUID
    challenge_id: UUID
    token: SecretStr = Field(min_length=32, max_length=100)
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("password")
    @classmethod
    def nonblank_password(cls, value):
        if not value.get_secret_value().strip():
            raise ValueError("Choose a password containing non-space characters")
        return value


class StaffAccessInput(PortalInput):
    expected_customer_updated_at: datetime
    reason: str = Field(min_length=3, max_length=500)


class StaffRecoveryApproval(PortalInput):
    expected_generation: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=500)
    actor_password: SecretStr = Field(min_length=1, max_length=128)


class InPersonRecoveryInput(StaffRecoveryApproval):
    identity_verified_in_person: bool


class PortalStatusInput(StaffRecoveryApproval):
    status: str = Field(pattern="^(ACTIVE|DISABLED)$")
