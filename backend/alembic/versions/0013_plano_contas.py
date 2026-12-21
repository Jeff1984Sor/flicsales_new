"""Plano de contas com código hierárquico (1, 1.1…) e empresas de vendas ganhas como Cliente.

Revision ID: 0013_plano_contas
Revises: 0012_anexos
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0013_plano_contas'
down_revision: Union[str, Sequence[str], None] = '0012_anexos'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('categoria', schema=None) as batch_op:
        batch_op.add_column(sa.Column('codigo', sa.String(length=20), nullable=True))
        batch_op.create_unique_constraint(op.f('uq_categoria_codigo'), ['codigo'])

    # códigos para o que já existe: principais na ordem receitas → despesas (por nome); subcontas pai.N
    con = op.get_bind()
    linhas = con.execute(sa.text("SELECT id, nome, natureza, superior_id FROM categoria")).fetchall()
    filhos: dict = {}
    ids = {r.id for r in linhas}
    for r in linhas:
        filhos.setdefault(r.superior_id if r.superior_id in ids else None, []).append(r)
    ordem = lambda r: (0 if r.natureza == "receita" else 1, (r.nome or "").lower(), r.id)  # noqa: E731
    vistos: set = set()

    def numerar(pai, prefixo: str) -> None:
        for i, r in enumerate(sorted(filhos.get(pai, []), key=ordem), start=1):
            if r.id in vistos:
                continue
            vistos.add(r.id)
            codigo = f"{prefixo}{i}"
            con.execute(sa.text("UPDATE categoria SET codigo = :c WHERE id = :i"), {"c": codigo, "i": r.id})
            numerar(r.id, f"{codigo}.")

    numerar(None, "")

    # venda ganha → a empresa é Cliente (e deixa de ser Prospect)
    con.execute(sa.text(
        "UPDATE empresa SET papel_cliente = :v, papel_prospect = :f WHERE id IN "
        "(SELECT empresa_id FROM oportunidade WHERE resultado = 'ganha' AND empresa_id IS NOT NULL)"),
        {"v": True, "f": False})


def downgrade() -> None:
    with op.batch_alter_table('categoria', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('uq_categoria_codigo'), type_='unique')
        batch_op.drop_column('codigo')
