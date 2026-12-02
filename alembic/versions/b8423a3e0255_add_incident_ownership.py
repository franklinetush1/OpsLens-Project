
"""Add incident ownership

Revision ID: b8423a3e0255
Revises: 3700706123e2
Create Date: 2026-12-02 19:30:04.881148
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8423a3e0255"
down_revision: Union[str, Sequence[str], None] = "3700706123e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("user_id", sa.Uuid(), nullable=False),
    )

    op.create_index(
        "ix_incidents_user_id",
        "incidents",
        ["user_id"],
        unique=False,
    )

    op.create_foreign_key(
        "fk_incidents_user_id_users",
        "incidents",
        "users",
        ["user_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_incidents_user_id_users",
        "incidents",
        type_="foreignkey",
    )

    op.drop_index(
        "ix_incidents_user_id",
        table_name="incidents",
    )

    op.drop_column("incidents", "user_id")
