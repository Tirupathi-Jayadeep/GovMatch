"""add_result_status_to_eligibility_results

Revision ID: 0024040e2f98
Revises:
Create Date: 2026-10-18 10:42:37.812912
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0024040e2f98'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SQLite doesn't support ALTER TABLE ADD COLUMN ... NOT NULL DEFAULT
    # Create new table, copy data, drop old, rename new
    conn = op.get_bind()

    # Create the new eligibility_results table with result_status column
    op.create_table(
        '_eligibility_results_new',
        sa.MetaData(),
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('profile_id', sa.Integer(), nullable=False),
        sa.Column('post_id', sa.Integer(), nullable=False),
        sa.Column('verdict', sa.String(length=10), nullable=False),
        sa.Column('reasons', sa.String(length=1000), nullable=True),
        sa.Column('quoted_clause', sa.String(length=500), nullable=True),
        sa.Column('checked_on', sa.DateTime(), nullable=False),
        sa.Column('result_status', sa.String(length=20), nullable=False, server_default='pending'),
    )

    # Copy data from old table (SQLite allows this)
    conn.execute(sa.text("""
        INSERT INTO _eligibility_results_new (id, profile_id, post_id, verdict, reasons, quoted_clause, checked_on)
        SELECT id, profile_id, post_id, verdict, reasons, quoted_clause, checked_on
        FROM eligibility_results
    """))

    # Drop old table and rename new one
    op.execute("DROP TABLE eligibility_results")
    op.execute("ALTER TABLE _eligibility_results_new RENAME TO eligibility_results")


def downgrade() -> None:
    # Recreate the original table without result_status
    op.create_table(
        '_eligibility_results_old',
        sa.MetaData(),
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('profile_id', sa.Integer(), nullable=False),
        sa.Column('post_id', sa.Integer(), nullable=False),
        sa.Column('verdict', sa.String(length=10), nullable=False),
        sa.Column('reasons', sa.String(length=1000), nullable=True),
        sa.Column('quoted_clause', sa.String(length=500), nullable=True),
        sa.Column('checked_on', sa.DateTime(), nullable=False),
    )

    conn = op.get_bind()
    conn.execute(sa.text("""
        INSERT INTO _eligibility_results_old (id, profile_id, post_id, verdict, reasons, quoted_clause, checked_on)
        SELECT id, profile_id, post_id, verdict, reasons, quoted_clause, checked_on
        FROM eligibility_results
    """))

    op.execute("DROP TABLE eligibility_results")
    op.execute("ALTER TABLE _eligibility_results_old RENAME TO eligibility_results")
