"""add folder_members and folder_invites tables for folder RBAC sharing

Revision ID: c4e9a1b2d3f0
Revises: b7d2e8f1c4a9
Create Date: 2026-12-25 09:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "c4e9a1b2d3f0"
down_revision: Union[str, None] = "b7d2e8f1c4a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "folder_members",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("folder_id", sa.UUID(), nullable=False),
        sa.Column("profile_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="viewer"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["folder_id"], ["folders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("folder_id", "profile_id", name="uq_folder_members_folder_profile"),
    )
    op.create_index("ix_folder_members_folder_id", "folder_members", ["folder_id"], unique=False)
    op.create_index("ix_folder_members_profile_id", "folder_members", ["profile_id"], unique=False)

    op.create_table(
        "folder_invites",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("folder_id", sa.UUID(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("invite_code", sa.String(length=64), nullable=False),
        sa.Column("invited_email", sa.String(length=320), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="viewer"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["folder_id"], ["folders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invite_code"),
    )
    op.create_index("ix_folder_invites_folder_id", "folder_invites", ["folder_id"], unique=False)
    op.create_index("ix_folder_invites_invite_code", "folder_invites", ["invite_code"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_folder_invites_invite_code", table_name="folder_invites")
    op.drop_index("ix_folder_invites_folder_id", table_name="folder_invites")
    op.drop_table("folder_invites")

    op.drop_index("ix_folder_members_profile_id", table_name="folder_members")
    op.drop_index("ix_folder_members_folder_id", table_name="folder_members")
    op.drop_table("folder_members")
