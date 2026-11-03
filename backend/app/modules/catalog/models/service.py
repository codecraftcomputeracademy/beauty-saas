from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Service(Base):
    __tablename__ = "services"

    __table_args__ = (
        ForeignKeyConstraint(
            ["category_id", "organization_id"],
            [
                "service_categories.id",
                "service_categories.organization_id",
            ],
            name="fk_services_category_same_org",
        ),
        Index(
            "uq_services_global_organization_code",
            "organization_id", "code", unique=True,
            postgresql_where=(text("branch_id IS NULL")),
        ),
        Index(
            "uq_services_global_organization_name",
            "organization_id", "name", unique=True,
            postgresql_where=(text("branch_id IS NULL")),
        ),
        Index(
            "uq_services_branch_code",
            "organization_id", "branch_id", "code", unique=True,
            postgresql_where=(text("branch_id IS NOT NULL")),
        ),
        Index(
            "uq_services_branch_name",
            "organization_id", "branch_id", "name", unique=True,
            postgresql_where=(text("branch_id IS NOT NULL")),
        ),
        ForeignKeyConstraint(
            ["branch_id", "organization_id"],
            ["branches.id", "branches.organization_id"],
            name="fk_services_branch_same_org",
        ),
        ForeignKeyConstraint(
            ["service_audience_id", "organization_id"],
            ["service_audiences.id", "service_audiences.organization_id"],
            name="fk_services_audience_same_org",
        ),
        UniqueConstraint(
            "id",
            "organization_id",
            name="uq_services_id_organization",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )

    category_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    service_audience_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    # NULL means organization-wide catalog service; otherwise branch-created service.
    branch_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=True,
        index=True,
    )

    code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    image_file_key: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    duration_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVE",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
