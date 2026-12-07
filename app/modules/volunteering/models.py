from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db_base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.modules.volunteering.catalog import VolunteerResponseStatus, VolunteerTaskStatus


class VolunteerTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "volunteer_tasks"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    address_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organization_addresses.id", ondelete="SET NULL"), index=True
    )

    title: Mapped[str] = mapped_column(String(200))
    help_type: Mapped[str] = mapped_column(String(120), index=True)
    description: Mapped[str] = mapped_column(Text)
    requirements: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    city: Mapped[str] = mapped_column(String(100), index=True)
    address_line: Mapped[str] = mapped_column(String(300))

    event_date: Mapped[date] = mapped_column(Date, index=True)
    time_from: Mapped[time] = mapped_column(Time)
    time_to: Mapped[time] = mapped_column(Time)

    volunteers_needed: Mapped[int] = mapped_column(Integer)
    status: Mapped[VolunteerTaskStatus] = mapped_column(
        str_enum(VolunteerTaskStatus, length=32),
        default=VolunteerTaskStatus.DRAFT,
        server_default=VolunteerTaskStatus.DRAFT.value,
        index=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    address = relationship("OrganizationAddress")
    created_by = relationship("User", foreign_keys=[created_by_id])
    responses: Mapped[list[VolunteerResponse]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class VolunteerResponse(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "volunteer_responses"
    __table_args__ = (
        UniqueConstraint("task_id", "user_id", name="uq_volunteer_responses_task_user"),
    )

    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("volunteer_tasks.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[VolunteerResponseStatus] = mapped_column(
        str_enum(VolunteerResponseStatus, length=32),
        default=VolunteerResponseStatus.PENDING,
        server_default=VolunteerResponseStatus.PENDING.value,
        index=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    task: Mapped[VolunteerTask] = relationship(back_populates="responses")
    user = relationship("User")
