from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("volunteer_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("users", sa.Column("volunteer_skills", sa.Text(), nullable=True))

    op.create_table(
        "volunteer_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("address_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("help_type", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("requirements", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("address_line", sa.String(length=300), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("time_from", sa.Time(), nullable=False),
        sa.Column("time_to", sa.Time(), nullable=False),
        sa.Column("volunteers_needed", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["address_id"], ["organization_addresses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_volunteer_tasks_organization_id"), "volunteer_tasks", ["organization_id"])
    op.create_index(op.f("ix_volunteer_tasks_created_by_id"), "volunteer_tasks", ["created_by_id"])
    op.create_index(op.f("ix_volunteer_tasks_address_id"), "volunteer_tasks", ["address_id"])
    op.create_index(op.f("ix_volunteer_tasks_help_type"), "volunteer_tasks", ["help_type"])
    op.create_index(op.f("ix_volunteer_tasks_city"), "volunteer_tasks", ["city"])
    op.create_index(op.f("ix_volunteer_tasks_event_date"), "volunteer_tasks", ["event_date"])
    op.create_index(op.f("ix_volunteer_tasks_status"), "volunteer_tasks", ["status"])

    op.create_table(
        "volunteer_responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["volunteer_tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "user_id", name="uq_volunteer_responses_task_user"),
    )
    op.create_index(op.f("ix_volunteer_responses_task_id"), "volunteer_responses", ["task_id"])
    op.create_index(op.f("ix_volunteer_responses_user_id"), "volunteer_responses", ["user_id"])
    op.create_index(op.f("ix_volunteer_responses_status"), "volunteer_responses", ["status"])


def downgrade() -> None:
    op.drop_index(op.f("ix_volunteer_responses_status"), table_name="volunteer_responses")
    op.drop_index(op.f("ix_volunteer_responses_user_id"), table_name="volunteer_responses")
    op.drop_index(op.f("ix_volunteer_responses_task_id"), table_name="volunteer_responses")
    op.drop_table("volunteer_responses")

    op.drop_index(op.f("ix_volunteer_tasks_status"), table_name="volunteer_tasks")
    op.drop_index(op.f("ix_volunteer_tasks_event_date"), table_name="volunteer_tasks")
    op.drop_index(op.f("ix_volunteer_tasks_city"), table_name="volunteer_tasks")
    op.drop_index(op.f("ix_volunteer_tasks_help_type"), table_name="volunteer_tasks")
    op.drop_index(op.f("ix_volunteer_tasks_address_id"), table_name="volunteer_tasks")
    op.drop_index(op.f("ix_volunteer_tasks_created_by_id"), table_name="volunteer_tasks")
    op.drop_index(op.f("ix_volunteer_tasks_organization_id"), table_name="volunteer_tasks")
    op.drop_table("volunteer_tasks")

    op.drop_column("users", "volunteer_skills")
    op.drop_column("users", "volunteer_enabled")
