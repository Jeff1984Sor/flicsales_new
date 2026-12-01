# Contrato — Workflows, Playbooks e integração na oportunidade

**Enunciado (leia inteiro):** `C:\Users\JEFFER~1\AppData\Local\Temp\claude\d050e94a79ce0ad5\12310e52-2b83-48fe-8e69-46bf197b84a0\scratchpad\wf\texto.txt`
(especificação "FlicSales_Especificacao_Workflows_Playbooks_e_Oportunidades.docx", v1.0, 01/12/2026: telas T01–T07,
regras, critérios de aceite AC01–AC20).
**Protótipo de referência (mockup v9)** salvo em `docs/prototipo/v9/` — `index.html` + `fluxos-de-trabalho.js/.css`
(T01–T03) e `playbooks-integrados.js/.css` (T04–T07). Leia o JS da sua parte para copiar textos, ordem e layout.
O mockup usa dados fictícios e datas fixas: a versão real usa o banco, o usuário logado e `app.core.db.hoje()`.

## Já feito pelo orquestrador (não refaça; precisa mudar modelo → "Pedidos")

- **Migração `0011_workflows`** + modelos:
  - `orquestracao/models.py`: `Fluxo` (nome, modelo revisao|aprovacao|distribuicao|tarefa, aplicacao
    comercial|financeiro|geral, situacao rascunho|ativo|pausado, `config` JSON por ramo, `versao`, `estado` JSON da
    distribuição, autor, ativado_em), `FluxoVersao` (snapshot imutável), `FluxoExecucao` (fluxo, versão usada, modulo,
    evento, **ocorrencia** — único por fluxo+módulo+ocorrência —, objeto_tipo/id/**revisao**, situacao,
    responsavel_atual, prazo, motivo, decisão, historico JSON, `teste`, concluida_em).
  - `comercial/models.py`: `Playbook.versao`/`versao_atual_id`; `PlaybookVersao` (conteúdo imutável; perguntas e
    criterios = `[{"id","texto"}]`); `OportunidadeEtapaEntrada` (oportunidade, funil, etapa, entrou_em, **ocorrencia**
    única); `PlaybookAplicacao` (oportunidade + entrada + versão, respostas `{pergunta_id: texto}`,
    criterios_marcados `[id]`, observacoes, confirmada_em/por, confirmacao_origem, **revisao** p/ concorrência).
  - `Atividade`: `modulo` (comercial|financeiro), `titulo_id`, `fluxo_execucao_id`, `playbook_versao_id`,
    `playbook_aplicacao_id`, `exige_consulta`, `concluida_por_id`.
  - Playbooks existentes viraram versão 1 (uma linha do texto antigo = um item p1/c1…).
- **Permissão nova** `orquestracao.fluxos` (ver/editar), prefixo `/orquestracao/fluxos*` já mapeado. Comercial e
  Financeiro padrão (e perfis que viam Automações) têm `.ver`; configurar = `.editar`.
- **Pontos de encaixe com assinatura fixa** (stubs criados; cada agente implementa o seu):
  - `app/modules/orquestracao/fluxos_servico.py::disparar(db, *, evento, modulo, objeto_tipo, objeto_id, ocorrencia,
    dados=None, usuario_id=None) -> list[FluxoExecucao]` — **B-Fluxos implementa**. Eventos e quem chama estão no
    docstring.
  - `app/modules/comercial/servico_playbook.py`: `registrar_entrada_etapa`, `entrada_atual`, `versao_ativa`,
    `obter_ou_criar_aplicacao` — **B-Playbooks implementa**; o B-Fluxos usa para anexar o roteiro à tarefa.

## Divisão

| Agente | Escopo (só mexe nisso) |
|---|---|
| **B-Fluxos** | `app/modules/orquestracao/fluxos*.py`/`rotas_fluxos.py`, `app/domain/fluxos.py` (+ `dias_uteis`), `tests/orquestracao/test_fluxos*.py`, ganchos no Financeiro (`app/modules/financeiro/**`: pagamento encaminhado p/ aprovação, aprovar pela tela Aprovações atualiza a execução, worker de vencidos, rota `/financeiro/tarefas`) e no Núcleo (cadastro de empresa salvo). `semear_fluxos(db)` em `orquestracao/fluxos_seed.py` (o orquestrador liga no seed). |
| **B-Playbooks** | `app/modules/comercial/**` (playbooks versionados, `servico_playbook.py`, card da oportunidade, aplicação/T06, atividades), `app/domain/playbook.py`, `tests/comercial/test_playbook*.py`, `app/seed.py` (só o playbook "Discovery consultivo" do exemplo). **Chama `fluxos_servico.disparar`** nos pontos do Comercial. |
| **F-Fluxos** | `app/(app)/nucleo/fluxos/**`, `components/fluxos/**`, `lib/tipos-fluxos.ts`, `app/(app)/financeiro/tarefas/**` + linha do nav (Núcleo: Fluxos de trabalho no grupo PLATAFORMA, depois de Automações; Financeiro: Tarefas em OPERAÇÃO), card em Núcleo › Administração. |
| **F-Playbooks** | `app/(app)/comercial/playbooks/**`, `app/(app)/comercial/atividades/**`, `components/comercial/**` (card na oportunidade, T06, preparar próxima atividade), `components/playbooks/**`, `lib/tipos-comercial.ts`. **T06 deve ser um componente reutilizável** (`components/playbooks/consulta-playbook.tsx`, props `{aplicacaoId? , oportunidadeId?, atividadeId?, aberto, onFechar}`) — o F-Fluxos abre o mesmo componente na execução. |

---

## B-Fluxos (T01–T03, execução — seções 01–04, 09, 10, 12, 14 do enunciado)

**Domínio puro `app/domain/fluxos.py` (testado):** validação do config por modelo/área (passo Regra e Responsáveis:
percentual 0–100, limite ≥ 0, atraso mínimo inteiro > 0, prazo 0–30 dias úteis, nome da tarefa obrigatório com
variáveis permitidas `{{empresa}}`, `{{contato}}`, `{{oportunidade}}`, `{{titulo}}`, `{{etapa}}`, `{{responsavel}}`),
"maior que" estrito, **conflitos** na ativação (mesmo modelo+área; distribuição comercial "Todas" conflita com qualquer
origem; tarefa comercial compara funil+etapa; Geral valida os dois ramos; devolve qual fluxo/regra conflita),
**frase da regra** (passo Conferir), **dias úteis** (seg–sex, sem feriados; devolva o texto "Calendário: segunda a
sexta, sem feriados configurados (America/Sao_Paulo)"), **alternância/menor carteira** com desempate estável (ordem
configurada), máquina de situações da execução (quais ações valem em cada situação).

**Formato do `config`** (escolha e documente em "Entregue"; sugestão): `{"comercial": {"regra": {...}, "responsavel_id",
"participantes": [ids], "forma": "alternada|menor_carteira", "tarefa": "texto", "prazo_dias": 2, "playbook": {"modo":
"nenhum|automatico|especifico", "playbook_id"}, "exigir_consulta": bool}, "financeiro": {...}}`. Em Geral, os dois
ramos; o ramo financeiro **nunca** recebe playbook.

**Execução (`disparar`)** — idempotente pela ocorrência (AC13); nova ocorrência legítima = nova execução (AC14):
- Revisão de cadastro (empresa sem e-mail financeiro): execução `aguardando_revisao` para o responsável; ações
  concluir revisão / solicitar ajustes (motivo) → `em_ajustes` para o responsável do cadastro → reenviar.
- Aprovação comercial (proposta em aprovação com desconto > X%): `aguardando_aprovacao`; aprovar → proposta
  `aprovada_internamente` + tarefa de envio para o vendedor (responsável da proposta), com playbook se configurado;
  ajustes (motivo) → proposta volta a rascunho p/ nova versão; reprovar (motivo) encerra.
- Aprovação financeira (título a pagar com valor > limite): aprovar → `titulo.aprovacao='aprovado'` + tarefa
  financeira "Programar pagamento" (modulo financeiro, titulo_id). **Saldo não muda** (só baixa). Aprovar pela tela
  Aprovações (rota atual) também fecha a execução pendente ("decidido em Aprovações").
- **Dados alterados** (AC16): `objeto_revisao` = carimbo do objeto (ex.: proposta versao+total+desconto; título
  valor_original+vencimento+saldo). Decidir com carimbo diferente → interromper, registrar no histórico e devolver 409
  `{detail, revisao_atual}` para nova análise.
- Distribuição comercial (oportunidade criada, origem Site/Evento/Indicação/Todas): escolhe participante ativo com
  acesso ao Comercial (alternada/menor carteira), preenche responsável da oportunidade e do contato, cria tarefa de
  primeiro atendimento; sem elegível → `excecao` (fila de exceções, AC17). Distribuição financeira (título vencido):
  cria `Cobranca` de acompanhamento (se o modelo permitir; senão só a tarefa) + tarefa financeira.
- Tarefa comercial (entrada na etapa X do funil Y): tarefa para o **responsável atual** da oportunidade, prazo em
  dias úteis, `fluxo_execucao_id`; playbook automático (`servico_playbook.versao_ativa`) ou específico; se houver,
  `playbook_versao_id`, `playbook_aplicacao_id` (`obter_ou_criar_aplicacao` com a entrada da ocorrência) e
  `exige_consulta`. Tarefa financeira (vencido): tarefa financeira com titulo_id.
- Toda criação/decisão audita (`fluxo.*`). Rascunho → ativo exige validação + conflitos; pausado não inicia novas
  execuções; editar definição ativa = nova versão (execuções em curso preservam a sua).

**Rotas `/orquestracao/fluxos`** (com `ctx` e permissões; aplicação Geral exige poder configurar os dois módulos —
`comercial.*`/`financeiro.*` de edição correspondentes + `orquestracao.fluxos.editar`): listar com filtro
aplicacao + indicadores; obter; criar (rascunho); atualizar; `conferir` (frase + conflitos, sem salvar); ativar;
pausar; modelos iniciais (catálogo dos 4 modelos com exemplos); pendências (execuções aguardando/em ajustes/exceção que
o usuário pode ver); histórico (paginado); execução detalhe (com tarefas geradas e histórico); decidir
`{acao, motivo?, revisao}`; **simular entrada de teste** `{fluxo_id, modulo, objeto_id}` → o que aconteceria (quem
receberia, tarefa, prazo, playbook) **sem gravar** (separado do recebimento real). O usuário só vê execuções dos
módulos a que tem acesso. Decidir: só o responsável atual (ou admin).
**`/financeiro/tarefas`**: lista de atividades `modulo='financeiro'` (filtros situação/responsável), concluir.
**Worker** `titulo_vencido` (registrar_tarefa).

## B-Playbooks (T04–T07 — seções 05–08, 09, 11, 13 do enunciado)

- **Playbooks versionados (T04)**: CRUD em `/comercial/playbooks` com os campos da tabela da seção 05 (nome, funil,
  etapa do funil, objetivo, perguntas `[{id,texto}]`, critérios ≥ 1, objeções, próxima ação sugerida, responsável pelo
  conteúdo, situação Ativo/Pausado). Mudança de conteúdo/vínculo/orientação → nova `PlaybookVersao` e `versao`+1.
  Um só **ativo por funil+etapa** (conflito informado antes de salvar a ativação → 400 com o nome do outro).
  Saída: card com vínculos de uso (aplicações/tarefas), versão, autor e data. Manter compatibilidade com quem usa a
  rota hoje (Playbooks atuais, IA) — se mudar o formato, atualize os testes antigos.
- **Entradas de etapa**: criar oportunidade e mudar de etapa → `registrar_entrada_etapa` e então
  `fluxos_servico.disparar("etapa_entrada", ...)`; criar oportunidade também `disparar("lead_recebido", dados
  {"origem"})`; proposta indo para `em_aprovacao` → `disparar("proposta_aprovacao")`; empresa criada pela oportunidade
  usa o mesmo caminho do Núcleo (o B-Fluxos liga o `cadastro_salvo` no Núcleo).
- **Card "Playbook da etapa" (T05)**: `GET /comercial/oportunidades/{id}/playbook` → identificação (nome, versão,
  funil, etapa), consulta pendente/confirmada (autor, data), critérios X de Y, objetivo, workflow vinculado (nome +
  situação da execução), tarefa vinculada (assunto, responsável, prazo, situação, id), `pode_criar_roteiro`,
  `mantenedores` (quem pode resolver), e "sem roteiro" com funil/etapa. **Abrir não cria nada** (nem execução, nem
  aplicação, nem roteiro). Oportunidade encerrada: prioriza o histórico. `GET …/playbook/historico` (consultas
  anteriores, outras etapas e versões).
- **Aplicação / T06**: obter por id; obter-ou-criar pelo contexto (oportunidade + entrada atual + versão ativa;
  tarefa → a aplicação da tarefa, com a versão ORIGINAL mesmo se o playbook mudou ou pausou — indique "orientação
  original da tarefa"); salvar respostas/critérios/observações com `revisao` (409 se mudou, devolvendo a atual);
  confirmar consulta `{origem}` (salva e registra usuário/horário/versão; NÃO marca critérios); **preparar próxima
  atividade** → rascunho (assunto = próxima ação sugerida, responsável do negócio, empresa, oportunidade, objetivo)
  **sem salvar**; a criação de atividade aceita `playbook_aplicacao_id`/`playbook_versao_id` e, se a atividade é da
  etapa atual, atualiza `proxima_acao`/`proxima_acao_prazo` da oportunidade (concorrência: se a oportunidade mudou
  desde que o rascunho foi preparado, não sobrescreve e avisa).
- **Atividades (T07)**: `AtividadeOut` ganha playbook (nome, versão, situação da consulta, aplicacao_id), workflow
  (execução id, nome, versão), modulo/titulo. Concluir com `exige_consulta` e aplicação não confirmada → 400
  "Confirme a consulta ao playbook indicado antes de concluir esta tarefa." (o front abre o roteiro). Registrar
  `concluida_por_id`. Editar atividade vinculada para outra oportunidade → bloquear se tem playbook/execução (AC18).
  Lista do Comercial exclui `modulo='financeiro'`.
- Seed: playbook "Discovery consultivo" (funil do seed, etapa Discovery) com perguntas, **3 critérios**, objeções,
  próxima ação "Agendar validação do diagnóstico com o decisor" (exemplo da seção 13).

## F-Fluxos (T01–T03)

Tela `Núcleo › Fluxos de trabalho` (`/nucleo/fluxos`) e card em Administração: filtro Comercial/Financeiro/Geral,
4 indicadores, "Meus fluxos" (cards), Pendências, Histórico, Entradas de teste (simulação), comandos conforme
permissão. Assistente T02 em 4 passos (Aplicação, Regra, Responsáveis, Conferir) mantendo dados ao voltar, salvar
rascunho, ativar com conflitos apontados; em Geral, parâmetros comerciais e financeiros separados; "Playbook de apoio
no Comercial" só no ramo comercial. T03 execução: decidir (motivo obrigatório para ajustes/reprovar), tarefas geradas,
histórico, aviso de dados alterados, abrir o roteiro (componente T06 do F-Playbooks). Tela `Financeiro › Tarefas`
(`/financeiro/tarefas`): lista e concluir; abrir o título.

## F-Playbooks (T04–T07)

T04 `Comercial › Playbooks`: cards (nome, funil, etapa, situação, versão, objetivo, vínculos de uso), Ver roteiro,
Configurar (drawer com listas editáveis de perguntas e critérios), Abrir oportunidade compatível, Novo playbook,
conflito de ativo. **T05**: no detalhe da oportunidade, card **"Playbook da etapa" logo depois da identificação do
negócio e antes dos valores** (coluna de dados), com todas as partes da tabela da seção 06, "Roteiro ainda não
definido" + "Criar roteiro desta etapa" (se pode) ou quem pode resolver. **T06** componente reutilizável (cabeçalho,
objetivo, perguntas e respostas, critérios com contador, objeções, próximo passo + Preparar próxima atividade,
observações, situação; botões Salvar respostas, Confirmar consulta, Preparar próxima atividade, Concluir tarefa
vinculada, Voltar). **T07** Atividades: nome do playbook + atalho "Consultar playbook" na lista; na ficha "Roteiro de
apoio à tarefa"; concluir com consulta pendente abre o roteiro com a mensagem. Preparar próxima atividade abre o form
de atividade preenchido (reunião: data, início, fim, fuso, participantes) que só salva ao confirmar.

## Regras gerais
Domínio puro testado; rota só orquestra; `RegraViolada` → 400; auditoria em tudo que muda; validação no servidor
(UI só esconde); `exclude_unset`; datas de negócio com `hoje()`; textos PT-BR no tom do produto; tokens de cor.
Ao terminar: backend `uv run python -m pytest -q` das SUAS pastas + `tests/test_cobertura_rotas.py`; frontend
`npm run lint` e `npx tsc --noEmit`. **Não commite.** Preencha "Entregue" abaixo com rotas e JSON exatos.

## Pedidos entre agentes

- **B-Playbooks → orquestrador (modelo/testes), resolvido provisoriamente:** `playbook.versao_atual_id` (FK
  `use_alter`) cria o ciclo `playbook` ↔ `playbook_versao`; com dados nas duas tabelas (o seed agora cria o
  "Discovery consultivo"), o `Base.metadata.drop_all` do `tests/conftest.py` (SQLite com FK ligada) falhava em
  `DROP TABLE playbook_versao` e derrubava os testes seguintes de qualquer pasta. Contorno no Comercial: listener
  `before_drop` em `servico_playbook.py` zera `playbook.versao_atual_id` antes de derrubar `playbook_versao` (só roda em
  drop de tabela). `versao_atual_id` continua gravado a cada versão publicada. Se preferirem, desliguem
  `PRAGMA foreign_keys` no `drop_all` do conftest e o listener pode sair.

- **B-Fluxos → B-Playbooks (Comercial), pendentes:**
  1. `comercial/servico.py::resolver_empresa` (empresa que nasce na oportunidade) deve chamar
     `nucleo.servico.cadastro_salvo(db, e, origem_modulo="comercial", usuario_id=ctx.usuario.id)` depois do flush —
     hoje a revisão de cadastro só dispara pelo Núcleo (`/nucleo/empresas`, `/nucleo/fornecedores`).
  2. Concluir atividade do Comercial (`POST /comercial/atividades/{id}/concluir`) deve chamar
     `fluxos_servico.tarefa_concluida(db, atividade, usuario_id)` antes do commit (fecha a execução
     `tarefa_criada`/`distribuido` quando todas as tarefas dela terminam; o Financeiro já faz).

## Entregue
### B-Fluxos
Código: `app/domain/fluxos.py` (puro: validação, conflitos, frase, dias úteis, distribuição, máquina de situações),
`app/modules/orquestracao/fluxos_servico.py` (motor + ganchos), `rotas_fluxos.py` (incluído em `orquestracao/routes.py`),
`fluxos_seed.py`, `app/modules/financeiro/rotas_tarefas.py` (+ ganchos em `financeiro/routes.py` e worker em
`financeiro/tarefas.py`), `nucleo/servico.py::cadastro_salvo` (+ ganchos em `nucleo/routes.py`). Testes:
`tests/orquestracao/test_fluxos_dominio.py`, `tests/orquestracao/test_fluxos.py`.

**`config`** (um ramo por módulo; Geral = os dois; ramo fora da aplicação é descartado):
`{"comercial"|"financeiro": {"regra": {...}, "responsavel_id": int|null, "responsavel": "registro"|"pessoa" (tarefa),
"participantes": [ids] (distribuição, ordem = alternância/desempate), "forma": "alternada"|"menor_carteira",
"tarefa": "texto com {{empresa}} {{contato}} {{oportunidade}} {{titulo}} {{etapa}} {{responsavel}}",
"prazo_dias": 0–30, "playbook": {"modo": "nenhum"|"automatico"|"especifico", "playbook_id", "funil_id", "etapa_id"},
"exigir_consulta": bool}}`. `regra` por modelo/ramo: aprovação comercial `{"desconto_pct": "5.00"}` (0–100);
aprovação financeira `{"valor_limite": "3000.00"}` (≥ 0); distribuição comercial `{"origem": "Site|Evento|Indicação|
Todas"}`; distribuição e tarefa financeira `{"atraso_minimo_dias": int > 0}`; tarefa comercial `{"funil_id",
"etapa_id"}` (responsável = **responsável atual da oportunidade**, `responsavel:"registro"` fixo); revisão `{}`.
Playbook só no ramo comercial de aprovação/tarefa (no financeiro é forçado a `{"modo":"nenhum"}`,
`exigir_consulta=false`). Roteiro específico: o servidor preenche `funil_id/etapa_id` do roteiro e exige que seja a
etapa da regra (tarefa) / restringe a aprovação às propostas de oportunidades nessa etapa. Rascunho aceita campos
faltando (valores inválidos → 400); ativar (e editar um ativo) valida tudo, as pessoas (ativas + permissão) e os
conflitos. "Maior que" é estrito. Calendário: `"Calendário: segunda a sexta, sem feriados configurados
(America/Sao_Paulo)"`.

Pessoas elegíveis: área Comercial = `comercial.atividades.ver`, Financeiro = `financeiro.cobrancas.ver`; aprovador
comercial = `comercial.propostas.editar`; aprovador de pagamento = `financeiro.aprovacoes.editar`. Configurar:
`orquestracao.fluxos.editar` + Comercial `comercial.recursos.editar` / Financeiro `financeiro.cadastros.editar`
(Geral = os dois; 403 "Seu perfil não permite configurar fluxos …"). Ver execuções: permissão da área do módulo
(+ escopo "só meus registros" pelo responsável atual).

**Rotas `/api/orquestracao/fluxos`**
- `GET ?aplicacao=todas|comercial|financeiro|geral` → `{itens: FluxoOut[], indicadores: {fluxos_ativos,
  pendencias_humanas, registros_distribuidos, tarefas_geradas}, pode_criar: {comercial, financeiro, geral}}`.
- `FluxoOut {id, nome, modelo, modelo_rotulo, aplicacao, aplicacao_rotulo, situacao, config, versao, autor_id,
  autor_nome, ativado_em, criado_em, atualizado_em, frase, pendencias, execucoes, pode_configurar}`;
  `frase {quando, regra, responsavel, resumo, calendario, ramos: [{modulo, quando, regra, responsavel, tarefa, prazo,
  playbook, resumo}]}`.
- `GET /modelos` → `[{modelo, rotulo, nome_sugerido, descricao, aplicacao_sugerida, areas: {comercial|financeiro:
  {evento, quando, objeto, tarefa_padrao, exemplo (config do ramo), aceita_playbook}}}]`.
- `GET /opcoes` → `{pessoas: {comercial, financeiro, aprovacao_comercial, aprovacao_financeira: [{id,nome}]}, funis:
  [{id,nome,etapas:[{id,nome}]}], playbooks: [{id,nome,funil_id,etapa_id,ativo,versao}], origens, formas:[{id,rotulo}],
  variaveis, prazo_maximo, calendario}`.
- `POST ""` `{nome, modelo, aplicacao, config}` → 201 `FluxoOut` (rascunho, versao 1). `GET /{id}`, `PATCH /{id}`
  `{nome?, modelo? (só rascunho), aplicacao?, config?}` (ativo → valida + conflitos + **nova versão**),
  `POST /{id}/ativar` (400 com "Pause “X” antes de ativar outra regra para a mesma entrada (motivo). Você pode salvar
  um rascunho."), `POST /{id}/pausar` → `FluxoOut`.
- `POST /conferir` `{fluxo_id?, nome, modelo, aplicacao, config}` → `{valido, erro, config (normalizado), frase,
  conflitos: [{fluxo_id, fluxo_nome, modulo, motivo, mensagem}], pode_ativar}` (nada grava; erro de validação vem em
  `erro`, não 400).
- `GET /pendencias?aplicacao=` → `ExecucaoOut[]` (aguardando_revisao | aguardando_aprovacao | em_ajustes | excecao).
- `GET /execucoes?aplicacao=&fluxo_id=&situacao=&objeto_tipo=&objeto_id=&pagina=&por_pagina=` → `Pagina<ExecucaoOut>`.
- `ExecucaoOut {id, fluxo_id, fluxo_nome, fluxo_versao, modelo, modelo_rotulo, modulo, evento, evento_rotulo,
  ocorrencia, objeto_tipo (empresa|proposta|titulo|oportunidade), objeto_id, objeto_rotulo, objeto_revisao,
  revisao_atual, dados_alterados, situacao, situacao_rotulo, assunto, responsavel_atual_id, responsavel_atual_nome,
  prazo, motivo, decidido_por_id, decidido_por_nome, decidido_em, criado_em, concluida_em, acoes: string[],
  pode_decidir}`. Situações: `aguardando_revisao, aguardando_aprovacao, em_ajustes, aprovado, reprovado, revisado,
  distribuido, tarefa_criada, concluido, excecao`.
- `GET /execucoes/{id}` → `ExecucaoDetalhe = ExecucaoOut + {historico: [{quando, usuario_id, usuario_nome, acao,
  texto, de, para, motivo, …}], tarefas: [{id, assunto, modulo, responsavel_id, responsavel_nome, prazo, status,
  oportunidade_id, titulo_id, empresa_id, playbook_versao_id, playbook_aplicacao_id, exige_consulta, concluida_em}],
  objeto: {campos do registro + responsavel_nome}, regra, config_usada (ramo da versão usada)}`.
- `POST /execucoes/{id}/decidir` (`orquestracao.fluxos.ver` + responsável atual ou administrador; exceção:
  `orquestracao.fluxos.editar`) `{acao: concluir|aprovar|ajustes|reprovar|reenviar|reprocessar|atribuir, motivo?,
  revisao? (= objeto_revisao/revisao_atual visto), email_financeiro? (revisão), responsavel_id? (atribuir)}` →
  `ExecucaoDetalhe`. Motivo obrigatório em ajustes/reprovar. **409 `{detail, revisao_atual}`** quando o registro mudou
  (o histórico registra a interrupção e o carimbo é atualizado; decidir de novo com `revisao_atual`). Efeitos: proposta
  aprovar → `aprovada_internamente` + tarefa "Enviar proposta aprovada para {empresa}" ao vendedor (com playbook se
  configurado); ajustes/reprovar → proposta volta a `rascunho` (ajustes = `em_ajustes` com o vendedor; reenviar ou
  novo `proposta_aprovacao` reabre a MESMA solicitação). Pagamento aprovar → `titulo.aprovacao="aprovado"` + tarefa
  financeira "Programar pagamento · {descrição} · {empresa}" ao responsável do título (saldo não muda). Revisão:
  concluir exige e-mail financeiro (pode vir em `email_financeiro`); ajustes → responsável do cadastro; reenviar →
  volta ao revisor.
- `POST /simular` `{fluxo_id, modulo, objeto_id}` → `{simulacao: true, gravado: false, fluxo_id, modulo, evento,
  evento_rotulo, objeto_tipo, objeto_id, objeto_rotulo, regra, atende, motivo, situacao, situacao_rotulo,
  responsavel_id, responsavel_nome, tarefa, prazo, playbook: {playbook_id, versao_id, nome, versao}|null,
  playbook_observacao, exige_consulta, calendario, observacao}` (vale para rascunho; precisa poder configurar).

**`/api/financeiro/tarefas`** (`modulo='financeiro'`; escopo do perfil; a pagar só para quem vê a pagar)
- `GET ?situacao=pendente|concluida|atrasada|todas&responsavel_id=&titulo_id=&pagina=&por_pagina=`
  (`financeiro.titulos.ver`) → `Pagina<TarefaFinanceiraOut>`; `GET /{id}` → `TarefaFinanceiraOut`.
- `POST /{id}/concluir {resultado?}` (`financeiro.titulos.editar`) → `TarefaFinanceiraOut` (400 se já concluída).
- `TarefaFinanceiraOut {id, assunto, tipo, status, prazo, atrasada, responsavel_id, responsavel_nome, empresa_id,
  empresa_nome, titulo_id, titulo_descricao, titulo_direcao, titulo_saldo, objetivo, resultado, concluida_em,
  concluida_por_id, concluida_por_nome, fluxo_execucao_id, fluxo_nome, fluxo_versao}`.

**Ganchos:** título a pagar com aprovação `pendente` (criar aberto, confirmar, editar que reabre a alçada) →
`pagamento_aprovacao` (ocorrência `pagamento:{id}:{carimbo}`); `POST /financeiro/titulos/{id}/aprovar` (e PATCH com
`aprovacao="aprovado"`) fecham a execução pendente ("Aprovado (decidido em Aprovações)") e criam a tarefa de
programação. Worker `fluxos-titulos-vencidos` (1 h): `titulo_vencido` para recebíveis aberto/parcial com saldo
(ocorrência `titulo-vencido:{id}:{vencimento}`; o atraso mínimo é de cada fluxo; distribuição financeira cria
`Cobranca` em acompanhamento + tarefa, e não redistribui título com cobrança aberta). Núcleo: criar/editar empresa
(`?origem=comercial|financeiro` opcional; sem ele, só-fornecedor = financeiro) e fornecedores (financeiro) →
`cadastro_salvo` (ocorrência `cadastro:empresa:{id}:{carimbo nome+e-mail}`; uma revisão aberta por empresa).
Revisão/aprovação: uma solicitação aberta por objeto (reentrega devolve a mesma). Distribuição comercial preenche
o responsável da oportunidade, do contato e da empresa (se vazio), cria a tarefa e guarda `fluxo.estado.comercial
.ultimo_id`. Tarefa comercial atualiza `proxima_acao/proxima_acao_prazo` da oportunidade; sem roteiro com consulta
exigida → `excecao`. Falha inesperada num fluxo vira `excecao` (nunca derruba quem disparou). Auditoria: `fluxo.criar|
editar|ativar|pausar|executar|aprovar|ajustes|reprovar|concluir|reenviar|reprocessar|atribuir|dados_alterados`.
Serviços estáveis extras: `tarefa_concluida(db, atividade, usuario_id)`, `aprovado_em_aprovacoes(db, titulo, usuario)`,
`disparar_pagamento`, `disparar_cadastro`, `execucoes_do_objeto`.

**Seed:** `orquestracao.fluxos_seed.semear_fluxos(db)` (idempotente pelo nome; chamar DEPOIS de
`seed.playbooks_demo`): ativos "Orientar discovery com playbook" (tarefa, Serviços B2B › Discovery, responsável do
registro, 2 dias úteis, playbook automático, consulta exigida — e já dispara para a oportunidade da Horizonte em
Discovery), "Aprovar descontos acima de 5%" (Marina), "Distribuir leads do site" (Marina e Lucas, alternada),
"Aprovar pagamentos acima de R$ 3.000" (Francine), "Próximas ações no Comercial e Financeiro" (Geral: Negociação +
título vencido ≥ 1 dia para Fernanda); rascunho "Revisar cadastros incompletos" (Geral, Francine).
### B-Playbooks
Código: `app/domain/playbook.py` (puro), `app/modules/comercial/servico_playbook.py` (4 funções fixas + helpers),
`app/modules/comercial/rotas_playbooks.py` (T04/T05/T06), ganchos em `rotas_oportunidades.py`/`rotas_gestao.py`,
atividades em `rotas_trabalho.py` + `servico.serializar_atividades`, seed `seed.playbooks_demo`. Testes:
`tests/domain/test_playbook.py`, `tests/comercial/test_playbook.py` (percurso da Horizonte = seção 13).

**Versão atual do playbook** = `playbook.versao_atual_id` = `PlaybookVersao(playbook_id, versao == playbook.versao)`
(gravado a cada versão publicada). Itens `perguntas`/`criterios` = `[{"id":"p1","texto":"…"}]`; id estável entre versões
(item novo ganha o próximo `pN`/`cN` nunca usado em nenhuma versão).

**Serviço (B-Fluxos usa):** `registrar_entrada_etapa(db, op, usuario_id=, ocorrencia=None)` (idempotente pela
ocorrência; sem ela gera `op{id}-etapa{etapa}-{uuid}`), `entrada_atual(db, op)` (última entrada, se for da etapa
atual; senão None), `versao_ativa(db, funil_id, etapa_id)` (None se não há ativo), `obter_ou_criar_aplicacao(db, op,
entrada, versao)` (única por entrada+versão; não faz commit). Extras: `resolver_contexto(db, op)` (não cria),
`obter_ou_criar_do_contexto(db, op, usuario_id)`, `versao_atual(db, playbook)`.

**Eventos disparados** (`fluxos_servico.disparar`, mesma transação, antes do commit):
- criar oportunidade → `lead_recebido` (`ocorrencia="lead-op{id}"`, `dados={"origem"}`) e depois `etapa_entrada`;
- mover de etapa, trocar de funil e **reabrir** → nova entrada + `etapa_entrada` (`ocorrencia = entrada.ocorrencia`,
  `dados={"funil_id","etapa_id","entrada_id"}`, `objeto_tipo="oportunidade"`);
- proposta passa a `em_aprovacao` (criar ou PATCH) → `proposta_aprovacao` (`objeto_tipo="proposta"`,
  `ocorrencia="proposta{id}-v{versao}-aprovacao-{uuid}"`, `dados={"oportunidade_id","desconto_pct","total"}`).

**T04 — `/api/comercial/playbooks`** (`comercial.recursos.ver|editar`)
- `GET /playbooks?q=&funil_id=&etapa_id=&incluir_inativos=false` → `PlaybookOut[]` (por padrão só ativos).
- `GET /playbooks/{id}` → `PlaybookOut`; `GET /playbooks/{id}/versoes` → `PlaybookVersaoOut[]` (mais nova primeiro).
- `POST /playbooks` (201) `{nome, funil_id, etapa_id, objetivo, perguntas?: [{id?,texto}|"texto"], criterios:
  [...≥1], objecoes?, proxima_acao, responsavel_id? (ausente = autor), ativo?: true}`. Aceita também o formato antigo
  `perguntas_discovery`/`criterios_avanco` (uma linha por item) e `proxima_acao_padrao`.
- `PATCH /playbooks/{id}` grava só o enviado. Mudou `nome|funil_id|etapa_id|objetivo|perguntas|criterios|objecoes|
  proxima_acao` → `versao`+1 e nova `PlaybookVersao`. `ativo`/`responsavel_id` não geram versão. Trocar o funil sem
  mandar etapa limpa a etapa (400 "Escolha a etapa…").
- Erros 400: "Escolha o funil do playbook.", "Escolha a etapa do funil em que o roteiro se aplica.", "A etapa não
  pertence ao funil escolhido.", "Informe os critérios para avançar (pelo menos um critério verificável).", "Informe a
  próxima ação sugerida: …", conflito (AC15, ao criar ativo, ativar ou mudar vínculo de um ativo): **"Já existe um
  roteiro ativo nesta etapa: {nome}. Edite esse roteiro, pause-o ou escolha outra etapa."**
- `PlaybookOut`: `{id, nome, funil_id, funil_nome, etapa_id, etapa_nome, objetivo, perguntas:[{id,texto}],
  criterios:[{id,texto}], objecoes, proxima_acao, responsavel_id, responsavel_nome, ativo, situacao:"ativo"|"pausado",
  versao, versao_atual_id, versao_autor_id, versao_autor_nome, versao_criada_em, uso:{oportunidades_na_etapa,
  aplicacoes, tarefas, tarefas_pendentes}, perguntas_discovery, criterios_avanco, proxima_acao_padrao}`.
- `PlaybookVersaoOut`: `{id, playbook_id, versao, nome, funil_id, funil_nome, etapa_id, etapa_nome, objetivo,
  perguntas, criterios, objecoes, proxima_acao, responsavel_id, autor_id, autor_nome, criado_em, atual}`.

**T05 — `GET /api/comercial/oportunidades/{id}/playbook`** (`comercial.oportunidades.ver`; abrir NÃO cria nada)
→ `PlaybookEtapaOut {oportunidade_id, encerrada, funil_id, funil_nome, etapa_id, etapa_nome,
situacao:"com_roteiro"|"sem_roteiro", playbook: RoteiroResumoOut|null, aplicacao_id|null (null = consulta não
iniciada), consulta: ConsultaOut, criterios:{feitos,total}, workflow:{execucao_id, fluxo_id, fluxo_nome, versao,
situacao}|null, tarefa: TarefaVinculoOut|null, pode_criar_roteiro, mantenedores:[{id,nome}] (só quando não pode
criar), historico_qtd}`.
- `RoteiroResumoOut {playbook_id, nome, versao, versao_id, funil_id, funil_nome, etapa_id, etapa_nome, objetivo,
  situacao:"ativo"|"pausado", versao_atual, original}` (`original` = orientação original: catálogo mudou/pausou).
- `ConsultaOut {situacao:"pendente"|"confirmada", confirmada_em, confirmada_por_id, confirmada_por_nome, origem}`.
- `TarefaVinculoOut {id, assunto, tipo, responsavel_id, responsavel_nome, prazo, status, exige_consulta,
  fluxo_execucao_id}`.
- Contexto: aplicação da entrada atual com a versão ativa → outra aplicação da mesma entrada (tarefa com versão
  original) → só a versão ativa → sem roteiro. Tarefa: a da aplicação (pendente primeiro) ou a da execução cuja
  `ocorrencia` = ocorrência da entrada atual. Oportunidade sem entrada registrada (anterior à 0011) funciona.
- `GET /oportunidades/{id}/playbook/historico` → `HistoricoRoteiroOut[] {aplicacao_id, playbook_id, playbook_nome,
  versao, funil_nome, etapa_id, etapa_nome, entrou_em, etapa_atual, consulta, criterios:{feitos,total}, respostas_qtd,
  tarefas: TarefaVinculoOut[], atualizado_em}` (todas as etapas/versões, mais recente primeiro).

**T06 — `/api/comercial/playbook-aplicacoes`** (GET = `comercial.oportunidades.ver`; gravar = `.editar`;
`proxima-atividade` = `.ver` porque não grava). Escopo "só meus registros" → 404.
- `GET /playbook-aplicacoes/{id}` → `AplicacaoOut`.
- `POST /playbook-aplicacoes/contexto {atividade_id?} | {oportunidade_id?}` → `AplicacaoOut` (200). Pela tarefa: a
  aplicação atribuída (versão ORIGINAL). Pela oportunidade: entrada atual + versão ativa (a mesma da tarefa do fluxo).
  400: "Informe a oportunidade ou a tarefa do roteiro.", "Esta tarefa não tem roteiro de apoio indicado.", "Roteiro
  ainda não definido para esta etapa. …", "A oportunidade está encerrada: consulte o histórico de roteiros.".
- `PUT /playbook-aplicacoes/{id} {revisao, respostas?: {pergunta_id: texto|null}, criterios_marcados?: [ids],
  observacoes?}` → `AplicacaoOut`. `respostas` é mesclado (texto vazio/null remove); `criterios_marcados` substitui.
  Não confirma. **409** `{"detail": "O roteiro foi alterado em outra tela ou por outra pessoa. …", "atual":
  AplicacaoOut}` se `revisao` ≠ atual. Ids fora da versão → 400.
- `POST /playbook-aplicacoes/{id}/confirmar {origem:"oportunidade"|"tarefa"|"fluxo", revisao, respostas?,
  criterios_marcados?, observacoes?}` → `AplicacaoOut` (salva o enviado + registra usuário/horário/versão/origem;
  NÃO marca critérios; pode reconfirmar = "Atualizar consulta"). 409 igual ao PUT. Registra evento `playbook` na
  oportunidade e `{"acao":"consulta_confirmada","aplicacao_id"}` no `historico` das execuções das tarefas vinculadas.
- `POST /playbook-aplicacoes/{id}/proxima-atividade` → `ProximaAtividadeOut` (NADA é gravado) `{assunto (= próxima
  ação sugerida), tipo:"reuniao", responsavel_id, responsavel_nome, empresa_id, empresa_nome, oportunidade_id,
  oportunidade_titulo, objetivo, prazo (próximo dia útil), hora_inicio "10:00", hora_fim "10:30",
  fuso "America/Sao_Paulo", participantes_ids ([contato principal]), playbook_aplicacao_id, playbook_versao_id,
  oportunidade_carimbo, etapa_atual, aviso}`. 400 se a oportunidade estiver encerrada.
- `AplicacaoOut {id, revisao, oportunidade_id, oportunidade_titulo, oportunidade_aberta, empresa_id, empresa_nome,
  funil_id, funil_nome, etapa_id, etapa_nome (da aplicação), etapa_atual_nome (da oportunidade agora), etapa_atual,
  aviso_etapa ("Este roteiro pertence à etapa da tarefa original. A oportunidade agora está em X."), entrada_id,
  entrou_em, responsavel_id, responsavel_nome (da tarefa pendente ou do negócio), playbook: RoteiroCompletoOut
  (= RoteiroResumoOut + perguntas, criterios, objecoes, proxima_acao), aviso_original ("Orientação original da tarefa
  (versão N). …" | null), respostas:{p1:"…"}, criterios_marcados:["c1"], observacoes, criterios_contagem:{feitos,total},
  consulta: ConsultaOut, tarefas: TarefaVinculoOut[], atualizado_em}`.

**T07 — atividades (`/api/comercial/atividades`)**
- Lista, Hoje e `GET/PATCH/concluir` ignoram `modulo="financeiro"` (404 no detalhe).
- `POST /atividades` aceita `playbook_aplicacao_id`, `playbook_versao_id`, `oportunidade_carimbo` (do rascunho).
  Sem `oportunidade_id`, usa a da aplicação; aplicação de outra oportunidade → 400 "Preserve a oportunidade vinculada
  ao roteiro desta tarefa. …". Resposta traz `proxima_acao_atualizada` (true/false; null fora do fluxo do playbook) e
  `aviso`: a próxima ação/prazo da oportunidade só são atualizados se a aplicação é da **entrada atual**, a
  oportunidade está aberta e o carimbo bate; senão `aviso` = "Atividade salva. Ela pertence a uma etapa anterior: …" ou
  "Atividade salva. A próxima ação da oportunidade mudou depois que o rascunho foi preparado: …".
- `PATCH /atividades/{id}` com `oportunidade_id` diferente numa tarefa com roteiro ou execução → 400 (AC18).
- `POST /atividades/{id}/concluir`: `exige_consulta` + aplicação não confirmada → **400 "Confirme a consulta ao
  playbook indicado antes de concluir esta tarefa."** (o front abre `playbook_aplicacao_id`). Grava `concluida_por_id`.
- `AtividadeOut` ganhou: `modulo, titulo_id, fluxo_execucao_id, fluxo_id, fluxo_nome, fluxo_versao, fluxo_situacao,
  playbook_versao_id, playbook_aplicacao_id, playbook_id, playbook_nome, playbook_versao, playbook_etapa_nome,
  playbook_original, exige_consulta, consulta_situacao ("pendente"|"confirmada"|null), consulta_confirmada_em,
  consulta_confirmada_por_nome, concluida_por_id, concluida_por_nome, proxima_acao_atualizada, aviso`.

**Seed:** `seed.playbooks_demo(db)` (chamado em `semear`, idempotente, também em bancos já semeados): "Discovery
consultivo" no funil "Serviços B2B", etapa Discovery, v1, 4 perguntas (p1–p4), 3 critérios (c1–c3), objeções, próxima
ação "Agendar validação do diagnóstico com o decisor", responsável Francine. Proposta/Negociação do mockup **não**
foram semeados (escopo pedido) — no passo 10 o card mostra "Roteiro ainda não definido".
### F-Fluxos
Tipos em `frontend/lib/tipos-fluxos.ts` alinhados ao código entregue em `rotas_fluxos.py`, `app/domain/fluxos.py` e
`financeiro/rotas_tarefas.py` (o `config` segue o formato do domínio: `desconto_pct`, `valor_limite`,
`atraso_minimo_dias`, `origem`, `funil_id/etapa_id`, `responsavel: "registro"|"pessoa"`, `playbook {modo, playbook_id,
funil_id, etapa_id}` só no ramo comercial de aprovação/tarefa).
- **`/nucleo/fluxos`** (`components/fluxos/tela-fluxos.tsx`, T01): chips Todas/Comercial/Financeiro/Geral (vão como
  `aplicacao` em lista, pendências e histórico), 4 indicadores de `indicadores`, abas **Meus fluxos** (cards com
  modelo, aplicação, QUANDO/REGRA/RESPONSÁVEL de `frase`, resumo, pendências, versão; Testar entrada · Configurar ·
  Ativar/Pausar só com `orquestracao.fluxos.editar` + `pode_configurar`), **Pendências** (`GET …/pendencias`),
  **Entradas de teste** (`POST …/simular`; escolhe fluxo, módulo em Geral e o registro pela lista do tipo — empresa,
  proposta, oportunidade, título a pagar/receber; mostra quem receberia, tarefa, prazo, playbook; só fluxos com
  `pode_configurar`), **Histórico** (`GET …/execucoes` paginado + Exportar CSV). "Novo fluxo" usa `pode_criar`;
  catálogo de `GET …/modelos` (exemplo da área sobre o ramo padrão). `?execucao=<id>` abre a solicitação. Alt+N = novo.
- **T02** (`assistente-fluxo.tsx`): drawer em 4 passos com estado preservado ao voltar; Geral mostra os ramos
  Comercial e Financeiro separados; listas de `GET …/opcoes` (pessoas por área/alçada, funis, playbooks, origens,
  variáveis, calendário); "Playbook de apoio no Comercial" + "Exigir confirmação de consulta" só no ramo comercial de
  aprovação/tarefa (roteiro específico manda `funil_id/etapa_id` do roteiro e trava funil/etapa da regra). Conferir =
  `POST …/conferir {…FluxoIn, fluxo_id}` (frase, `erro`, conflitos com `mensagem`); "Ativar fluxo" fica desabilitado se
  `pode_ativar=false`. Salvar = `POST /orquestracao/fluxos` ou `PATCH /{id}`; ativar = depois `POST /{id}/ativar`.
- **T03** (`execucao-fluxo.tsx`): campos do `objeto` por tipo (proposta: preço sem desconto, desconto, total, condição;
  título: saldo/aprovação + "o saldo só muda com baixa"; empresa: e-mail financeiro), `dados_alterados` em âmbar,
  decisão com as `acoes` do servidor (motivo obrigatório para ajustes/reprovar; revisão de cadastro manda
  `email_financeiro`), bloco "Reenviar para revisão", exceção com Tentar novamente / Atribuir responsável
  (`responsavel_id`), tarefas geradas (Abrir tarefa; **Consultar playbook** abre `ConsultaPlaybook` com
  `atividadeId` e `origem="fluxo"`), histórico (`texto` + `usuario_nome`). Decisão manda `revisao = objeto_revisao`;
  409 recarrega a execução.
- **`/financeiro/tarefas`** (`tela-tarefas-financeiro.tsx`): `GET /financeiro/tarefas?situacao=&responsavel_id=&por_pagina=200`
  (chips Pendentes/Atrasadas/Concluídas/Todas, filtro de responsável, busca local, CSV), ficha no drawer com Concluir
  (`POST …/{id}/concluir {resultado}`, só com `financeiro.titulos.editar`), Abrir título (`/financeiro/{receber|pagar}?titulo=`)
  e Acompanhar fluxo (`/nucleo/fluxos?execucao=`). `?id=<tarefa>` abre a ficha.
- Nav: Núcleo › Plataforma "Fluxos de trabalho" (depois de Automações, `orquestracao.fluxos`); Financeiro › Operação
  "Tarefas" (depois de Hoje, `financeiro.titulos`). Card "Fluxos de trabalho" em Núcleo › Administração.
- Pedido (não bloqueia): `GET /financeiro/tarefas/{id}` ajudaria o link direto; hoje a tela procura em `situacao=todas`.
### F-Playbooks
Tipos em `frontend/lib/tipos-comercial.ts` alinhados ao "Entregue › B-Playbooks" (`Playbook`, `PlaybookEntrada`,
`ItemRoteiro[Entrada]`, `PlaybookEtapa`, `ConsultaPlaybookHistorico`, `AplicacaoPlaybook`, `RoteiroResumo/Completo`,
`ConsultaRoteiro`, `TarefaVinculo`, `WorkflowVinculo`, `RascunhoAtividade`, `ConflitoAplicacao`; `Atividade` ganhou
os campos planos do `AtividadeOut`; `AtividadeEntrada` aceita `playbook_aplicacao_id/playbook_versao_id/
oportunidade_carimbo`). Rotas num só lugar: `components/playbooks/rotas.ts` (`ROTAS_PLAYBOOK`).
- **T06 reutilizável** `components/playbooks/consulta-playbook.tsx` → `<ConsultaPlaybook aberto onFechar
  aplicacaoId? atividadeId? oportunidadeId? mensagem? origem? onVoltar? />`. Carrega por `GET /playbook-aplicacoes/{id}`
  (se `aplicacaoId`) ou `POST /playbook-aplicacoes/contexto {atividade_id}|{oportunidade_id}`. Origem padrão: `tarefa`
  se há `atividadeId`, `oportunidade` pelo contexto da oportunidade, senão `fluxo`. Cabeçalho (playbook, versão,
  empresa, oportunidade, funil/etapa, "execução de" responsável), `aviso_etapa`/`aviso_original`, situação da consulta
  + X de Y, objetivo, perguntas com respostas, critérios com contador, objeções, próximo passo + Preparar próxima
  atividade, observações; botões Salvar respostas (PUT) · Confirmar consulta / Atualizar consulta (POST confirmar) ·
  Concluir tarefa vinculada (tarefa do contexto ou a pendente da aplicação; erro do servidor aparece no topo) · Voltar
  à oportunidade (fecha, ou abre `/comercial/oportunidades?id=`). 409 mantém o que foi digitado, carrega a `revisao`
  atual e mostra o `detail`. Chave de cache `["comercial","playbook","aplicacao",tipo,id]`.
- Peças auxiliares: `usePrepararProximaAtividade()` (POST proxima-atividade → `AtividadeForm` preenchido com nota
  "Atividade preparada a partir do playbook X · vN…" + `aviso` do rascunho; só grava ao "Salvar atividade", mandando
  `playbook_aplicacao_id`, `playbook_versao_id`, `oportunidade_carimbo`; o `aviso` da resposta vira toast),
  `useConcluirAtividade()` (400 de consulta exigida → abre o T06 da tarefa com a mensagem), `RoteiroDaTarefa`
  ("Roteiro de apoio à tarefa" na ficha) e `PlaybookForm` (Novo/Configurar playbook, reaproveitado por "Criar roteiro
  desta etapa").
- **T04** `/comercial/playbooks`: cards (eyebrow Roteiro comercial, Ativo/Pausado, funil/etapa · versão, objetivo,
  uso: oportunidades na etapa · consultas · tarefas (pendentes), responsável e autor/data da versão), Ver roteiro
  (drawer), Configurar playbook, Abrir oportunidade compatível (busca `GET /comercial/oportunidades?funil_id=` e abre a
  primeira aberta na etapa), "+ Novo playbook" (Alt+N). Form na ordem da seção 05 com listas editáveis (item novo vai
  sem `id`), etapa dependente do funil, Situação Ativo/Pausado; conflito de ativo apontado antes de salvar (catálogo
  com `incluir_inativos=true`) e o 400 do servidor como toast. Filtros Todos/Ativos/Pausados, busca, CSV.
- **T05** card "Playbook da etapa" (`components/playbooks/playbook-etapa.tsx`) dentro de "Dados da oportunidade",
  logo após Empresa/Contato/Responsável/Funil/Etapa e antes de Previsão/valores. Só lê `GET …/playbook`; consulta
  pendente/confirmada (autor e data), X de Y, objetivo, workflow (nome + situação), tarefa (assunto, responsável, prazo,
  situação) com "Ver tarefa do workflow"/"Ver atividade vinculada" (abre a ficha), Consultar playbook, Preparar próxima
  atividade (se já há aplicação e não há tarefa), Ver consultas anteriores (tabela do histórico; linha abre o T06).
  Sem roteiro: "Roteiro ainda não definido" + funil/etapa + "Criar roteiro desta etapa" ou quem pode configurar.
  Encerrada: "Histórico de orientação" / só o histórico.
- **T07** `/comercial/atividades`: nome do playbook + versão, etiqueta de consulta e atalho "Consultar playbook" na
  linha; "Workflow: nome"; CSV com Playbook/Consulta. Ficha (`AtividadeForm` com `cabecalho`) mostra "Roteiro de apoio à
  tarefa"; tarefa com roteiro/fluxo trava a troca de oportunidade. Concluir (lista e aba Atividades da oportunidade) com
  consulta pendente abre o roteiro com a mensagem do servidor.
