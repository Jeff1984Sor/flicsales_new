# Contrato — "Módulos, Núcleo, Comercial_11.2026_parte 3.docx" (Jefferson, 26/11/2026)

Quatro frentes em paralelo (backend 1: equipes/oportunidades/atividades; backend 2: chat interno; frontend 1: telas;
frontend 2: chat). Mudou → atualize aqui na seção "Entregue" da sua frente.
**Migração `0009_parte3` e modelos JÁ PRONTOS** (não crie migração):
- core: `Equipe` (`equipe`: nome único, descricao, lider_id, ativo) e `EquipeUsuario` (`equipe_usuario`).
- comercial: `Etapa.objetivo` (String 200) e `Etapa.descricao` (Text, até 1500); `Atividade.participantes_ids`
  (JSON lista de pessoa.id); `Meta.equipe_id` (FK equipe; `Meta.equipe` texto fica como legado);
  `OportunidadeContato` (`oportunidade_contato`: oportunidade_id, pessoa_id, papel); `ChatConversa`, `ChatParticipante`,
  `ChatMensagem`.

## 1. Módulos abrem em nova guia (front)
As abas Comercial · Financeiro · Núcleo (e Assistente) do topo viram **links de verdade** (`<Link href>`), para o botão
direito → "Abrir em nova guia" e Ctrl+clique funcionarem. O destino continua sendo a última tela visitada do módulo
(lida no cliente depois de montar; antes disso, o início do módulo). Itens da lateral já são links — conferir.

## 2. Núcleo › Administração › Usuários e perfis → Equipes (backend 1 + front 1)
- `GET /api/config/equipes` (`configuracoes.ver`; `?incluir_inativas=`) → `EquipeOut[]` `{id, nome, descricao,
  lider_id, lider_nome, ativo, membros: [{id, nome, email}], total_membros}`.
- `GET /api/config/equipes/opcoes` (livre para logados) → `[{id, nome}]` só ativas (para metas, chat e filtros).
- `POST /api/config/equipes` / `PATCH /api/config/equipes/{id}` (`configuracoes.editar`) `{nome, descricao?, lider_id?,
  ativo?, membros_ids?: int[]}` — nome obrigatório e único (sem diferenciar maiúsculas/acentos? use a mesma chave do
  cadastro de empresa se houver helper; senão minúsculas+trim); líder precisa ser usuário ativo e entra como membro.
  Não se exclui (ativo=false). Auditoria `equipe.criar|alterar` com antes→depois (inclui membros).
- `UsuarioOut` ganha `equipes: [{id, nome}]` (a tela de usuários mostra e permite escolher).
- Metas: `MetaCriar/Atualizar/Saida` ganham `equipe_id` (+ `equipe_nome`); `responsavel_tipo="equipe"` exige
  `equipe_id` de equipe ativa (texto `equipe` continua aceito só para metas antigas). A apuração por equipe soma os
  membros da equipe (se hoje soma por texto, passar a usar os membros).
- Front: em `/configuracoes` uma aba **Equipes** (lista + drawer: nome, descrição, líder, membros com busca e
  checkbox, ativo). Metas: select de equipes cadastradas.

## 3. Drawers de cadastro maiores (front)
`Drawer` ganha prop `largura?: "padrao" | "metade"`; `"metade"` = 50vw (mín. 560px; tela cheia no celular). Usar em:
+Oportunidade (form), card/detalhe da Oportunidade, +Atividade (form), +Proposta (form) e detalhe da proposta — em
todas as telas onde abrem (Hoje, Oportunidades, Atividades, Propostas). Layout interno em 2 colunas quando couber.

## 4. Oportunidades (backend 1 + front 1)
1. **Kanban de verdade**: colunas lado a lado ocupando a largura, rolagem horizontal, cabeçalho da coluna com nome,
   quantidade e soma (valor único) da etapa, probabilidade; cartões compactos; arrastar continua. (Já existe
   `Kanban`; deixar no estilo de quadro.)
2. **Criar funil já com etapas**: `POST /api/comercial/funis` aceita `etapas: [{nome, probabilidade, limite_dias?,
   objetivo?, descricao?, criterios?}]` (cria tudo de uma vez, mesma validação do funil: ≥ 2 etapas únicas; "Ganha"/
   "Perdida" não são etapas). Se a rota atual já aceita, só garantir os campos novos. No front, o drawer "+ Criar funil"
   tem a lista de etapas editável (adicionar, remover, reordenar) antes de salvar.
3. **Configurar etapas** com os campos: **Nome da etapa**, **Objetivo da etapa** (até 200, contador, "✧ Escrever com
   IA"), **Descrição da etapa** (até 1500, contador, "✧ Escrever com IA", dica "As informações da etapa ficarão visíveis
   em detalhes da negociação."), além de probabilidade e limite de dias. Backend: schemas de etapa com `objetivo`
   (≤200) e `descricao` (≤1500) — 400 acima do limite. **Escrever com IA**:
   `POST /api/comercial/funis/etapas/escrever` (`comercial.oportunidades.editar`) `{campo: "objetivo"|"descricao",
   funil_nome?, etapa_nome, etapas_do_funil?: str[], texto_atual?}` → `{texto, origem: "ia"}`; IA desligada → 409/503
   com mensagem pronta (padrão do core `ia.IAIndisponivel`). O texto respeita o limite (corta com reticências).
4. O detalhe da oportunidade mostra o **objetivo e a descrição da etapa atual** (OportunidadeOut ganha
   `etapa_objetivo`, `etapa_descricao`).
5. **Tirar** o botão "Campos e processo" e o item de menu/tela **Gestão comercial** (a rota `/comercial/gestao`
   redireciona para `/comercial/oportunidades`). **Modelos de proposta** passam para a tela **Propostas** (botão
   "Modelos de proposta" → drawer/lista). "Configurar automações da área" fica acessível pelo Núcleo (já existe).
6. **Tirar a busca** "Buscar oportunidade ou empresa" da tela de Oportunidades.
7. O select "Todas as pessoas" ganha o rótulo visível **Responsável**.
8. **Contatos da oportunidade**: `GET /api/comercial/oportunidades/{id}/contatos` → `[{pessoa_id, nome, email,
   telefone, cargo, papel, principal: bool, opt_out: bool}]` (principal = `contato_id`, + `oportunidade_contato`);
   `POST …/{id}/contatos` `{pessoa_id?, papel?, nova_pessoa?: {nome, email?, telefone?, cargo?}}` — com `nova_pessoa`
   cria a Pessoa (empresa = da oportunidade; regras do cadastro de pessoa) e associa; sem contato principal, o primeiro
   associado vira o principal. `DELETE …/{id}/contatos/{pessoa_id}` (desassocia; o principal não pode ser removido
   sem trocar). Escopo "só meus" (404). Auditoria `oportunidade.contato_associar|desassociar`. Permissão
   `comercial.oportunidades.*`. O drawer da oportunidade ganha a seção "Contatos".

## 5. Atividades (backend 1 + front 1)
1. **Horário / Horário final alinhados** (mesma linha, mesma altura, rótulos na mesma altura). **Horário final só
   aparece quando o tipo é Reunião**. Backend: para tipo ≠ reuniao, `hora_fim` é ignorada (gravada null); reunião
   continua exigindo início < fim no mesmo dia.
2. **Fuso**: lista suspensa com os fusos do Brasil (rótulos amigáveis): `America/Noronha` "Fernando de Noronha
   (UTC−2)", `America/Sao_Paulo` "Brasília (UTC−3)", `America/Bahia` "Bahia (UTC−3)", `America/Fortaleza`
   "Nordeste (UTC−3)", `America/Recife`, `America/Belem` "Pará (UTC−3)", `America/Araguaina` "Tocantins (UTC−3)",
   `America/Maceio`, `America/Cuiaba` "Mato Grosso (UTC−4)", `America/Campo_Grande` "Mato Grosso do Sul (UTC−4)",
   `America/Manaus` "Amazonas (UTC−4)", `America/Porto_Velho` "Rondônia (UTC−4)", `America/Boa_Vista` "Roraima
   (UTC−4)", `America/Rio_Branco` "Acre (UTC−5)". Backend: domínio puro `FUSOS_BRASIL` (lista de pares) + validação
   (fuso fora da lista → 400) + `GET /api/comercial/atividades/fusos` (livre para quem vê atividades). Atividades
   antigas com outro fuso continuam válidas até serem editadas (só valida quando o valor muda).
3. **Participantes / destinatário**: escolher da lista de contatos da oportunidade (rota do item 4.8) — múltipla
   escolha; "+ Novo contato" cadastra e associa à oportunidade (mesma rota). Backend: `participantes_ids` (pessoas;
   precisam existir; quando houver oportunidade, precisam estar associadas a ela) e `participantes` texto continua
   (preenchido automaticamente com "Nome <email>; …" quando vierem ids, e livre quando não houver oportunidade).
   `AtividadeOut` ganha `participantes_ids` e `participantes_detalhe: [{id, nome, email}]`.

## 6. Comunicações → Chat interno (backend 2 + front 2)
O item de menu "Comunicações" vira **"Chat interno"** (mesma rota `/comercial/comunicacoes`, mesma permissão
`comercial.comunicacoes`). A tela tem duas abas: **Chat interno** (padrão) e **Comunicações com clientes** (a tela
atual: importar conteúdo, análise, e-mails/WhatsApp enviados — nada se perde).
Backend (arquivo novo `app/modules/comercial/rotas_chat.py`, prefixo `/comercial/chat`; ver = `comercial.comunicacoes.ver`
para ler e enviar mensagens — conversar não é editar registro de negócio; criar grupo também com `.ver`):
- `GET /chat/conversas` → `[{id, tipo, nome (direta = nome do outro usuário), equipe_id, participantes: [{id, nome}],
  ultima_mensagem: {texto (até 120), autor_nome, criado_em} | null, nao_lidas: int}]` ordenadas por última mensagem.
  Só as conversas de que o usuário participa.
- `POST /chat/conversas` `{tipo: "direta", usuario_id}` → devolve a existente se já houver (idempotente) ou cria;
  `{tipo: "grupo", nome, participantes_ids: int[], equipe_id?}` (com `equipe_id`, participantes = membros da equipe +
  quem criou). Usuários precisam estar ativos e com acesso ao sistema. Auditoria `chat.conversa_criar`.
- `GET /chat/conversas/{id}/mensagens?antes_de=<id>&limite=50` (mais antigas por paginação) e
  `?depois_de=<id>` (novas, para atualização a cada poucos segundos) → `[{id, autor_id, autor_nome, texto, criado_em,
  registro: {tipo, id, rotulo, href} | null}]`. Não participante → 404.
- `POST /chat/conversas/{id}/mensagens` `{texto (1–4000), registro_tipo?: "oportunidade"|"empresa"|"pessoa"|
  "proposta"|"atividade", registro_id?}` — o registro precisa existir e o autor precisa poder vê-lo (senão 400
  "Registro não encontrado."). Não audita cada mensagem (é conversa), mas não se apaga nada.
- `POST /chat/conversas/{id}/lida` `{ate_id}` → marca lida. `GET /chat/nao-lidas` → `{total}` (para o selo do menu).
- `POST /chat/conversas/{id}/participantes` `{usuario_id}` (só grupo; quem participa pode adicionar) e
  `POST /chat/conversas/{id}/sair` (só grupo).
- Texto do chat é dado: a IA não usa o chat interno nesta fase.
- Testes: idempotência da direta, não participante 404, não lidas, paginação antes/depois, registro sem permissão.
Front 2: lista de conversas (busca, selo de não lidas, "+ Nova conversa": pessoa ou grupo/equipe), painel da conversa
(mensagens agrupadas por dia, autor, hora; caixa de texto com Enter envia / Shift+Enter quebra linha; "Vincular
registro" com busca; link do registro abre a tela dele), atualização a cada 5 s (`refetchInterval`) só com a aba
visível, marca lida ao abrir. Selo de não lidas no item "Chat interno" da lateral (`GET /chat/nao-lidas` a cada 30 s).

## 7. Metas e forecast (front 1)
Campos **Início** e **Fim** alinhados (mesma linha, mesma altura, rótulos alinhados).

## 8. Modelos de comunicação → "Modelos de e-mail" (front 1)
Renomear no menu, título da tela, breadcrumb, paleta e textos que citam a tela. Rota igual.

## Entregue — backend 1
Sem migração nova (usa a `0009_parte3`); nenhum modelo alterado. Regras puras com teste em `app/domain/equipe.py`,
`app/domain/contatos_oportunidade.py`, `app/domain/funil.py` (textos da etapa/IA) e `app/domain/atividade.py`
(fusos, horário final, participantes); `tests/domain/test_parte3.py`, `tests/core/test_equipes.py`,
`tests/comercial/test_parte3.py`.

**Equipes** (`app/core/routes/config.py`; regras em `core/permissoes.py`: `/config/equipes/opcoes` livre,
`/config/equipes*` → `configuracoes.ver|editar`)
- `GET /api/config/equipes?incluir_inativas=false` → `EquipeOut[]` `{id, nome, descricao, lider_id, lider_nome, ativo,
  membros: [{id, nome, email}] (ordem por nome), total_membros}` ordenadas por nome.
- `GET /api/config/equipes/{id}` → `EquipeOut` (404 "Equipe não encontrada."). *(extra, não estava no contrato)*
- `GET /api/config/equipes/opcoes` → `[{id, nome}]` só ativas, por nome.
- `POST /api/config/equipes` (201) `{nome, descricao? (≤1000), lider_id?, ativo?=true, membros_ids?: int[]}`;
  `PATCH /api/config/equipes/{id}` grava só o que veio; `membros_ids` **substitui** a lista inteira; mudar só o
  `lider_id` mantém os membros e acrescenta o líder. Nome único pela mesma chave do cadastro de empresa
  (`chave_de_nome`: sem maiúsculas/acentos/espaços extras) → 400 "Já existe uma equipe com este nome…". Líder inativo →
  400 "O líder precisa ser um usuário ativo…"; membro inativo/inexistente → 400 "Só usuários ativos podem ser membros…"
  (membro que já estava e foi desativado depois não trava a edição). Sem DELETE (inativar com `ativo=false`).
  Auditoria `equipe.criar` / `equipe.alterar` com antes→depois, incluindo `membros_ids`.
- `UsuarioOut.equipes: [{id, nome}]` em `GET /config/usuarios`, `POST` e `PATCH /config/usuarios/{id}`. A escolha das
  equipes do usuário é feita pela equipe (`PATCH /config/equipes/{id}` com `membros_ids`); `UsuarioPatch` **não** ganhou
  `equipes_ids`.

**Metas** — `MetaCriar/MetaAtualizar.equipe_id`, `MetaOut.equipe_id` + `equipe_nome` (nome da equipe cadastrada ou o
texto legado). `responsavel_tipo="equipe"` exige `equipe_id` (400 "Escolha uma equipe cadastrada para a meta
(Administração › Usuários e perfis › Equipes)."); equipe nova/trocada precisa estar ativa (400 "Equipe não encontrada ou
inativa…"). Meta nova grava `equipe=null`; meta antiga só com texto continua editável enquanto o texto não mudar;
ao escolher `equipe_id` o texto é limpo. Apuração: equipe cadastrada soma os **membros atuais** (oportunidades ganhas /
atividades concluídas cujo responsável é membro); fórmula "… pelos membros da equipe ÷ meta". Meta legada (texto)
continua somando tudo, como antes.

**Funis e etapas**
- `POST /api/comercial/funis` `etapas: (string | {nome, probabilidade?, limite_dias?, objetivo?, descricao?,
  criterios?})[]` — strings continuam aceitas. Etapa só com nome = padrão antigo (probabilidade crescente até 80%,
  limite 7 dias, critérios "Título e responsável"); com `probabilidade` ou `limite_dias` usa o enviado (limite ausente =
  sem limite). Mesma validação (≥ 2 únicas, sem Ganha/Perdida).
- `EtapaOut` ganha `objetivo`, `descricao`. `PUT /funis/{id}/etapas`: `EtapaConfig` aceita `objetivo`/`descricao`;
  **ausentes numa etapa existente mantêm o gravado** (envie `null`/"" para limpar). Acima de 200/1500 → **400**
  "O objetivo da etapa tem no máximo 200 caracteres (hoje tem N). Resuma o texto." (idem descrição, 1500).
- `POST /api/comercial/funis/etapas/escrever` (`comercial.oportunidades.editar`) `{campo: "objetivo"|"descricao",
  funil_nome?, etapa_nome, etapas_do_funil?: str[], texto_atual?}` → `{texto, origem: "ia"}` (nada é gravado; texto
  cortado com "…" no limite). IA desligada/sem chave → **409** com a mensagem do core; provedor falhou ou resposta fora
  do formato → **503** com mensagem pronta.
- `OportunidadeOut` (lista e detalhe) ganha `etapa_objetivo`, `etapa_descricao`.

**Contatos da oportunidade** (`comercial.oportunidades.*`; "só meus" → 404)
- `GET /api/comercial/oportunidades/{id}/contatos` → `[{pessoa_id, nome, email, telefone, cargo, papel, principal,
  opt_out}]`, principal primeiro, depois na ordem de associação. `opt_out` = pessoa com "opt_out" nas permissões de
  comunicação.
- `POST …/{id}/contatos` (201) `{pessoa_id? | nova_pessoa?: {nome, email?, telefone?, cargo?}, papel? (≤80)}` — exatamente
  um dos dois (400 "Escolha uma pessoa cadastrada ou preencha o novo contato (um dos dois)."). **Devolve a lista
  atualizada** (mesmo formato do GET). `nova_pessoa` exige também `nucleo.cadastros.editar` (403 sem ela), cria a Pessoa
  com a empresa e o endereço da oportunidade (nome obrigatório, e-mail com "@", campos padrão obrigatórios do Núcleo) e
  audita `pessoa.criar`. Pessoa inexistente/inativa → 400; já associada (ou principal) → 400 "Esta pessoa já é contato
  desta oportunidade.". Sem principal, a pessoa vira o principal (`contato_id`).
- `DELETE …/{id}/contatos/{pessoa_id}` → lista atualizada; principal → 400 "Este é o contato principal: troque o
  contato principal da oportunidade antes de removê-lo."; não associado → 404. A pessoa continua cadastrada.
- Trocar `contato_id` no `PATCH /oportunidades/{id}` mantém o principal anterior na lista (vira associado).
- Auditoria `oportunidade.contato_associar|contato_desassociar` + evento "nota" no histórico da oportunidade.

**Atividades**
- `GET /api/comercial/atividades/fusos` (`comercial.atividades.ver`) → `[{valor, rotulo}]` (14 fusos, ordem do
  contrato). Rótulos que faltavam no contrato: `America/Recife` "Pernambuco (UTC−3)", `America/Maceio` "Alagoas e
  Sergipe (UTC−3)".
- `fuso` fora da lista → 400 "Fuso horário inválido. Escolha um dos fusos do Brasil da lista."; ausente/vazio → atual
  (ou `America/Sao_Paulo`). No PATCH, reenviar o mesmo fuso antigo fora da lista é aceito (só valida quando muda).
- `hora_fim` só em reunião: outros tipos gravam `null` (inclusive quando a atividade deixa de ser reunião no PATCH).
  Reunião continua exigindo início < fim.
- `AtividadeCriar/Atualizar.participantes_ids: int[]` (pessoas, sem repetição). Precisam existir (400 "Participante não
  encontrado…") e, com oportunidade, estar entre os contatos dela — principal + associados (400 "Escolha participantes
  entre os contatos da oportunidade (ou associe a pessoa à oportunidade antes)."). Com ids, `participantes` é montado
  ("Nome <email>; Nome") e o texto enviado é ignorado; sem ids, texto livre. `AtividadeOut` ganha `participantes_ids`
  e `participantes_detalhe: [{id, nome, email}]`.

**Fora / divergências**: as rotas de IA da orquestração e o motor de automações continuam chamando
`validar_atividade` com `hora_fim` como recebem (não são deste módulo); `PATCH /config/usuarios` não altera equipes.

## Entregue — backend 2 (chat)
Arquivos: `app/modules/comercial/rotas_chat.py` (incluído em `comercial/routes.py`), `app/domain/chat.py`,
`tests/comercial/test_chat.py`. Sem migração nova (usa a `0009`). Todas as rotas `/api/comercial/chat/*` exigem só
`comercial.comunicacoes.ver` (regra `("*", r"/comercial/chat", ...)` no próprio `rotas_chat.py`).
- `GET /chat/conversas` → `ConversaOut[]` `{id, tipo, nome, equipe_id, participantes: [{id, nome}] (por nome),
  ultima_mensagem: {texto ≤120 com "…", autor_nome, criado_em} | null, nao_lidas}`; ordem: última mensagem (ou criação)
  mais recente primeiro.
- `POST /chat/conversas` — direta: **201** quando cria, **200** devolvendo a existente (qualquer lado pedindo);
  consigo mesmo → 400 "Escolha outra pessoa para conversar."; sem `usuario_id` → 400. Grupo: `nome` obrigatório (sem
  nome usa o da equipe; ≤120); com `equipe_id` (ativa) entram os membros ativos da equipe + escolhidos + quem criou;
  precisa de ao menos mais uma pessoa. Usuário inexistente/inativo/sem acesso → 400. Auditoria `chat.conversa_criar`.
- `GET /chat/conversas/{id}/mensagens?antes_de=&depois_de=&limite=` (limite 1–200, padrão 50; 422 fora) → sempre em
  ordem cronológica (id crescente). Sem cursor = as últimas `limite`; `antes_de` = as anteriores; `depois_de` = as
  novas. Os dois juntos → 400. `MensagemOut` `{id, autor_id, autor_nome, texto, criado_em, registro: {tipo, id,
  rotulo, href} | null}`.
- `POST /chat/conversas/{id}/mensagens` (201) — texto 1–4000 sem espaços nas pontas (400 com mensagem);
  `registro_tipo` fora da lista → 422; tipo sem id (ou o contrário) → 400. Registro inexistente, sem a permissão de
  ver do recurso (`comercial.oportunidades|propostas|atividades.ver`, `nucleo.cadastros.ver` p/ empresa e pessoa) ou
  fora do "só meus" → 400 "Registro não encontrado.". Rótulos: oportunidade = título, proposta = "título vN",
  atividade = assunto, empresa/pessoa = nome. `href` = `/comercial/<oportunidades|empresas|pessoas|propostas|atividades>?id=N`.
  Quem LÊ sem acesso ao registro recebe `rotulo: "Registro sem acesso"` (tipo, id e href continuam). Enviar marca a
  conversa como lida para o autor. Mensagem não é auditada nem apagada.
- `POST /chat/conversas/{id}/lida` `{ate_id}` → `{conversa_id, lida_ate_id, nao_lidas}`; a marca nunca volta nem passa da
  última mensagem; `ate_id < 1` → 400. `GET /chat/nao-lidas` → `{total}` (só mensagens de outros autores).
- `POST /chat/conversas/{id}/participantes` `{usuario_id}` → `ConversaOut` (só grupo, senão 400; repetir não duplica;
  quem entra vê o histórico sem ele contar como não lido). Auditoria `chat.participante_adicionar`.
- `POST /chat/conversas/{id}/sair` → `{ok, detail}` (só grupo, senão 400). Remove a participação; as mensagens ficam.
  Auditoria `chat.sair`.
- Não participante (inclusive o Gestor) → 404 "Conversa não encontrada." em todas as rotas da conversa.
- Fora do escopo: não exige que o convidado tenha `comercial.comunicacoes.ver` (só ativo + acesso ao sistema, como
  pede o contrato) — um usuário do Financeiro pode ser posto num grupo, mas não abre o chat (403).

## Entregue — frontend 1
- Abas de módulo e logo são `<Link>` (destino = última tela do módulo, lida no cliente). `Drawer largura="metade"` =
  `max(560px, 50vw)` (tela cheia no celular) + `GradeDrawer`/`LinhaCampos` em `components/flic/drawer.tsx`.
- Oportunidades: Kanban em quadro (nome, quantidade, soma do valor único, probabilidade); sem busca e sem "Campos e
  processo"; rótulo "Responsável"; "+ Criar funil" envia `etapas: EtapaEntrada[]`; etapas com objetivo/descrição,
  contador e "✧ Escrever com IA"; drawer com objetivo/descrição da etapa e seção Contatos (`/oportunidades/{id}/contatos`).
- Atividades: horários na mesma linha, final só em Reunião (`hora_fim: null` nos demais), fuso de `GET
  /atividades/fusos` (`{valor, rotulo}`; lista local se falhar), `participantes_ids` com "+ Novo contato".
- `/comercial/gestao` redireciona para Oportunidades; "Modelos de proposta" é botão/drawer em Propostas.
- `/configuracoes/equipes` (lista + drawer); usuários mostram as equipes; metas com select de equipe (`equipe_id`;
  texto legado preservado como opção "(sem cadastro)"). "Modelos de comunicação" → "Modelos de e-mail".
