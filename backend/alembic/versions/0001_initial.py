"""Initial schema for PeriHub 4.0.

Squashed from all pre-4.0 migrations (no release shipped them). A database created from the old chain records
"0007_cluster_profiles" in alembic_version; run `alembic stamp --purge head` on it once - the schema is identical
except that its unused `projects`/`project_memberships` tables and nullable `project_id` columns stay behind
(harmless; drop them by hand if wanted). Also seeds the AM material presets.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-07

"""

import uuid
from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from app.support.am_presets import AM_PRESETS, SYSTEM_EMAIL

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("plan", sa.String(length=32), nullable=False, server_default="community"),
        sa.Column("licensed_seats", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("org_id", sa.String(length=36), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("auth_provider", sa.String(length=32), nullable=False, server_default="local"),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="member"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notify_job_emails", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("avatar_url", sa.String(length=2000), nullable=True),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_org_id", "users", ["org_id"])

    op.create_table(
        "oauth_identities",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("provider_subject", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "provider_subject", name="uq_oauth_provider_subject"),
    )
    op.create_index("ix_oauth_identities_user_id", "oauth_identities", ["user_id"])

    op.create_table(
        "api_keys",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("prefix", sa.String(length=12), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_api_keys_user_id", "api_keys", ["user_id"])

    op.create_table(
        "admin_settings",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("org_id", sa.String(length=36), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("key", "org_id", name="uq_admin_settings_key_org"),
    )

    op.create_table(
        "teams",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("org_id", sa.String(length=36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_teams_org_id", "teams", ["org_id"])

    op.create_table(
        "team_memberships",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("team_id", sa.String(length=36), sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("team_id", "user_id", name="uq_team_memberships_team_user"),
    )

    # Shared library resources, scoped by owner/org/team with a visibility level (support/rbac.py).
    for table, columns in (
        (
            "model_configs",
            [
                sa.Column("name", sa.String(length=255), nullable=False),
                sa.Column("description", sa.String(length=1000), nullable=True),
                sa.Column("config", sa.JSON(), nullable=False),
                sa.Column("visibility", sa.String(length=16), nullable=False, server_default="private"),
            ],
        ),
        (
            "materials",
            [
                sa.Column("name", sa.String(length=255), nullable=False),
                sa.Column("properties", sa.JSON(), nullable=False),
                sa.Column("visibility", sa.String(length=16), nullable=False, server_default="private"),
                sa.Column("source", sa.String(length=255), nullable=True),
            ],
        ),
    ):
        op.create_table(
            table,
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("owner_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("org_id", sa.String(length=36), sa.ForeignKey("organizations.id"), nullable=True),
            *columns,
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("team_id", sa.String(length=36), sa.ForeignKey("teams.id"), nullable=True),
            sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"),
        )
        for column in ("owner_id", "org_id", "team_id"):
            op.create_index(f"ix_{table}_{column}", table, [column])

    op.create_table(
        "job_queue_entries",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("org_id", sa.String(length=36), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("model_name", sa.String(length=255), nullable=False),
        sa.Column("model_folder_name", sa.String(length=255), nullable=False),
        sa.Column("remotepath", sa.String(length=1000), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="queued"),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="standard"),
        sa.Column("node_count", sa.Integer(), nullable=True),
        sa.Column("perilab_job_id", sa.Text(), nullable=True),
        sa.Column("solver_args", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("num_procs", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("job_ids", sa.Text(), nullable=False, server_default="-1"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.String(length=1000), nullable=True),
        sa.Column("solver", sa.String(length=16), nullable=False, server_default="local"),
    )
    op.create_index("ix_job_queue_entries_user_id", "job_queue_entries", ["user_id"])
    op.create_index("ix_job_queue_entries_org_id", "job_queue_entries", ["org_id"])
    op.create_index("ix_job_queue_entries_status", "job_queue_entries", ["status"])

    op.create_table(
        "cluster_profiles",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("host", sa.String(255), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False, server_default="22"),
        sa.Column("username", sa.String(255), nullable=False),
        sa.Column("account", sa.String(255), nullable=False),
        sa.Column("perilab_path", sa.String(1000), nullable=False),
        sa.Column("workdir", sa.String(1000), nullable=False, server_default="~/perihub"),
        sa.Column("partition", sa.String(255), nullable=False, server_default=""),
        sa.Column("time_limit", sa.String(32), nullable=False, server_default="01:00:00"),
        sa.Column("job_template", sa.Text(), nullable=True),
        sa.Column("public_key", sa.Text(), nullable=True),
        sa.Column("private_key_enc", sa.Text(), nullable=True),
        sa.Column("host_key", sa.Text(), nullable=True),
    )

    # AM material presets: system user + public PLA/PETG/ABS library materials. Plain table inserts, not the ORM
    # models (support/am_presets.seed): a later migration adding a column would break them on an empty database.
    now = datetime.now(timezone.utc)
    owner_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, SYSTEM_EMAIL))
    op.bulk_insert(
        sa.table(
            "users",
            sa.column("id"),
            sa.column("email"),
            sa.column("display_name"),
            sa.column("auth_provider"),
            sa.column("role"),
            sa.column("is_active", sa.Boolean),
            sa.column("created_at", sa.DateTime(timezone=True)),
            sa.column("notify_job_emails", sa.Boolean),
        ),
        [
            {
                "id": owner_id,
                "email": SYSTEM_EMAIL,
                "display_name": "PeriHub",
                "auth_provider": "local",
                "role": "viewer",
                "is_active": True,
                "created_at": now,
                "notify_job_emails": False,
            }
        ],
    )
    op.bulk_insert(
        sa.table(
            "materials",
            sa.column("id"),
            sa.column("owner_id"),
            sa.column("name"),
            sa.column("properties", sa.JSON),
            sa.column("visibility"),
            sa.column("source"),
            sa.column("created_at", sa.DateTime(timezone=True)),
            sa.column("updated_at", sa.DateTime(timezone=True)),
            sa.column("tags", sa.JSON),
        ),
        [
            {
                "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{SYSTEM_EMAIL}/{p['name']}")),
                "owner_id": owner_id,
                "name": p["name"],
                "properties": p["properties"],
                "visibility": "public",
                "source": p["source"],
                "created_at": now,
                "updated_at": now,
                "tags": p["tags"],
            }
            for p in AM_PRESETS
        ],
    )


def downgrade() -> None:
    # Indexes go with their tables; drop in reverse dependency order.
    for table in (
        "cluster_profiles",
        "job_queue_entries",
        "materials",
        "model_configs",
        "team_memberships",
        "teams",
        "admin_settings",
        "api_keys",
        "oauth_identities",
        "users",
        "organizations",
    ):
        op.drop_table(table)
