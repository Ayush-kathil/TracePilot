"""Make ix_services_name non-unique for multi-tenant service names.

Revision ID: e4f1a8c29b03
Revises: d9a4c2f18b01
Create Date: 2026-12-07 14:22:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e4f1a8c29b03"
down_revision: str | Sequence[str] | None = "d9a4c2f18b01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop global unique index on services.name so different projects can share service names."""
    op.drop_index(op.f("ix_services_name"), table_name="services")
    op.create_index(op.f("ix_services_name"), "services", ["name"], unique=False)


def downgrade() -> None:
    """Restore global unique index on services.name."""
    op.drop_index(op.f("ix_services_name"), table_name="services")
    op.create_index(op.f("ix_services_name"), "services", ["name"], unique=True)
