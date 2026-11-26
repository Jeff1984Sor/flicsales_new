"""Chat interno do Comercial (contrato parte 3, §6). Funções puras: sem banco, sem relógio.

- Conversa direta: exatamente 2 usuários distintos; a "chave" (par ordenado) garante que pedir de novo devolve a mesma.
- Grupo: nome obrigatório (ou o da equipe); participantes = escolhidos (+ membros da equipe) + quem criou.
- Mensagem: texto de 1 a 4000 caracteres (sem contar espaços nas pontas); registro vinculado = tipo e id juntos.
- Não lidas: mensagens de OUTROS autores com id maior que a última lida. A marca de lida nunca anda para trás.
- O texto do chat é dado: nada aqui (nem a IA nesta fase) interpreta o conteúdo como instrução.
"""

from collections.abc import Iterable

from app.domain import RegraViolada

TEXTO_MAX = 4000
NOME_GRUPO_MAX = 120
RESUMO_MAX = 120
LIMITE_PADRAO = 50
LIMITE_MAX = 200

TIPOS_REGISTRO = ("oportunidade", "empresa", "pessoa", "proposta", "atividade")
_ROTA_REGISTRO = {
    "oportunidade": "/comercial/oportunidades",
    "empresa": "/comercial/empresas",
    "pessoa": "/comercial/pessoas",
    "proposta": "/comercial/propostas",
    "atividade": "/comercial/atividades",
}


def chave_direta(usuario_a: int, usuario_b: int) -> tuple[int, int]:
    """Par ordenado que identifica a conversa direta entre dois usuários (a ordem de quem pede não importa)."""
    if usuario_a == usuario_b:
        raise RegraViolada("Escolha outra pessoa para conversar.")
    return (min(usuario_a, usuario_b), max(usuario_a, usuario_b))


def validar_texto(texto: str | None) -> str:
    """Texto da mensagem sem espaços nas pontas; vazio ou acima de 4000 caracteres é recusado."""
    t = (texto or "").strip()
    if not t:
        raise RegraViolada("Escreva a mensagem antes de enviar.")
    if len(t) > TEXTO_MAX:
        raise RegraViolada(f"A mensagem passou de {TEXTO_MAX} caracteres. Divida em mais de uma mensagem.")
    return t


def validar_nome_grupo(nome: str | None, nome_equipe: str | None = None) -> str:
    """Nome do grupo (ou, sem nome, o da equipe). Até 120 caracteres."""
    n = " ".join((nome or "").split()) or " ".join((nome_equipe or "").split())
    if not n:
        raise RegraViolada("Dê um nome ao grupo.")
    if len(n) > NOME_GRUPO_MAX:
        raise RegraViolada(f"O nome do grupo pode ter até {NOME_GRUPO_MAX} caracteres.")
    return n


def participantes_grupo(criador_id: int, escolhidos: Iterable[int], membros_equipe: Iterable[int] = ()) -> list[int]:
    """Participantes do grupo, sem repetição, na ordem: quem criou, escolhidos, membros da equipe.
    Precisa haver ao menos mais uma pessoa além de quem criou."""
    vistos: list[int] = []
    for uid in [criador_id, *escolhidos, *membros_equipe]:
        if uid not in vistos:
            vistos.append(uid)
    if len(vistos) < 2:
        raise RegraViolada("Escolha ao menos uma pessoa (ou uma equipe com membros) para o grupo.")
    return vistos


def validar_registro(tipo: str | None, registro_id: int | None) -> tuple[str, int] | None:
    """Vínculo opcional de registro: tipo e id vêm juntos; tipo precisa ser um dos aceitos."""
    if tipo is None and registro_id is None:
        return None
    if tipo is None or registro_id is None:
        raise RegraViolada("Para vincular um registro, informe o tipo e o registro.")
    if tipo not in TIPOS_REGISTRO:
        raise RegraViolada("Tipo de registro não aceito. Use oportunidade, empresa, pessoa, proposta ou atividade.")
    return tipo, registro_id


def href_registro(tipo: str, registro_id: int) -> str:
    """Link da tela do registro (o front abre o drawer pelo ?id=)."""
    return f"{_ROTA_REGISTRO[tipo]}?id={registro_id}"


def resumo(texto: str, limite: int = RESUMO_MAX) -> str:
    """Prévia da última mensagem na lista de conversas (uma linha, corta com reticências)."""
    t = " ".join((texto or "").split())
    return t if len(t) <= limite else t[: limite - 1].rstrip() + "…"


def e_nao_lida(mensagem_id: int, autor_id: int, usuario_id: int, lida_ate_id: int | None) -> bool:
    """A mensagem conta como não lida para `usuario_id`? (as próprias nunca contam)."""
    return autor_id != usuario_id and mensagem_id > (lida_ate_id or 0)


def contar_nao_lidas(mensagens: Iterable[tuple[int, int]], usuario_id: int, lida_ate_id: int | None) -> int:
    """`mensagens` = pares (id, autor_id)."""
    return sum(1 for mid, autor in mensagens if e_nao_lida(mid, autor, usuario_id, lida_ate_id))


def nova_marca_lida(atual: int | None, ate_id: int, ultima_id: int | None) -> int | None:
    """Marca "lida até" depois de ler até `ate_id`: nunca volta e nunca passa da última mensagem da conversa."""
    if ate_id < 1:
        raise RegraViolada("Informe a última mensagem lida.")
    alvo = min(ate_id, ultima_id) if ultima_id is not None else None
    if alvo is None:
        return atual
    return max(atual or 0, alvo)


def limite_pagina(limite: int | None) -> int:
    """Tamanho da página de mensagens (padrão 50, entre 1 e 200)."""
    if limite is None:
        return LIMITE_PADRAO
    return max(1, min(LIMITE_MAX, limite))


def nome_conversa(tipo: str, nome: str | None, outros_nomes: list[str]) -> str:
    """Direta = nome do outro usuário; grupo = nome gravado."""
    if tipo == "direta":
        return outros_nomes[0] if outros_nomes else "Conversa"
    return nome or "Grupo"
