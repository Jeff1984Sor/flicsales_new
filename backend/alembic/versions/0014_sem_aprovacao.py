"""Fim das aprovações (decisão de 30/12/2026): contas a pagar e descontos não passam mais por aprovação.

Contas a pagar "pendente" deixam de ter situação de aprovação (as aprovadas ficam como histórico) e propostas
"em aprovação" voltam para rascunho, prontas para enviar.

Revision ID: 0014_sem_aprovacao
Revises: 0013_plano_contas
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0014_sem_aprovacao'
down_revision: Union[str, Sequence[str], None] = '0013_plano_contas'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    con = op.get_bind()
    con.execute(sa.text("UPDATE titulo SET aprovacao = NULL WHERE aprovacao = 'pendente'"))
    con.execute(sa.text("UPDATE proposta SET status = 'rascunho' WHERE status = 'em_aprovacao'"))


def downgrade() -> None:
    pass  # dados: não há como saber quais estavam pendentes
