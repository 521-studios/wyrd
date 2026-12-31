"""toponym_etymology_element.surface_ordinal — wyrd-z3me.

Revision ID: 0021_element_surface_ordinal
Revises: 0020_select_targets_indexes
Create Date: 2026-12-30

``ordinal`` keeps the order the scholar gave. ``surface_ordinal`` is the order
the elements have in the modern name, derived by ``derive-surface-order``. NULL
means not derived.
"""

from __future__ import annotations

from alembic import op

revision = "0021_element_surface_ordinal"
down_revision = "0020_select_targets_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE toponym_etymology_element ADD COLUMN surface_ordinal INTEGER")


def downgrade() -> None:
    op.execute("ALTER TABLE toponym_etymology_element DROP COLUMN surface_ordinal")
