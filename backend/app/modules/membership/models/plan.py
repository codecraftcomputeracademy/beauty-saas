from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base

class BenefitPlan(Base):
    __tablename__ = "benefit_plans"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_benefit_plan_org"),
        ForeignKeyConstraint(["created_by_user_id","organization_id"], ["users.id","users.organization_id"], name="fk_benefit_plan_actor"),
        UniqueConstraint("id","organization_id",name="uq_benefit_plan_scope"),
        UniqueConstraint("organization_id","code",name="uq_benefit_plan_code"),
        CheckConstraint("kind IN ('MEMBERSHIP','PACKAGE')",name="ck_benefit_plan_kind"),
        CheckConstraint("status IN ('ACTIVE','ARCHIVED') AND revision > 0",name="ck_benefit_plan_state"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True,default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    code: Mapped[str] = mapped_column(String(50),nullable=False)
    kind: Mapped[str] = mapped_column(String(20),nullable=False)
    status: Mapped[str] = mapped_column(String(20),nullable=False,default="ACTIVE")
    revision: Mapped[int] = mapped_column(Integer,nullable=False,default=1)
    created_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())

class BenefitPlanVersion(Base):
    __tablename__ = "benefit_plan_versions"
    __table_args__ = (
        ForeignKeyConstraint(["plan_id","organization_id"], ["benefit_plans.id","benefit_plans.organization_id"], name="fk_benefit_version_plan"),
        ForeignKeyConstraint(["created_by_user_id","organization_id"], ["users.id","users.organization_id"], name="fk_benefit_version_actor"),
        UniqueConstraint("id","organization_id",name="uq_benefit_version_scope"),
        UniqueConstraint("organization_id","plan_id","revision",name="uq_benefit_version_revision"),
        CheckConstraint("revision > 0 AND jsonb_typeof(definition) = 'object'",name="ck_benefit_version_definition"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True,default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    plan_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    revision: Mapped[int] = mapped_column(Integer,nullable=False)
    definition: Mapped[dict] = mapped_column(JSONB,nullable=False)
    reason: Mapped[str] = mapped_column(String(500),nullable=False)
    created_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())
