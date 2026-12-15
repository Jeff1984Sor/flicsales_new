"""Anexos em qualquer registro (tabela `anexo`, tipo + id do registro).

Revision ID: 0012_anexos
Revises: 0011_workflows
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

import app.core.db

revision: str = '0012_anexos'
down_revision: Union[str, Sequence[str], None] = '0011_workflows'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'anexo',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('objeto_tipo', sa.String(length=30), nullable=False),
        sa.Column('objeto_id', sa.Integer(), nullable=False),
        sa.Column('nome', sa.String(length=200), nullable=False),
        sa.Column('mime', sa.String(length=100), nullable=True),
        sa.Column('tamanho', sa.Integer(), nullable=False),
        sa.Column('caminho', sa.String(length=300), nullable=False),
        sa.Column('enviado_por_id', sa.Integer(), nullable=True),
        sa.Column('ativo', sa.Boolean(), server_default='1', nullable=False),
        sa.Column('criado_em', app.core.db.UtcDateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('atualizado_em', app.core.db.UtcDateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['enviado_por_id'], ['usuario.id'], name=op.f('fk_anexo_enviado_por_id_usuario')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_anexo')),
    )
    op.create_index('ix_anexo_objeto', 'anexo', ['objeto_tipo', 'objeto_id'])


def downgrade() -> None:
    op.drop_index('ix_anexo_objeto', table_name='anexo')
    op.drop_table('anexo')
