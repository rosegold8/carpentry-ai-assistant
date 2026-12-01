"""Base de conocimiento del asistente (RAG): documentos, fragmentos con su vector y registro de consultas.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('rag_consultas',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('consulta', sa.String(length=300), nullable=False),
    sa.Column('resultados', sa.Integer(), nullable=False),
    sa.Column('mejor_puntuacion', sa.Float(), nullable=True),
    sa.Column('creado_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rag_consultas_creado_en'), 'rag_consultas', ['creado_en'], unique=False)
    op.create_table('rag_documentos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ruta', sa.String(length=190), nullable=False),
    sa.Column('titulo', sa.String(length=255), nullable=False),
    sa.Column('hash_contenido', sa.String(length=64), nullable=False),
    sa.Column('modelo', sa.String(length=150), nullable=False),
    sa.Column('num_chunks', sa.Integer(), server_default='0', nullable=False),
    sa.Column('tamano_bytes', sa.Integer(), server_default='0', nullable=False),
    sa.Column('indexado_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('ruta')
    )
    op.create_table('rag_chunks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('documento_id', sa.Integer(), nullable=False),
    sa.Column('orden', sa.Integer(), nullable=False),
    sa.Column('seccion', sa.String(length=255), server_default='', nullable=False),
    sa.Column('texto', sa.Text(), nullable=False),
    sa.Column('hash_contenido', sa.String(length=64), nullable=False),
    sa.Column('embedding', sa.LargeBinary(), nullable=False),
    sa.ForeignKeyConstraint(['documento_id'], ['rag_documentos.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rag_chunks_documento_id'), 'rag_chunks', ['documento_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_rag_chunks_documento_id'), table_name='rag_chunks')
    op.drop_table('rag_chunks')
    op.drop_table('rag_documentos')
    op.drop_index(op.f('ix_rag_consultas_creado_en'), table_name='rag_consultas')
    op.drop_table('rag_consultas')
