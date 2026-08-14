"""Add unique constraint to players table

Revision ID: add_unique_hero_name
Revises: 
Create Date: 2026-08-14

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_unique_hero_name'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # First, handle existing duplicates by appending a number to duplicates
    # This ensures the unique constraint can be added without errors
    op.execute("""
        UPDATE players p1
        SET hero_name = p1.hero_name || '_' || (
            SELECT COUNT(*) + 1
            FROM players p2
            WHERE p2.user_id = p1.user_id
            AND p2.hero_name = p1.hero_name
            AND p2.id < p1.id
        )
        WHERE EXISTS (
            SELECT 1
            FROM players p2
            WHERE p2.user_id = p1.user_id
            AND p2.hero_name = p1.hero_name
            AND p2.id < p1.id
        )
        AND p1.hero_name IS NOT NULL
    """)
    
    # Add the unique constraint
    op.create_unique_constraint('uq_user_hero_name', 'players', ['user_id', 'hero_name'])


def downgrade() -> None:
    # Remove the unique constraint
    op.drop_constraint('uq_user_hero_name', 'players', type_='unique')
