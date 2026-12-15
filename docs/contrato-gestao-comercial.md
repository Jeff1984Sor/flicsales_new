# Contrato — Gestão comercial (visão do gestor)

Protótipo: `docs/prototipo/v9/gestao-comercial.js` e `.css` (mesmas contas, textos e ordem dos blocos; sem o banner de
exemplo, sem o bloco "Experimente uma decisão" e sem o catálogo de campos, que são da demonstração).

## Acesso (já pronto em `core/permissoes.py`)
- Tela e `GET`: `comercial.gestao.ver`. Escritas: `comercial.gestao.editar`; metas exigem também `comercial.metas.editar`.
- Perfil **Gestor** vê toda a organização. **Gestor comercial** (novo) vê só ele e os membros das equipes ativas que lidera.
  **Comercial**, **Financeiro** e **Somente leitura** não têm a tela (o Gestor pode ligar na matriz de perfis).
- Escopo dos dados: `ctx.usuarios_visiveis("equipes")` E `ctx.usuarios_visiveis("registros")` (interseção; None = todos).
  `responsavel_id` fora do escopo → 404. Registro de outro → 404 (não revela). Quem não lidera ninguém vê só a si.

## Regras (funções puras em `app/domain/gestao_comercial.py`, com testes de mesa)
- Valor do negócio = **valor do contrato** (`sv.valor_contrato_de`); ganho = valor fechado (`valor_unico` da ganha).
- `mes` = `AAAA-MM` (padrão: mês de `sv.hoje()`); inválido → 400.
- meta = Σ alvo das metas `receita_unica_ganha` com `inicio`/`fim` = primeiro/último dia do mês, no escopo e nos filtros.
  Metas de pessoa e de equipe se sobrepõem: usa as de pessoa; só sem nenhuma de pessoa usa as de equipe/geral. Com
  responsável escolhido, só as dessa pessoa. Com funil escolhido, só as desse funil. `None` = não definida.
- ganho = Σ ganhas com `ganha_em` no mês; abertas do mês = `previsao_fechamento` no mês.
- ponderado = Σ valor × probabilidade da etapa; previsao = ganho + ponderado; falta = max(0, meta − ganho);
  descoberto = max(0, meta − previsao). Divisão por zero → `null`, nunca 0% inventado.
- Alertas por negócio aberto do mês: `sem_proxima_acao` (nenhuma atividade pendente vinculada), `acao_atrasada`
  (pendente mais próxima com prazo < hoje), `etapa_prolongada` (dias na etapa > limite_dias). Prioridades: com alerta,
  primeiro sem próxima ação, depois maior valor.
- conversão da pessoa = ganhas ÷ encerradas no mês (null sem encerradas). Pessoas em ordem ALFABÉTICA: sem ranking.

## API (`backend/app/modules/comercial/rotas_gestao_comercial.py`, incluir em `routes.py`)
Decimais como string. `GET /comercial/gestao?mes=&responsavel_id=&funil_id=` →
```
{ mes, hoje, meta: "80000.00"|null, ganho, ganhas_qtd, falta: str|null, ponderado, previsao, descoberto: str|null,
  realizado_pct: int|null, previsto_pct: int|null, abertas_qtd, abertas_valor, sem_previsao_qtd,
  leitura: {titulo, texto},                       // textos do protótipo, por regra
  responsaveis: [{id,nome}],                      // opções do filtro (só as visíveis)
  funis: [{id,nome}],
  equipe: [{responsavel_id, nome, ganho, meta: str|null, atingimento_pct: int|null, carteira, atencao_qtd,
            ganhas_qtd, encerradas_qtd, conversao_pct: int|null}],
  negocios: [{id, titulo, empresa_nome, responsavel_id, responsavel_nome, etapa_nome, probabilidade, valor, ponderado,
              necessidade, previsao_fechamento, alertas: [{tipo, rotulo, motivo}],
              atividade: {id, assunto, responsavel_id, prazo, objetivo}|null }],   // abertas do mês; prioridade primeiro
  funil: [{etapa, quantidade, valor, pct}],       // ordem do funil; mesma etapa em funis diferentes não se mistura
  plano: [{atividade_id, assunto, oportunidade_id, empresa_nome, responsavel_nome, prazo, situacao: "concluida"|"atrasada"|"programada"}],
  metas: [{id, nome, responsavel_nome, funil_nome, alvo}],
  formulas: {...}, pode: {acao: bool, metas: bool} }
```
`POST /comercial/gestao/oportunidades/{id}/acao` `{assunto, responsavel_id, prazo, orientacao?}` → `{atividade_id, criada}`.
Oportunidade aberta e no escopo; assunto 1–180; prazo ≥ hoje; responsável ativo e no escopo. Atualiza a atividade PENDENTE
mais próxima (assunto, responsável, prazo, objetivo=orientação) ou cria uma `tarefa`; grava `proxima_acao`/`prazo` na
oportunidade, evento no histórico e auditoria (antes → depois). Não envia mensagem. Não muda valor nem previsão.

`PUT /comercial/gestao/metas` `{metas: [{id, alvo}]}` → a mesma resposta do GET não é necessária: `{atualizadas: n}`.
Só metas `receita_unica_ganha` visíveis ao usuário; alvo > 0 (mesma regra de Metas); auditado; tudo ou nada.

## Tela (`frontend/app/(app)/comercial/gestao/page.tsx` + `frontend/components/gestao-comercial/*`, tipos em `frontend/lib/tipos-gestao-comercial.ts`)
Cabeçalho (eyebrow VISÃO DO GESTOR, "Entenda o resultado. Priorize os negócios. Apoie sua equipe.", "✧ Perguntar à IA" do
PageHeader, botão Editar metas) → filtros (mês, responsável, funil, guardados na URL) → 4 KPIs → "Leitura para decidir" +
Entender a previsão → Como estamos diante da meta? (barra ganho + previsão) ao lado de Onde está o valor do funil? →
Quem precisa de apoio? (tabela, botão Apoiar) → Negócios que pedem decisão → Plano de ação da equipe → Como os indicadores
são calculados. Drawers: Definir próxima ação, Apoiar <pessoa>, De onde vem a previsão?, Metas do mês. Sem `pode.acao`
/`pode.metas` os botões somem. Depois de salvar: invalidar gestão, oportunidades, atividades e metas. Receita aparece
como "vendas ganhas" / "valor do contrato" (nunca "valor único"). Estados de carregando, vazio e erro. Só tokens de cor.
