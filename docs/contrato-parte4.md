# Contrato — Parte 4 (documento "Módulos, Núcleo, Comercial_29.11.2026_parte 4.docx")

Texto extraído: `C:\Users\JEFFER~1\AppData\Local\Temp\claude\d050e94a79ce0ad5\12310e52-2b83-48fe-8e69-46bf197b84a0\scratchpad\parte4\texto.txt`
Imagens citadas (`[IMG media/imageN.png]`): mesma pasta, em `docx\word\media\imageN.png` — **abra as da sua parte**.

## Já feito pelo orquestrador (não refaça)

- **Migração `0010_parte4`** e modelos (não mude modelo sem avisar; precisar de coluna nova → escreva em "Pedidos"):
  - `empresa.tamanho` (texto ≤60), `empresa.unida_em_id`, `pessoa.whatsapp_nome` (≤120), `pessoa.unida_em_id`.
  - `opcao_lista.tipo` aceita `'origem'`.
  - `perfil_acesso.ver_atividades_outros` e `perfil_acesso.ver_todas_equipes` (bool, padrão `True`).
  - `oportunidade`: `valor_recorrente` (por período da frequência), `frequencia` (diaria|semanal|mensal|semestral|anual,
    o vocabulário do produto), `vigencia_meses` (int, padrão 12), `valor_contrato`, `interesse` (baixo|medio|alto),
    `perda_observacao`. As antigas com recorrência foram migradas para `valor_recorrente = valor_recorrente_mensal`,
    `frequencia='mensal'`.
  - Tabela `oportunidade_item` (`OportunidadeItem` em `comercial/models.py`): produto_id?, descricao, quantidade>0,
    preco_unitario, desconto_pct 0–100, justificativa_desconto, recorrente, frequencia, total, ordem.
  - `proposta.itens` (JSON, cópia dos itens). `meta.unidade` (moeda|numero|percentual) e indicador `taxa_conversao`.
  - `modelo_comunicacao.status` agora padrão `'revisado'` e todos os existentes viraram `'revisado'`.
  - Tabelas `uniao_cadastro` e `duplicidade_ignorada` (`nucleo/models.py`) para Qualidade de dados.
- **Escopo de visão** (`app/core/escopo.py`, já testado em `tests/core/test_escopo_equipe.py`):
  `ctx.usuarios_visiveis(visao)` → `None` (vê todos) ou `set[int]` (ele + membros das equipes ATIVAS que ele gere,
  `equipe.lider_id`). Visões: `"registros"` (somente_meus_registros), `"atividades"` (somente_meus OU
  `not ver_atividades_outros`), `"equipes"` (`not ver_todas_equipes` — metas, forecast, desempenho).
  `ctx.filtrar_meus(select, coluna, visao="registros")` e `ctx.pode_acessar(resp_id, visao="registros")` usam isso
  (o gestor de equipe com "só meus registros" agora vê também os da equipe).

## Divisão (cada agente só mexe no que é seu; precisa de algo do outro → "Pedidos" no fim deste arquivo)

| Agente | Escopo |
|---|---|
| **B-Núcleo** | backend `app/modules/nucleo/`, `app/modules/orquestracao/` (automação), rotas de config/perfis/usuários do core (`app/core/rotas_*` ou onde estiverem), chat (`comercial/rotas_chat.py` só a permissão) |
| **B-Comercial** | backend `app/modules/comercial/` (exceto chat), `app/domain/` novos do comercial |
| **F-Núcleo** | frontend `app/(app)/nucleo/**`, `app/(app)/configuracoes/**`, `components/nucleo/**`, `components/flic/**` (shell, drawer, nav), `components/chat/**`, `lib/tipos-nucleo.ts`, `lib/tipos-chat.ts` |
| **F-Comercial** | frontend `app/(app)/comercial/**`, `components/comercial/**`, `lib/tipos-comercial.ts` |

---

## 0. Todas as telas: drawer na metade da tela (F-Núcleo faz o padrão; todos aplicam)
"Em todas as telas e cadastro ao abrir o card aumentar o tamanho da tela… metade da tela… mesmo padrão."
- F-Núcleo: tornar `largura="metade"` o **padrão** do `Drawer` (`components/flic/drawer.tsx`), mantendo uma opção
  explícita estreita só onde for um painel pequeno (ex.: agenda). Conferir Núcleo, Configurações e Financeiro (ninguém
  mais está mexendo no Financeiro: F-Núcleo pode ajustar `largura` lá se alguma tela forçar estreito).
- F-Comercial: conferir que nenhum drawer do Comercial força largura estreita.

## 1. NÚCLEO

### 1.1 Empresas (B-Núcleo + F-Núcleo) — img 1, 2, 3
- **Origem** vira lista configurável: `opcao_lista` tipo `origem`. Governança de ajustes (Administração) ganha a seção
  **Origem** entre **Portes** e **Motivos de perda**, subtítulo "Opções de origem no cadastro de empresas". Semear as
  origens que já existem nas empresas (valores distintos de `empresa.origem`) + algumas padrão (Indicação, Site,
  Evento, Prospecção ativa, Parceiro) — sem duplicar; idempotente. O formulário de empresa mostra select (valor antigo
  fora da lista continua aparecendo).
- **Tamanho** (texto livre) ao lado de **Porte** no formulário; entra em EmpresaIn/Out, CSV/planilha se houver.
- Empresas absorvidas (`unida_em_id` não nulo) **saem das listas e buscas**; abrir por id mostra aviso "unida em X".

### 1.2 Pessoas (B-Núcleo + F-Núcleo) — img 4, 5
- Campo **Nome do usuário no WhatsApp** (`whatsapp_nome`) entre Telefone e E-mail.
- **Tirar Responsável** do formulário (coluna fica; API aceita mas a tela não manda).
- Em Origem/Permissão de comunicação: **tirar a observação "Opt-out não combina com os demais"** (a regra continua,
  só some o texto fixo; o erro aparece se a pessoa tentar combinar).
- Pessoas absorvidas saem das listas.

### 1.3 Equipe (B-Núcleo + F-Núcleo)
- Na tela de Equipes, o campo líder passa a se chamar **Gestor da equipe** (`lider_id`). Explicar abaixo: "O gestor vê
  atividades, oportunidades, metas e desempenho dos membros, mesmo com perfil restrito."
- A visão total do gestor sobre a equipe já está no core (`ctx.usuarios_visiveis`).

### 1.4 Campos de dados (F-Núcleo; B-Núcleo se precisar) — img 6, 7
- No cadastro de novo campo deixar **uma só opção "Exigir no funil"** (ver img 6: hoje há duas formas confusas —
  unifique em um seletor funil → etapa; o back já tem `exigido_na_etapa_id`/`exibir_*`).
- Na tela central, trocar o rótulo **Contatos → Pessoas**.

### 1.5 Usuários e perfis (B-Núcleo + F-Núcleo) — img 8, 9
- Tabela de usuários: colunas **Nome – Login – E-mail – Equipe – Perfil – Último acesso – Status** (Equipe = nomes das
  equipes; UsuarioOut já tem `equipes`).
- Perfis de acesso: rótulo **"Campos personalizados" → "Campos de dados"**.
- Perfil ganha duas opções (checkbox) ao lado de "Só meus registros":
  **"Ver atividades de outros responsáveis"** (`ver_atividades_outros`) e
  **"Ver metas, forecast e desempenho de todas as pessoas e equipes"** (`ver_todas_equipes`).
  PerfilIn/Out + auditoria. Administrador ignora as duas.

### 1.6 Qualidade de dados (B-Núcleo + F-Núcleo) — img 10, 11, 12, 13
Tela `Núcleo › Administração › Qualidade de dados` ("Encontre duplicidades, complete informações e mantenha os vínculos
corretos."), 3 KPIs (Duplicidades `N grupos` "Revisão antes de unir"; Dados incompletos `N cadastros` "Complemento
conforme a ação"; Vínculos a revisar `N registros` "Contexto correto entre as áreas") e 4 abas:
- **Duplicidades**: grupos de empresas (mesmo CNPJ só dígitos, ou nome muito parecido — normalize: sem acento, sem
  Ltda/ME/S.A./EIRELI, sem pontuação) e pessoas (mesmo e-mail ou mesmo telefone só dígitos). Card "Possível
  duplicidade encontrada" com etiqueta do motivo ("Mesmo CNPJ"), cada lado com nome, documento e contagem de vínculos
  (oportunidades · contatos · recebíveis). Botões **Revisar união** (abre comparação: escolher o principal; campos vazios
  do principal podem ser completados pelo outro) e **Manter separados** (`duplicidade_ignorada`, a_id<b_id).
- **União** (domínio puro testado + rota): move TODOS os vínculos do absorvido para o principal — descubra as FKs
  pelo `Base.metadata` (toda coluna com FK para `empresa.id`/`pessoa.id`, exceto `unida_em_id`), trate unicidades
  (ex.: `oportunidade_contato` PK composta, `equipe`… — se colidir, mantém a do principal), marque o absorvido
  `ativo=False`, `unida_em_id=principal`. Grava `uniao_cadastro` com `resumo` (vínculos movidos por tabela) e audita
  (`cadastro.unir`). Valores financeiros e histórico são preservados (só muda a FK). Unir não pode ser desfeito
  pela tela (diga isso na confirmação).
- **Dados incompletos**: tabela Registro – O que falta – Impacto – Ação ("Completar cadastro" abre o cadastro).
  Regras determinísticas, ex.: empresa cliente com recebível aberto sem e-mail financeiro ("Preencher antes de preparar
  uma cobrança por e-mail."); pessoa com canal preferido e-mail sem e-mail; canal WhatsApp sem telefone; empresa sem
  CNPJ com papel cliente. Mostrar campos obrigatórios configurados que estão vazios.
- **Vínculos a revisar**: comunicação/atividade cuja empresa difere da empresa da oportunidade vinculada; pessoa de
  oportunidade cuja empresa é outra. Texto como img 12 + botão "Revisar vínculo" (abre o registro).
- **Uniões revisadas**: histórico (`uniao_cadastro`): quando, quem, principal, absorvido, vínculos movidos. Vazio:
  "As uniões confirmadas aparecerão aqui com os vínculos preservados."
- Permissão: ver = `nucleo.administracao.ver`; unir/manter separados = `nucleo.cadastros.editar`.

### 1.7 Chat interno vira módulo próprio (B-Núcleo permissão; F-Núcleo tela) — img (texto)
- "Deve ser um módulo separado, depois de Assistente… tipo chatbot na lateral… como um Messenger para seguir com a
  conversa sem prejudicar o manuseio na ferramenta. Deixar Comunicações como está."
- B-Núcleo: rotas `/comercial/chat/*` passam a ser **livres para qualquer usuário logado** (não exigem mais
  `comercial.comunicacoes.ver`); só vê conversas de que participa. Assim o Financeiro também conversa.
- F-Núcleo:
  - **Comunicações volta a ser a tela de comunicações com clientes** (sem abas; o conteúdo de
    `components/comercial/comunicacoes-clientes.tsx` volta a ser a página `/comercial/comunicacoes` com o nome
    "Comunicações" no menu). Combine com F-Comercial: **F-Núcleo** troca a página `comercial/comunicacoes/page.tsx` e o
    item do nav (é shell).
  - Novo item **Chat interno** em todos os módulos, logo **depois de Assistente** (último item), com badge de não
    lidas, rota própria `/chat` (tela cheia com a lista e a conversa, a que já existe em `components/chat`).
  - **Messenger flutuante** no shell: abrir uma conversa cria uma janelinha encaixada no rodapé (no lado ESQUERDO da
    área de conteúdo, logo à direita da lateral escura), minimizável, várias lado a lado (máx. 3), que acompanha a
    navegação sem atrapalhar. Botão flutuante com o contador de não lidas abre a lista de conversas. Polling 5 s só com
    janela aberta; 30 s para o contador.

### 1.8 Modelos de e-mail (B-Comercial back; F-Comercial tela) — img 14, 15
Ver 2.9.

---

## 2. COMERCIAL

### 2.1 Hoje (B-Comercial + F-Comercial) — img 16
Como na img 16: Leitura do momento; 4 KPIs **Pipeline aberto** (Σ valor, "N oportunidades ativas"), **Em negociação**
(Σ das que estão na etapa de maior probabilidade abaixo de 100 / ou a etapa chamada Negociação — use a última etapa
do funil; "N oportunidade · Valores únicos", link "Abrir oportunidades"), **Atividades pendentes** ("N para hoje ou em
atraso"), **Próximas vendas** (Σ das com previsão de fechamento no mês corrente; "Fechamento previsto para <mês>");
painéis "O que exige atenção hoje" e "Próximos compromissos"; abaixo uma tabela **Forecast**: Mês – Ano – Realizado (R$)
– Previsão (R$) – Oportunidade (ganhas no mês = realizado; abertas com previsão no mês = previsão ponderada? NÃO:
previsão = Σ valor do contrato das abertas com previsão de fechamento no mês; a coluna Oportunidade lista os nomes,
truncados com "+N"). Próximos 3 meses + mês atual. Respeita `usuarios_visiveis("equipes")`.

### 2.2 Oportunidades — formulário "+ Oportunidade" (F-Comercial; B-Comercial) — img 17, 18, 19, 20
- **Empresa**: tirar o "ou criar". Select pesquisável de seleção única (como Responsável) + abaixo botão **+ Empresa**
  que abre o **cadastro completo de Empresa** (o mesmo formulário do Núcleo — peça a F-Núcleo um componente
  exportável `FormEmpresa`/`NovaEmpresaDrawer` em `components/nucleo/`; se não existir, importe o que já existe) e,
  ao salvar, seleciona a empresa criada (aparece em Cadastros mestres).
- **Contato**: tirar "principal"; select + **+ Contato** abre o cadastro completo de Pessoa (idem), já com a empresa
  escolhida, e associa à oportunidade (`oportunidade_contato`).
- **Tirar Próxima ação e Prazo da próxima ação** do formulário (colunas ficam). A "Leitura do momento" e o Hoje que
  usavam `proxima_acao`: considerar "sem próxima ação" = **sem atividade pendente vinculada**. (B-Comercial ajusta
  `app/domain/leitura.py` e quem montar os resumos; mantenha os testes coerentes.)
- Depois de Contato, nesta ordem: **Previsão de fechamento · Interesse (Baixo/Médio/Alto) · Valor recorrente (R$) ·
  Frequência · Valor do contrato (R$)**. Quando houver condições comerciais, os 3 valores + frequência ficam somente
  leitura com "calculado das condições comerciais". O antigo "valor único" continua existindo (é usado no fechamento):
  mostre-o como "Valor único (R$)" ao lado, também calculado quando houver itens.

### 2.3 Condições comerciais (B-Comercial domínio + rotas; F-Comercial tela)
- `GET/POST /comercial/oportunidades/{id}/itens`, `PATCH/DELETE /comercial/oportunidades/{id}/itens/{item_id}`
  (DELETE pode apagar item: é rascunho comercial, não financeiro; audite). Produto do catálogo preenche descrição,
  preço de referência, recorrente e frequência (editáveis). Desconto > 0 exige justificativa. total = qtd × unit ×
  (1 − desc), arredondamento bancário 2 casas (use `app.domain.dinheiro`/`proposta`).
- **Domínio puro** `app/domain/condicoes.py` (testado): dado itens + vigencia_meses →
  `valor_unico` = Σ total dos não recorrentes; `valor_recorrente` = Σ total dos recorrentes (por período);
  `frequencia` = a dos recorrentes (todas iguais; se misturar frequências, converter para mensal e frequência
  "mensal"); `valor_recorrente_mensal` = equivalente mensal (diária ×30, semanal ×52/12, mensal ×1, semestral ÷6,
  anual ÷12); `valor_contrato` = valor_unico + valor_recorrente_mensal × vigencia_meses. Fórmula visível na tela.
- Cada mudança de item recalcula e grava esses campos na oportunidade (+ evento no histórico).
- **Oportunidade ganha**: itens e valores **não mudam** (regra 7: "Ganha não muda valor sem revisão financeira") →
  RegraViolada.
- `vigencia_meses` editável (1–120) no bloco de condições.

### 2.4 Detalhe da oportunidade (F-Comercial; B-Comercial) — img 21, 22, 23
Drawer na metade da tela (ou maior), em duas colunas:
- **Direita** (≈ 1/3): dados cadastrados (empresa, contato(s), responsável, funil/etapa, previsão, interesse, valores,
  frequência, valor do contrato, origem…) **e os campos personalizados**, com objetivo/descrição da etapa.
- **Esquerda** (≈ 2/3): barra de ações **Nova anotação · Nova atividade · Condições comerciais · E-mail · Gerar
  proposta**, e abaixo abas **Histórico** (tudo: mudança de etapa, de responsável, atividades criadas/concluídas,
  anotações, itens, propostas, e-mails) · **Atividades** · **Anotações** · **Produtos e serviços** · **E-mails** ·
  **Propostas**. Topo com etapas clicáveis (como hoje) e botões **Ganho** / **Marcar como perdido**.
- **Anotações**: `POST /comercial/oportunidades/{id}/anotacoes` {texto ≤ 5000} → `oportunidade_evento` tipo
  `anotacao`; `GET …/historico?tipo=` lista eventos (paginado). Texto é dado (não instrução).
- B-Comercial: garantir que mudança de etapa, de responsável, criação/conclusão de atividade vinculada, item, proposta e
  e-mail gerem eventos.
- **Marcar como perdido** (img 23): modal "Motivo de perda" com select dos **motivos de perda** (`opcao_lista` tipo
  `motivo_perda`, ativos) obrigatório + **Anotação** livre (`perda_observacao`, opcional) → botão "Marcar perda".
  Ajustar a rota de perder para aceitar `{motivo, observacao}`.

### 2.5 Atividades (B-Comercial + F-Comercial) — img 24, 25
- Filtro por **Responsável** (select; "Todos" só se `usuarios_visiveis("atividades")` for None; senão lista só os
  visíveis). Lista e detalhe usam `ctx.filtrar_meus(..., visao="atividades")` / `pode_acessar(..., "atividades")`.
- Botão **Agenda e sincronização** que abre um painel lateral pequeno (img 25: à direita, estreito) listando as agendas
  (Google Calendar, Outlook, Calendly) com o estado de cada integração (conectada/não) vindo de
  `GET /orquestracao/integracoes` (se o Comercial não tiver permissão de ver integrações, mostre só os nomes e "Ver
  integrações" leva à tela), o aviso "Criar atividade não envia mensagens nem convites: o envio depende de um canal
  conectado." e botão **Ver integrações**.

### 2.6 Propostas (F-Comercial; nav é de F-Núcleo — combine)
- **Tirar o item Propostas** do menu. **Modelos de proposta** vira item em CADASTROS E RECURSOS, logo **abaixo de
  Produtos e serviços** (rota `/comercial/modelos-proposta`, permissão `comercial.propostas`). `/comercial/propostas`
  redireciona para `/comercial/oportunidades`. (F-Comercial edita as linhas do Comercial no `nav.ts`: Propostas,
  Modelos de proposta; F-Núcleo edita Comunicações/Chat. Mexam só nas suas linhas.)
- **Gerar proposta** nas condições comerciais: botão abre a lista de modelos; escolhe → cria proposta com os itens.
  B-Comercial: `POST /comercial/oportunidades/{id}/proposta-automatica` aceita `{modelo_proposta_id, usar_ia?}` e, se a
  oportunidade tem itens, copia para `proposta.itens` (quantidade=1, preco_unitario=Σ, desconto 0, total=Σ itens;
  mensalidade_adicional=valor recorrente mensal). Sem itens, comportamento atual. PDF lista os itens (tabela).
  Aba **Propostas** no detalhe lista as propostas da oportunidade com PDF / enviar.

### 2.7 Metas e forecast (B-Comercial + F-Comercial) — img 26
- Meta em **percentual ou número/valor**: `meta.unidade` (moeda|numero|percentual). Indicador novo **taxa_conversao**
  (= ganhas ÷ (ganhas+perdidas) no período, %), só com unidade percentual; os outros: receita/MRR = moeda,
  vendas/atividades = numero. Validar no domínio.
- Tabela de metas: **Nome da meta – Pessoa/Equipe – Período – Meta – Oportunidade – Empresa – Realizado**
  (Oportunidade/Empresa = quantas oportunidades e empresas compuseram o realizado, com lista ao abrir).
- **Forecast comercial**: tirar o "configurado" e o texto da img 26. Abaixo dos cards, tabela **Oportunidade –
  Empresa – Previsão de fechamento – Valor recorrente – Valor do contrato – Responsável** (abertas, ordenadas por
  previsão). Tudo respeita `usuarios_visiveis("equipes")`.

### 2.8 Desempenho (B-Comercial + F-Comercial) — img 27
- Filtros **Equipe** e **Responsável**. Gestor de uma única equipe: Equipe já vem nela. Com `ver_todas_equipes`
  (ou admin): todas as equipes, mostrando gestor e membros. Sem: só ele e as equipes que gere.
- **Tirar o card "Critérios transparentes"** (img 27) da tela (as fórmulas continuam no `formula` de cada KPI).

### 2.9 Modelos de e-mail (B-Comercial + F-Comercial) — img 14, 15, 28, 29
- Tirar **Status** do cadastro e da lista (o back aceita e ignora; todos `revisado`).
- Botão **Variáveis** abre painel com a lista organizada e copiar ao clicar:
  **Geral**: `{{usuario.nome}}`, `{{responsavel.nome}}` (responsável da oportunidade), `{{usuario.assinatura}}`,
  `{{responsavel.assinatura}}`, `{{assinatura.padrao}}` (assinatura padrão da organização — se não existir, a do
  usuário; diga no texto). **Oportunidade / Empresa / Pessoas (Contatos) / Produtos e serviços**: cada um com
  "Campos padrões" (o catálogo de `app.domain.campos_padrao`, que aparece em Campos de dados) e "Campos
  personalizados" (os `campo_custom` não arquivados do objeto). B-Comercial: `GET /comercial/modelos/variaveis`
  devolve `{grupos: [{nome, secoes: [{nome, variaveis: [{chave, rotulo}]}]}]}` e o **renderizador** de modelo passa a
  resolver todas essas chaves (mantendo as antigas `{{empresa.nome}}` etc.). Chave de custom: `{{empresa.custom.<slug>}}`.
  Produto: primeiro item das condições comerciais (`{{produto.nome}}` …) — documente.
- **Integração com Automação** (Núcleo): a ação "enviar e-mail" da automação escolhe um modelo de e-mail (lista dos
  modelos canal e-mail) — B-Núcleo confere/ajusta `orquestracao` + F-Núcleo a tela de automações.
- **E-mail avulso no card da oportunidade** (img 28, 29): aba E-mails → **Criar e-mail**: De (usuário, somente
  leitura), **Para** (só contatos associados à oportunidade, multi), **CC**, **BCC** (livres), Assunto, **Selecionar
  modelo de e-mail** (modal com a lista + "Configurar modelos" leva à tela de modelos) que preenche assunto e corpo já
  renderizados. B-Comercial: `POST /comercial/oportunidades/{id}/enviar-email` {para_pessoa_ids[], cc[], bcc[],
  assunto, corpo, modelo_id?} via `app.core.envio.enviar_por_usuario` (CC/BCC: se a função não suportar, peça ao
  orquestrador em "Pedidos" ou estenda com parâmetro opcional retrocompatível e testes); registra `comunicacao` +
  evento no histórico; opt-out bloqueia. Lista de e-mails da oportunidade na aba.

---

## Regras gerais
- Domínio puro em `app/domain/` com testes; rota só orquestra; auditoria em tudo que muda; `exclude_unset`.
- Permissões: `adicionar_regras` para rota nova; `tests/test_cobertura_rotas.py` verde.
- Front: tokens de cor, PT-BR curto, `data()`/`moeda()`, TanStack Query, tipos em `lib/tipos-<area>.ts`.
- Ao terminar: backend `uv run python -m pytest -q` da SUA pasta de testes + `tests/test_cobertura_rotas.py`;
  frontend `npm run lint` e `npx tsc --noEmit` (o build completo eu rodo no fim). **Não commite.**
- Escreva no fim deste arquivo, na seção do seu agente, **"Entregue"**: rotas/contratos novos, decisões e o que ficou
  de fora.

## Pedidos entre agentes

### F-Comercial → B-Comercial (formatos que a tela espera; se mudar algo, escreva em "Entregue › B-Comercial")
- `OportunidadeOut` + `valor_recorrente`, `frequencia`, `vigencia_meses`, `valor_contrato`, `interesse`
  ("baixo"|"medio"|"alto"|null), `perda_observacao`, `itens_qtd` (int: >0 = valores vêm das condições).
  `OportunidadeCriar/Atualizar` aceitam `valor_recorrente`, `frequencia`, `valor_contrato`, `vigencia_meses`, `interesse`.
- Itens: `OportunidadeItemOut` = {id, oportunidade_id, produto_id, produto_nome, descricao, quantidade, preco_unitario,
  desconto_pct, justificativa_desconto, recorrente, frequencia, total, ordem}. `GET …/itens` → lista;
  POST/PATCH → o item; DELETE → 204 ou a lista (a tela só invalida).
- `GET …/historico?tipo=` → lista **ou** `Pagina<EventoOut>` (a tela aceita os dois). Tipos novos de evento que a tela
  rotula: `anotacao`, `responsavel`, `atividade`, `atividade_concluida`, `item`, `email`.
- Perder: `{motivo, observacao}`.
- `HojeOut` + `atividades_pendentes` (int, hoje ou em atraso), `proximas_vendas` (Decimal), `proximas_vendas_qtd`,
  `forecast: [{ano, mes (1-12), realizado, previsao, oportunidades: [{id, titulo}]}]` (mês atual + 3).
- Atividades: `GET /comercial/atividades/responsaveis` → `{todos: bool, usuarios: [{id, nome, login}]}`
  (todos=true quando `usuarios_visiveis("atividades")` é None). Filtro na lista já existe (`responsavel_id`).
- Metas: `MetaOut` + `unidade`, `oportunidades_qtd`, `empresas_qtd`; `GET /comercial/metas/{id}/composicao` →
  `{oportunidades: [{id, titulo, empresa_nome, valor}], empresas: [{id, nome}]}`.
- Forecast: `ForecastOut` + `oportunidades: [{id, titulo, empresa_nome, previsao_fechamento, valor_recorrente,
  frequencia, valor_contrato, responsavel_nome}]` (abertas, por previsão).
- Desempenho: `GET /comercial/desempenho?equipe_id=&responsavel_id=` e `GET /comercial/desempenho/filtros` →
  `{equipes: [{id, nome, gestor_id, gestor_nome, membros: [{id, nome}]}], equipe_padrao_id: int|null, todas: bool}`.
- E-mail avulso: `POST …/enviar-email` responde `EnvioEmailOut` (como o de proposta). A lista da aba usa
  `GET /comercial/comunicacoes?oportunidade_id=&canal=email`. Modelo renderizado: `POST /comercial/modelos/{id}/previa`
  `{oportunidade_id}` (já existe).

**F-Núcleo → F-Comercial (já existe, pode importar):**
- `import { NovaEmpresaDrawer } from "@/components/nucleo/nova-empresa-drawer"` — props
  `{ aberto: boolean; onFechar: () => void; onCriada?: (empresa: EmpresaDetalhe) => void; nomeInicial?: string; empresaId?: number | null }`.
  Cadastro completo (o mesmo de Cadastros mestres); `onCriada(empresa)` → selecione `empresa.id`.
- `import { NovaPessoaDrawer } from "@/components/nucleo/nova-pessoa-drawer"` — props
  `{ aberto: boolean; onFechar: () => void; onCriada?: (pessoa: Pessoa) => void; empresaId?: number | null }`.
  `empresaId` já vincula a pessoa à empresa da oportunidade; a associação a `oportunidade_contato` é sua (F-Comercial).
- Tipos `EmpresaDetalhe` e `Pessoa` em `@/lib/tipos-nucleo`.

**F-Núcleo → B-Núcleo (contrato que a tela de Qualidade de dados usa — se mudar algo, escreva em "Entregue"):**
- `GET /nucleo/qualidade/resumo` → `{duplicidades: int, incompletos: int, vinculos: int}` (grupos / cadastros / registros).
- `GET /nucleo/qualidade/duplicidades` → `[{tipo: "empresa"|"pessoa", motivo: str ("Mesmo CNPJ", "Nome parecido",
  "Mesmo e-mail", "Mesmo telefone"), registros: [{id, nome, documento: str|null, email: str|null, telefone: str|null,
  oportunidades: int, contatos: int, recebiveis: int, campos: {rotulo: valor|null}}]}]` (`registros` ≥ 2;
  `campos` = os campos comparáveis para a tela de "Revisar união": nome, documento, e-mail, telefone, segmento, porte…).
- `POST /nucleo/qualidade/unir` `{tipo, principal_id, absorvido_id, completar_vazios: bool}` → `{uniao_id, resumo:
  {tabela: n}, mensagem: str}`.
- `POST /nucleo/qualidade/manter-separados` `{tipo, a_id, b_id}` → 204/200.
- `GET /nucleo/qualidade/incompletos` → `[{tipo: "empresa"|"pessoa", id, nome, falta: str, impacto: str}]`.
- `GET /nucleo/qualidade/vinculos` → `[{tipo: "comunicacao"|"atividade"|"contato_oportunidade", id, titulo: str,
  texto: str (pode ter **negrito** com `**`), abrir_href: str}]` (`abrir_href` = rota do front que abre o registro,
  ex.: `/comercial/oportunidades?id=12`).
- `GET /nucleo/qualidade/unioes` → `[{id, tipo, criado_em, usuario_nome, principal_id, principal_nome, absorvido_id,
  absorvido_nome, resumo: {tabela: n}}]`.
- Automação "enviar e-mail": a tela manda `acao.modelo_id` (id de `modelo_comunicacao` canal e-mail) dentro da config
  da ação; lista vinda de `GET /comercial/modelos?canal=email` (ou diga outra rota em "Entregue").

### B-Comercial → B-Núcleo (orquestração)
- IA (`app/modules/orquestracao/ia/ferramentas.py`): ao montar `leitura.OportunidadeResumo`, passe
  `atividade_pendente=<há atividade pendente vinculada>` (ex.: `comercial.servico.atividades_pendentes_por_oportunidade(db,
  ids)`); sem isso a IA segue a regra antiga (texto `proxima_acao`, que saiu da tela).
- Automação "enviar e-mail" com modelo: para resolver as variáveis novas use
  `comercial.servico.variaveis_modelo(db, usuario=None, op=oportunidade)` + `comercial.regras.renderizar_modelo`.
- Eventos novos em `oportunidade_evento.tipo`: `anotacao`, `responsavel`, `atividade`, `atividade_concluida`, `item`,
  `email` (a conclusão de atividade não-reunião deixou de ser `nota`).

## Entregue
### B-Núcleo
- **1.1 Empresa**: `EmpresaCriar/Atualizar/Saida` + `tamanho` (≤60). Lista `opcao_lista` tipo **`origem`**:
  `GET /nucleo/listas/origem` (livre para logados) semeia na 1ª leitura (Indicação, Site, Evento, Prospecção ativa,
  Parceiro + origens já usadas nas empresas, sem duplicar; idempotente; também em `garantir_listas_padrao`/seed). CRUD
  igual às outras listas (`nucleo.administracao.editar`). `empresa.origem` continua texto (valor fora da lista é
  aceito). Planilha de empresas ganhou a coluna "Tamanho"; catálogo de campos padrão tem `tamanho` (e `origem` = Lista).
- **Absorvidos** (`unida_em_id`): fora de `GET /nucleo/empresas`, `/pessoas`, `/fornecedores` (qualquer `situacao`) e
  da busca global. `EmpresaSaida`/`EmpresaDetalhe`/`PessoaSaida` trazem **`unida_em_id` e `unida_em_nome`**.
- **1.2 Pessoa**: `whatsapp_nome` (≤120) em PessoaCriar/Atualizar/Saida, planilha ("Nome no WhatsApp") e campos padrão.
  `responsavel_id` continua aceito (a tela não manda).
- **1.3 Equipe**: mensagem do domínio virou "O gestor da equipe precisa ser um usuário ativo. Escolha outro gestor."
  (campo continua `lider_id`).
- **1.5 Perfis**: `PerfilAcessoIn/Out` + `ver_atividades_outros`, `ver_todas_equipes` (bool, padrão `true`; com
  `administrador=true` gravam `true`). Criar/alterar auditam antes→depois com as duas (e nome, descrição, cor,
  administrador, somente_meus, permissões); duplicar copia. `GET /auth/me` também traz as duas (admin = true).
  `UsuarioOut.equipes` já existia (`[{id, nome}]`).
- **1.6 Qualidade de dados** (domínio puro `app/domain/qualidade.py`, união em `servico.unir_cadastros`). GET =
  `nucleo.administracao.ver`; POST unir/manter-separados = `nucleo.cadastros.editar`.
  - `GET /nucleo/qualidade/resumo` → `{duplicidades, incompletos, vinculos}`.
  - `GET /nucleo/qualidade/duplicidades[?tipo=empresa|pessoa]` → `[{tipo, motivo ("Mesmo CNPJ"|"Mesmo CPF"|"Mesmo
    nome"|"Nome parecido"|"Mesmo e-mail"|"Mesmo telefone"), forca, ids, registros: [{id, nome, documento, email,
    telefone, detalhe, oportunidades, contatos, recebiveis, contagens_texto ("2 oportunidades · 1 contato · 0
    recebíveis"), campos: {rótulo: valor|null}, href}]}]`. Pares "Manter separados" não ligam o grupo.
  - `GET /nucleo/qualidade/comparar?tipo=&principal_id=&absorvido_id=` (extra) → `{tipo, principal, absorvido (mesmo
    formato de registro), campos: [{campo, rotulo, principal, absorvido, completavel}], aviso}`.
  - `POST /nucleo/qualidade/unir` `{tipo, principal_id, absorvido_id, completar_vazios?: bool = true, completar?:
    [campos]}` → `{uniao_id, resumo: {"tabela.coluna": n}, mensagem, uniao: UniaoSaida}`. Move toda FK para
    `empresa.id`/`pessoa.id` (metadata, exceto `unida_em_id`) + `atividade.participantes_ids` (JSON); linha que
    colidiria em chave única (ex.: `oportunidade_contato` com o principal já na mesma oportunidade) é descartada
    (contada em `uniao.detalhes.descartados`). Junta papéis, campos personalizados (principal prevalece), e-mails/
    telefones da pessoa. Absorvido: `ativo=false`, `unida_em_id`. Audita `cadastro.unir` + `cadastro.unido`. 400:
    mesmo cadastro, já unido, principal inativo, campo não completável.
  - `POST /nucleo/qualidade/manter-separados` `{tipo, a_id, b_id}` (ou `ids: [...]`) → `{ok, detail}` (idempotente,
    auditado `cadastro.manter_separados`).
  - `GET /nucleo/qualidade/incompletos` → `[{tipo, id, nome, registro (=nome), falta, impacto, campo|null, href}]`.
    Regras: cliente com recebível aberto sem e-mail financeiro (nem contato com e-mail tipo financeiro); cliente sem
    CNPJ/CPF; canal e-mail sem e-mail; canal WhatsApp/ligação sem telefone; campos obrigatórios (padrão e
    personalizados) vazios. KPI conta cadastros distintos.
  - `GET /nucleo/qualidade/vinculos` → `[{tipo: "comunicacao"|"atividade"|"contato_oportunidade", id, titulo, texto
    (com **negrito**), dica, empresa_nome, oportunidade_id, oportunidade_titulo, oportunidade_empresa_nome,
    abrir_href, oportunidade_href}]` (contato → `abrir_href` = a oportunidade).
  - `GET /nucleo/qualidade/unioes[?tipo=]` → `[{id, tipo, criado_em, usuario_nome, principal_id, principal_nome,
    absorvido_id, absorvido_nome, resumo: {"tabela.coluna": n}, detalhes, total_movidos}]`.
  - O antigo `POST /nucleo/empresas/{id}/mesclar` continua e agora também marca `unida_em_id`.
- **1.7 Chat**: `/comercial/chat/*` livre para qualquer logado (`adicionar_regras` com `None`); só vê conversas de que
  participa (404); vincular registro continua exigindo ver o registro. Teste de 403 trocado por "Financeiro conversa".
- **2.9 Automação**: `AutomacaoIn/Patch/Out` + `modelo_id` (Out também `modelo_nome`). Com modelo, `conteudo` pode ir
  vazio. Valida modelo do canal e-mail e ativo (400 "Escolha um modelo do canal e-mail." / "…inativo…" / "…não
  encontrado…"); trocar a ação para outra que não seja e-mail limpa o `modelo_id`. O motor carrega o modelo na hora e
  renderiza assunto + corpo com as variáveis do registro (envio segue "pendente_conector" como antes). Lista de
  modelos: **`GET /orquestracao/automacoes/catalogo` → `modelos_email: [{id, nome, assunto, conteudo,
  classificacao, finalidade}]`** e `GET /orquestracao/automacoes/modelos-email?area=` (só `orquestracao.automacoes.ver`).
- Testes novos: `tests/nucleo/test_qualidade_dominio.py`, `test_qualidade_dados.py`, `test_nucleo_parte4.py`,
  `tests/core/test_perfis_parte4.py`, `tests/orquestracao/test_automacao_modelo_email.py`.
- Fora: catálogo de permissões continua "Campos personalizados" (é `core/permissoes.py`); nenhuma migração/modelo
  alterado por mim.
### B-Comercial
Tudo sob `/api/comercial` (prefixo omitido abaixo). Dinheiro sai como string decimal ("1000.00"); datas "AAAA-MM-DD".
Formatos pedidos pelo F-Comercial foram seguidos; diferenças/extras marcados com **(≠)**.

- **2.2 Oportunidade** — `OportunidadeCriar/Atualizar` aceitam também `valor_recorrente` (por período), `frequencia`
  (`diaria|semanal|mensal|semestral|anual`), `valor_contrato`, `vigencia_meses` (1–120, padrão 12) e `interesse`
  (`baixo|medio|alto`; aceita "Alto"/"Médio"; outro texto → 400 "Interesse inválido. Escolha Baixo, Médio ou Alto.").
  Sem itens: `valor_recorrente` > 0 exige `frequencia`; `valor_recorrente_mensal` é calculado (diária ×30, semanal
  ×52÷12, mensal ×1, semestral ÷6, anual ÷12); o legado `valor_recorrente_mensal` sozinho vira frequência mensal;
  `valor_contrato` digitado prevalece, ausente = `valor_unico + mensal × vigência` (recalculado quando algo muda).
  **Com itens** os valores são somente leitura: mudar → 400 "Os valores desta oportunidade vêm das condições
  comerciais…" (mandar o mesmo valor passa); `vigencia_meses` continua editável e recalcula o contrato.
  Ganha: qualquer mudança de valor/vigência → 400 (regra 7). `OportunidadeOut` ganhou: `valor_recorrente`,
  `frequencia`, `vigencia_meses`, `valor_contrato` (antigas zeradas saem calculadas), `perda_observacao`,
  `itens_qtd` (int), `tem_itens` (bool) **(≠ extra)**, `interesse` = código `baixo|medio|alto|null` (antigas:
  normalizado do campo personalizado) e `interesse_rotulo` ("Alto"…) **(≠ extra)**. O interesse também continua
  espelhado em `campos_custom.interesse` (rótulo) para dashboards/automações. `GET /oportunidades/opcoes`: `interesse`
  = ["Baixo","Médio","Alto"], `motivos_perda: [str]` (ativos, na ordem) e `frequencias: [{valor, rotulo}]`;
  `produtos[]` ganhou `frequencia`. `proxima_acao`/`proxima_acao_prazo` seguem aceitos (colunas ficam).
- **"Sem próxima ação" = sem atividade PENDENTE vinculada**: `app.domain.leitura.OportunidadeResumo` ganhou
  `atividade_pendente: bool | None = None` (None = regra antiga pelo texto, compatível). Hoje, Desempenho
  (`sem_proxima_acao` dos vendedores e das evidências) e o contexto da negociação usam a nova regra; evidência
  "… sem atividade pendente vinculada".
- **2.3 Condições comerciais** (domínio `app/domain/condicoes.py`, testes em `tests/domain/test_parte4_comercial.py`):
  - `GET /oportunidades/{id}/itens` → `[ItemOut]`; `POST …/itens` (201) → `ItemOut`; `PATCH …/itens/{item_id}` →
    `ItemOut`; `DELETE …/itens/{item_id}` → `[ItemOut]` (a lista restante). 404 item de outra oportunidade.
  - `ItemOut` = `{id, oportunidade_id, produto_id, produto_nome, descricao, quantidade, preco_unitario, desconto_pct,
    justificativa_desconto, recorrente, frequencia, total, ordem}`.
  - Entrada `{produto_id?, descricao?, quantidade (padrão 1), preco_unitario?, desconto_pct?, justificativa_desconto?,
    recorrente?, frequencia?, ordem?}`: o produto preenche o que não veio (descrição = nome, preço de referência,
    recorrente, frequência; recorrente sem frequência = mensal). Erros 400: "Registre a justificativa do desconto",
    "Quantidade deve ser positiva e desconto entre 0 e 100%", "Escolha a frequência do valor recorrente…",
    "Informe o preço unitário do item…", produto inexistente/inativo.
  - **(≠ extra)** `GET /oportunidades/{id}/condicoes` → `{oportunidade_id, itens: [ItemOut], valor_unico,
    valor_recorrente, frequencia, valor_recorrente_mensal, valor_contrato, vigencia_meses, formula, bloqueado,
    aviso}` (fórmula para mostrar na tela; `bloqueado` = ganha).
  - Cada mudança recalcula e grava `valor_unico`, `valor_recorrente`, `frequencia`, `valor_recorrente_mensal`,
    `valor_contrato` (frequências misturadas → tudo em mensal) + evento `item` + auditoria
    (`oportunidade.item_criar|item_atualizar|item_remover`). Ganha → 400 "Venda ganha: condições comerciais e
    valores não mudam por aqui…". Total do item = qtd × unitário × (1 − desc) com o MESMO arredondamento da proposta
    (`proposta.calcular_total`, ROUND_HALF_UP) para a proposta gerada bater centavo a centavo.
- **2.4 Detalhe** — `POST /oportunidades/{id}/anotacoes` `{texto}` (≤ 5000; vazio → 400 "Escreva a anotação.") → 201
  `EventoOut` tipo `anotacao`. `GET /oportunidades/{id}/historico?tipo=a,b&limite=200&offset=0` → **lista**
  `[EventoOut]` (`tipo` repetido ou por vírgula; `limite` 1–500). Eventos novos: `responsavel` ("Responsável: A →
  B"), `atividade` (criada, não reunião), `atividade_concluida`, `item`, `email`, `anotacao` (+ os antigos `etapa`,
  `reuniao`, `proposta`, `ganha`, `perdida`…). `POST …/perder` aceita `{motivo, observacao}` (+ os antigos
  `concorrente`, `data_retomada`): com motivos de perda ATIVOS cadastrados, `motivo` precisa ser um deles (sem
  diferenciar maiúsculas/acentos; grava o nome da lista; outro → 400 "Escolha um motivo de perda da lista…"); sem
  lista, texto livre (compatível). `observacao` → `perda_observacao` e entra no texto do evento.
- **2.5 Atividades** — lista, detalhe, editar e concluir usam a visão `"atividades"` (fora do alcance = 404).
  `GET /atividades/responsaveis` → `{todos: bool, usuarios: [{id, nome, login}]}` (ativos; `todos=false` = só ele e
  os membros das equipes que gere). Filtro na lista: `responsavel_id` (já existia). Hoje também usa essa visão.
- **2.6 Proposta** — `POST /oportunidades/{id}/proposta-automatica` `{modelo_proposta_id?, usar_ia?, produto_id?}`:
  com itens, `proposta.itens` = cópia `[{descricao, quantidade, preco_unitario, desconto_pct, justificativa_desconto,
  recorrente, frequencia, total}]` (valores em texto decimal), `quantidade=1`, `preco_unitario=total=Σ itens`,
  desconto 0, `mensalidade_adicional = valor_recorrente_mensal`. `PropostaOut.itens` (lista, vazia nas demais). O PDF
  lista os itens (uma linha por item, recorrentes com a frequência). Lista da aba: `GET /propostas?oportunidade_id=`.
- **2.1 Hoje** — `HojeOut` + `atividades_pendentes` (= `tarefas_do_dia`), `proximas_vendas` (= previsão do mês
  atual), `proximas_vendas_qtd`, `proximas_vendas_mes` ("Dezembro") **(≠ extra)**, `formulas: {pipeline_aberto,
  em_negociacao, atividades_pendentes, proximas_vendas, forecast_realizado, forecast_previsao}` **(≠ extra)** e
  `forecast: [{mes (1-12), mes_nome, ano, realizado, previsao, oportunidades: [{id, titulo, empresa, situacao:
  "ganha"|"prevista"}], oportunidades_resumo: "A, B, C +2"}]` (mês atual + 3). Realizado = Σ valor do contrato das
  ganhas no mês; Previsão = Σ valor do contrato das abertas com previsão no mês (sem ponderar). Escopo: registros E
  `usuarios_visiveis("equipes")`. Em negociação continua = abertas na última etapa do funil (valores únicos).
- **2.7 Metas e forecast** — `MetaCriar/Atualizar` + `unidade` (`moeda|numero|percentual`, opcional = a do
  indicador); indicador novo `taxa_conversao` (ganhas ÷ (ganhas + perdidas) no período, %; só percentual, alvo 0–100).
  Unidade errada → 400 "Este indicador é medido em …". `MetaOut` + `unidade` (sempre a do indicador; metas antigas
  ficaram com "moeda" na migração e saem corrigidas), `oportunidades_qtd`, `empresas_qtd`. `GET /metas/{id}` traz
  também `oportunidades` e `empresas` **(≠ extra)**; `GET /metas/{id}/composicao` → `{oportunidades: [{id, titulo,
  empresa_id, empresa_nome, responsavel_nome, resultado, valor_unico, valor_recorrente_mensal, valor (receita →
  único, MRR → mensal, demais null), data}], empresas: [{id, nome}]}`. `ForecastOut.oportunidades` = `[{id, titulo,
  empresa_id, empresa_nome, previsao_fechamento, valor_recorrente, frequencia, valor_recorrente_mensal,
  valor_contrato, responsavel_id, responsavel_nome, etapa_nome}]` (abertas, por previsão; sem data no fim) e
  `formulas.valor_contrato`. Metas/forecast/desempenho: escopo "equipes" ∩ "registros". Sem `ver_todas_equipes`:
  metas pessoais dele e dos membros que gere + metas das equipes que gere ou integra.
- **2.8 Desempenho** — `GET /desempenho?inicio=&fim=&funil_id=&equipe_id=&responsavel_id=` (equipe = gestor +
  membros; equipe fora do alcance → 404); `DesempenhoOut` ecoa `equipe_id`/`responsavel_id`.
  `GET /desempenho/filtros` → `{todas, equipes: [{id, nome, gestor_id, gestor_nome, membros: [{id, nome}]}],
  responsaveis: [{id, nome}] (≠ extra), equipe_padrao_id}` (padrão = a única equipe que ele gere, se não vê todas).
  `GET /desempenho/evidencias` → 404 para pessoa fora do alcance. Sem ranking (ordem alfabética).
- **2.9 Modelos de e-mail** — `status` aceito e ignorado (sempre "revisado"; ModeloOut ainda traz o campo).
  `GET /modelos/variaveis` (`comercial.recursos.ver`) → `{grupos: [{nome, secoes: [{nome, variaveis: [{chave,
  rotulo}]}]}], observacoes: [str]}`; grupos Geral · Oportunidade · Empresa · Pessoas (contatos) · Produtos e
  serviços, cada um com "Campos padrões" (catálogo de Campos de dados; vínculo `empresa_id` vira `empresa`) e "Campos
  personalizados" (`{{<objeto>.custom.<slug>}}`). Chaves: `usuario.nome`, `responsavel.nome`, `usuario.assinatura`,
  `responsavel.assinatura`, `assinatura.padrao` (Identidade; sem ela a do usuário), `oportunidade.*` (+ `etapa`,
  `responsavel`, `interesse`, `valor_unico`, `valor_recorrente`, `frequencia`, `valor_contrato`, `vigencia_meses`),
  `empresa.*`, `contato.*` (contato principal), `produto.*` = PRIMEIRO item das condições (+ `quantidade`,
  `preco_unitario`, `desconto`, `total`). Antigas continuam: `empresa.nome`, `contato.nome`, `oportunidade.titulo`,
  `titulo.valor`, `titulo.vencimento`, `oportunidade.<slug>`. Renderização: `POST /modelos/{id}/previa
  {oportunidade_id?}` → `{assunto, conteudo, faltando, aviso}` (já existia; agora resolve tudo isso).
  Serviço estável para automação: `servico.variaveis_modelo(db, usuario=None|Usuario, op=Oportunidade,
  incluir_titulos=False) -> dict[str, str|None]`.
- **E-mail pelo card** — `POST /oportunidades/{id}/enviar-email` `{para_pessoa_ids: [int], cc: [str], bcc: [str],
  assunto, corpo, modelo_id?}` → `EnvioEmailOut {ok, enviado_para (para+cc+bcc), registro}`. Para = só contatos da
  oportunidade (principal + associados) com e-mail (400 dizendo quem completar); opt-out em para/cc/bcc bloqueia
  (400). Registra `Comunicacao` canal e-mail (conteúdo com "Cco:") + evento `email` + auditoria
  `oportunidade.enviar_email`. Lista da aba: `GET /comunicacoes?oportunidade_id=&canal=email` ou **(≠ extra)**
  `GET /oportunidades/{id}/emails` → `[ComunicacaoOut]`. `app.core.envio.enviar_por_usuario(..., bcc=None)` e
  `app.domain.envio.validar_mensagem(..., bcc=None)` ganharam Cco opcional retrocompatível (`Mensagem.bcc`, padrão []).
- Permissões: tudo cai nos prefixos padrão (`/comercial/oportunidades*` → oportunidades; `/atividades*`; `/metas*`;
  `/desempenho*`; `/modelos*` → recursos); `tests/test_cobertura_rotas.py` verde. Nenhum modelo/migração alterado.
- Testes: `tests/comercial/test_parte4.py` (14), `tests/domain/test_parte4_comercial.py` (19). Ajustados:
  `test_gestao` (status do modelo agora "revisado"), `test_oportunidades` (`interesse` = código).
- Fora: "Gerar proposta" com `usar_ia` continua igual (escopo da IA não cita os itens); itens não têm reordenação em
  lote (só `ordem` no PATCH); o "sem próxima ação" das ferramentas da IA (orquestração) segue a regra antiga até o
  B-Núcleo passar `atividade_pendente` (ver Pedidos).
### F-Núcleo
- **Componentes para o Comercial**: `components/nucleo/nova-empresa-drawer.tsx` (`NovaEmpresaDrawer`) e
  `nova-pessoa-drawer.tsx` (`NovaPessoaDrawer`) — props em "Pedidos". São o cadastro completo de Cadastros mestres.
- **0. Drawer**: `largura` agora tem padrão `"metade"` (`components/flic/drawer.tsx`); `"estreito"` (470px) ou um
  número só para painel pequeno. Tirei os `largura={560}` de enviar e-mail, enviar WhatsApp, importar planilha e
  Evolution. Financeiro não força largura em nenhum drawer.
- **1.1 Empresa**: Origem = `SelectLista tipo="origem"` (valor antigo fora da lista continua aparecendo, com
  "Adicionar à lista"); Governança ganhou a aba **Origem** entre Portes e Motivos de perda ("Opções de origem no
  cadastro de empresas."); campo **Tamanho** (texto ≤60) ao lado de Porte (`tamanho` em `EmpresaEntrada`). Aviso
  "Cadastro unido em X" quando `unida_em_id` vem preenchido — **B-Núcleo: mande também `unida_em_nome`** em
  EmpresaOut/PessoaOut (sem ele a tela mostra `#id`).
- **1.2 Pessoa**: "Nome do usuário no WhatsApp" (`whatsapp_nome`) entre Telefones e E-mails; sem Responsável no
  formulário e na lista/CSV de pessoas; sem a observação do opt-out.
- **1.3 Equipes**: "Gestor da equipe" (lista, CSV, drawer) com a explicação pedida.
- **1.4 Campos de dados**: um só funil — "Exibir no funil" → "Exibir a partir da etapa" e **"Exigir no funil"** escolhe a
  etapa desse funil (a partir da etapa em que aparece; sem funil, etapas agrupadas por funil). Aba "Contatos" → "Pessoas".
- **1.5**: Usuários com colunas Nome · Login · E-mail · Equipe · Perfil · Último acesso · Status. Perfis: "Campos
  de dados" (rótulo trocado no front sobre `nucleo.campos`; o catálogo do core continua "Campos personalizados" —
  orquestrador pode trocar em `app/core/permissoes.py`), e as opções `ver_atividades_outros` / `ver_todas_equipes`
  (PerfilIn/Out em `lib/types.ts`, administrador manda `true` nas duas).
- **1.6 Qualidade de dados**: tela `/nucleo/qualidade` (`components/nucleo/qualidade-dados.tsx`; item extra no nav
  em Administração; card da Administração aponta para ela; Cadastros mestres perdeu o painel antigo e ganhou um link).
  Usa exatamente as rotas de "Pedidos F-Núcleo → B-Núcleo" (`/nucleo/qualidade/resumo|duplicidades|unir|
  manter-separados|incompletos|vinculos|unioes`). Grupo com 3+ registros: a tela chama `unir` uma vez por absorvido.
  "Completar cadastro" abre o drawer de empresa/pessoa; "Revisar vínculo" navega para `abrir_href`.
- **1.7 Chat**: `/comercial/comunicacoes` voltou a ser só `ComunicacoesClientes` (item "Comunicações" no menu);
  rota nova `/chat` (`ChatInterno`); item **Chat interno** (sem recurso, selo de não lidas) como último item de todos
  os módulos; `/chat` mantém a lateral do módulo em que o usuário estava (`ROTAS_SEM_MODULO` no nav + sessionStorage
  no shell). **Messenger flutuante** (`components/chat/messenger.tsx`, montado no shell, some em `/chat`): botão
  com contador (30 s), lista de conversas (5 s só aberta), até 3 janelas minimizáveis no rodapé à esquerda;
  `abrirNoMessenger(conversa)` abre de qualquer tela. O selo não depende mais de `comercial.comunicacoes`.
- **2.9 Automações**: ação "Enviar e-mail" exige escolher **Modelo de e-mail** (preenche o texto com assunto +
  conteúdo; link "Configurar modelos"); manda `modelo_id` no corpo (ignorado se o back não tiver o campo).
  Lista: `catalogo.modelos_email` se o catálogo trouxer `[{id, nome, assunto, conteudo}]`, senão
  `GET /comercial/modelos?canal=email&contexto=automacoes` (perfil sem `comercial.recursos` não vê a lista — por isso
  o ideal é o catálogo trazer). **B-Núcleo**: guardar `modelo_id` exige coluna nova em `automacao` (pedir ao orquestrador).
- Fora: build completo (só lint + tsc, como o contrato pede); nenhum teste visual em navegador.
### F-Comercial
- **Alinhado ao que o B-Comercial entregou** (os "Pedidos F-Comercial → B-Comercial" acima ficam só como histórico):
  condições por `GET /oportunidades/{id}/condicoes` (itens + totais + `formula` + `bloqueado` + `aviso`), itens por
  `POST/PATCH/DELETE …/itens`; `tem_itens` trava os valores no formulário; `interesse` = código e `interesse_rotulo`;
  e-mails da aba por `GET /oportunidades/{id}/emails`; composição da meta por `GET /metas/{id}`; Hoje usa
  `proximas_vendas_mes`, `formulas` e `forecast[].mes_nome`. Tipos em `lib/tipos-comercial.ts`.
- **2.1 Hoje** (`app/(app)/comercial/page.tsx`): Leitura do momento; KPIs Pipeline aberto · Em negociação ("N oportunidade
  · Valores únicos" + link "Abrir oportunidades") · Atividades pendentes ("N para hoje ou em atraso") · Próximas vendas
  ("Fechamento previsto para <mês>"), fórmulas do servidor; painéis "O que exige atenção hoje" (Revisar/Concluir) e
  "Próximos compromissos" (Abrir); tabela **Forecast** Mês · Ano · Realizado (R$) · Previsão (R$) · Oportunidade (2
  nomes clicáveis + "+N"). Saíram "Do negócio ao recebimento", "Saúde da operação" e o atalho "+ Proposta".
- **2.2 Formulário** (`components/comercial/oportunidade-form.tsx`): Empresa = `SeletorEmpresa` sem criar + botão
  "+ Empresa" (`NovaEmpresaDrawer`, seleciona a criada); Contato (sem "principal") = pessoas da empresa + "+ Contato"
  (`NovaPessoaDrawer` com a empresa; seleciona a criada — o servidor associa o contato). Sem Próxima ação/Prazo. Depois
  do contato: Previsão · Interesse (Baixo/Médio/Alto → código) · Valor recorrente · Frequência · Valor do contrato ·
  Valor único. Com `tem_itens` (ou ganha) os valores ficam somente leitura com "Calculado das condições comerciais.".
  Kanban: cartão mostra interesse pelo código e "Previsão dd/mm/aaaa" no lugar da próxima ação.
- **2.3 Condições comerciais** (`components/comercial/condicoes-comerciais.tsx`, aba "Produtos e serviços"): tabela de
  itens (DataTable), "+ Produto ou serviço"/Editar/Remover (confirmação), drawer do item (produto do catálogo preenche
  descrição, preço, recorrência e frequência; desconto > 0 exige justificativa; prévia do total), vigência (1–120,
  PATCH da oportunidade), resumo Valor único · Recorrente (frequência) · Equivalente mensal · Valor do contrato com a
  `formula` do servidor; ganha = somente leitura. Botão "✧ Gerar proposta" ali mesmo.
- **2.4 Detalhe** (`components/comercial/oportunidade-drawer.tsx`): drawer largo (`md:w-[max(760px,80vw)]`), etapas
  clicáveis no topo + **Ganho** / **Marcar como perdido**; esquerda: Nova anotação · Nova atividade · Condições
  comerciais · E-mail · Gerar proposta · Analisar registro, contexto da negociação e abas Histórico (filtro "Exibir"
  por grupo de evento) · Atividades (concluir/abrir) · Anotações (`POST …/anotacoes`, contador /5000, lista por
  `?tipo=anotacao,nota`) · Produtos e serviços · E-mails · Propostas (abre o documento: PDF/enviar). Direita: dados
  cadastrados (empresa, contato, responsável, funil, etapa, previsão, interesse, valores, frequência, contrato,
  vigência, origem, qualificação), objetivo/descrição da etapa, motivo + anotação da perda, **campos personalizados**
  (formatados por tipo), contatos ("+ Contato" = cadastro completo de Pessoa e associa) e recebíveis de origem.
  **Marcar como perdido** = modal "Motivo de perda" (`PerdaModal` em `ganho-perda.tsx`): select dos motivos ativos
  (sem lista, texto) + Anotação → "Marcar perda" (`{motivo, observacao}`).
- **2.5 Atividades**: filtro **Responsável** (`GET /atividades/responsaveis`; "Todos os responsáveis" só com
  `todos=true`) e botão **Agenda e sincronização** no cabeçalho abrindo painel estreito à direita com Google Calendar,
  Outlook (estado vindo de `GET /orquestracao/integracoes` para quem vê integrações) e Calendly ("Sem conector"), o aviso
  "Criar atividade não envia mensagens nem convites: o envio depende de um canal conectado." e "Ver integrações".
- **2.6 Propostas**: nav — saiu "Propostas"; **Modelos de proposta** (`/comercial/modelos-proposta`, recurso
  `comercial.propostas`) logo abaixo de Produtos e serviços. `/comercial/propostas` redireciona (server `redirect`) para
  `/comercial/oportunidades`. `GerarPropostaDrawer` ganhou `comItens` (com condições não pede produto: "Os produtos e
  serviços das condições comerciais vão para a proposta").
- **2.7 Metas**: indicador "Taxa de conversão"; unidade derivada do indicador (rótulo "Meta · Percentual (%)" etc., máx.
  100 no percentual) e enviada; tabela Nome da meta · Pessoa/equipe · Período · Meta · **Oportunidade** · **Empresa** ·
  Realizado (contagens clicáveis abrem a composição via `GET /metas/{id}`). "Forecast comercial" sem "configurado", sem
  o texto da img 26 e sem a lista por etapa; abaixo dos cards a tabela Oportunidade · Empresa · Previsão de fechamento
  · Valor recorrente · Valor do contrato · Responsável.
- **2.8 Desempenho**: filtros **Equipe** (padrão `equipe_padrao_id`; nome + gestor) e **Responsável** (gestor + membros
  da equipe escolhida, senão `responsaveis`), enviados como `equipe_id`/`responsavel_id`. Saiu o card "Critérios
  transparentes" (fórmulas seguem no `formula` de cada KPI).
- **2.9 Modelos de e-mail** (`components/comercial/tela-modelos.tsx`, também usado na Governança): sem Status (lista,
  CSV e formulário; "Inativo" aparece junto do nome); botão **Variáveis** (cabeçalho e link no campo Conteúdo) abre o
  painel `PainelVariaveis` (`GET /modelos/variaveis`, grupos › seções, clique copia `{{chave}}`, mostra `observacoes`).
  **Criar e-mail** (`components/comercial/email-oportunidade.tsx`): De (remetente de `/auth/me/envio`, só leitura),
  Para = contatos da oportunidade com e-mail (checkbox; opt-out desabilitado), CC/BCC sob demanda, Assunto, botão
  "Selecionar modelo de e-mail" (modal "Modelos de e-mail" com lista + "Configurar modelos" → `/comercial/modelos`,
  preenche com `POST /modelos/{id}/previa {oportunidade_id}`), Mensagem → `POST …/enviar-email`.
- Drawers do Comercial: nenhum força largura estreita (só os painéis pequenos: Agenda e Variáveis).
- Fora: build completo e teste visual no navegador (só `npm run lint` e `npx tsc --noEmit`, ambos limpos); editor rico
  de e-mail (a mensagem é texto); "Revisar fechamento" (Ganho) continua com o campo de empresa antigo (datalist).
