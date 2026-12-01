"""Presupuestos: texto de la solicitud que el cliente envía desde la web.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('presupuestos', sa.Column('solicitud', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('presupuestos', 'solicitud')
