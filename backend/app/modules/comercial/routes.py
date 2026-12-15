"""API do Comercial (/api/comercial). O main.py descobre este `router` e exige login.

As permissões vêm do mapa padrão em app/core/permissoes.py (prefixos /comercial/oportunidades|funis, /atividades,
/comunicacoes, /propostas, /metas|forecast, /desempenho|dashboards|indicadores, /playbooks|modelos, /hoje); aqui só
refinamos as prévias, que não gravam nada e por isso exigem apenas `ver`.
"""

from fastapi import APIRouter

from app.core.permissoes import adicionar_regras
from app.modules.comercial import (
    rotas_chat,  # chat interno (contrato parte 3, §6); regras de permissão no próprio arquivo
    rotas_gestao,
    rotas_gestao_comercial,  # visão do gestor (docs/contrato-gestao-comercial.md)
    rotas_oportunidades,
    rotas_playbooks,  # playbooks versionados, card da etapa e aplicação do roteiro (contrato workflows)
    rotas_proposta_documento,
    rotas_trabalho,
    rotas_whatsapp,  # WhatsApp pela Evolution (contrato 11/2026, parte B)
)

adicionar_regras([
    ("POST", r"/comercial/indicadores/previa$", "comercial.desempenho.ver"),
    ("POST", r"/comercial/modelos/\d+/previa$", "comercial.recursos.ver"),
    # proposta automatizada + PDF (contrato 11/2026)
    ("*", r"/comercial/modelos-proposta", "comercial.recursos.*e"),
    ("POST", r"/comercial/oportunidades/\d+/proposta-automatica$", "comercial.propostas.editar"),
    # roteiro na oportunidade (T06): preparar a próxima atividade não grava nada → ver; ler → ver; gravar → editar
    ("POST", r"/comercial/playbook-aplicacoes/\d+/proxima-atividade$", "comercial.oportunidades.ver"),
    ("*", r"/comercial/playbook-aplicacoes", "comercial.oportunidades.*e"),
])

router = APIRouter(prefix="/comercial")
router.include_router(rotas_oportunidades.router)
router.include_router(rotas_trabalho.router)
router.include_router(rotas_gestao.router)
router.include_router(rotas_gestao_comercial.router)
router.include_router(rotas_playbooks.router)
router.include_router(rotas_proposta_documento.router)
router.include_router(rotas_whatsapp.router)
router.include_router(rotas_chat.router)
