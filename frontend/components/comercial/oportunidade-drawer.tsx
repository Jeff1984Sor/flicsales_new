"use client";

/**
 * OportunidadeDrawer — detalhe da oportunidade em painel largo, em duas colunas.
 *
 * Props:
 *  - `id: number | null`      oportunidade aberta (null = fechado)
 *  - `onFechar: () => void`
 *
 * Topo: etapas clicáveis do funil + Ganho / Perdido (modal com motivo da lista e anotação).
 * Esquerda (≈ 2/3): ações Nova anotação · Nova atividade · Condições comerciais · E-mail · Gerar proposta, contexto da
 * negociação e as abas Histórico · Atividades · Anotações · Produtos e serviços · E-mails · Propostas.
 * Direita (≈ 1/3): dados cadastrados (empresa, contatos, responsável, funil/etapa com objetivo e descrição, previsão,
 * interesse, valores, frequência, contrato, origem…), campos personalizados e recebíveis de origem.
 * Anotação é dado do usuário (nunca instrução para a IA).
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { CalendarPlus, Check, FileText, Mail, NotebookPen, ShoppingBag } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Dinheiro } from "@/components/flic/dinheiro";
import { Drawer } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { abrirAssistente } from "@/components/flic/eventos";
import { NativeSelect } from "@/components/flic/form";
import { Anexos } from "@/components/flic/anexos";
import { Fonte } from "@/components/flic/fonte";
import { notificar } from "@/components/flic/toast";
import { useConcluirAtividade } from "@/components/playbooks/concluir-atividade";
import { PlaybookDaEtapa } from "@/components/playbooks/playbook-etapa";
import { RoteiroDaTarefa, temRoteiro } from "@/components/playbooks/roteiro-tarefa";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data, dataHora } from "@/lib/format";
import {
  type Atividade,
  type CampoOpcao,
  type Evento,
  type Oportunidade,
  type OportunidadeDetalhe,
  type Proposta,
  rotuloFrequencia,
  rotuloInteresse,
  rotuloTipoAtividade,
} from "@/lib/tipos-comercial";
import type { Pagina } from "@/lib/types";
import { cn } from "@/lib/utils";

import { AtividadeForm } from "./atividade-form";
import { CondicoesComerciais } from "./condicoes-comerciais";
import { ContatosOportunidade } from "./contatos-oportunidade";
import { CHAVE, hora, useInvalidarComercial, useOpcoes } from "./dados";
import { CriarEmailDrawer, EmailsOportunidade } from "./email-oportunidade";
import { GanhoDrawer, PerdaModal } from "./ganho-perda";
import { GerarPropostaDrawer } from "./gerar-proposta";
import { OportunidadeForm } from "./oportunidade-form";
import { PropostaDrawer, rotuloStatusProposta, tomStatusProposta } from "./proposta-drawer";

const ROTULO_EVENTO: Record<string, string> = {
  criada: "Criada",
  etapa: "Etapa",
  ganha: "Ganha",
  perdida: "Perdida",
  reaberta: "Reaberta",
  proxima_acao: "Próxima ação",
  proposta: "Proposta",
  reuniao: "Reunião vinculada",
  nota: "Anotação",
  anotacao: "Anotação",
  responsavel: "Responsável",
  atividade: "Atividade",
  atividade_concluida: "Atividade concluída",
  item: "Produtos e serviços",
  email: "E-mail",
};

/** Filtro "Exibir" do Histórico: grupos de tipos de evento. */
const FILTROS_HISTORICO: { valor: string; rotulo: string; tipos: string[] }[] = [
  { valor: "todos", rotulo: "Todos os eventos", tipos: [] },
  { valor: "etapas", rotulo: "Etapas e resultado", tipos: ["criada", "etapa", "ganha", "perdida", "reaberta"] },
  { valor: "responsavel", rotulo: "Responsável", tipos: ["responsavel"] },
  { valor: "atividades", rotulo: "Atividades", tipos: ["atividade", "atividade_concluida", "reuniao", "proxima_acao"] },
  { valor: "anotacoes", rotulo: "Anotações", tipos: ["anotacao", "nota"] },
  { valor: "itens", rotulo: "Produtos e serviços", tipos: ["item"] },
  { valor: "propostas", rotulo: "Propostas", tipos: ["proposta"] },
  { valor: "emails", rotulo: "E-mails", tipos: ["email"] },
];

type Aba = "historico" | "atividades" | "anotacoes" | "produtos" | "emails" | "propostas";

const ABAS: { valor: Aba; rotulo: string }[] = [
  { valor: "anotacoes", rotulo: "Anotações" },
  { valor: "atividades", rotulo: "Atividades" },
  { valor: "emails", rotulo: "E-mails" },
  { valor: "produtos", rotulo: "Produtos e serviços" },
  { valor: "propostas", rotulo: "Propostas" },
  { valor: "historico", rotulo: "Histórico" },
];

/** A rota de histórico pode devolver a lista ou uma página. */
const eventosDe = (r: Evento[] | Pagina<Evento> | undefined): Evento[] => (r ? (Array.isArray(r) ? r : r.itens) : []);

export function OportunidadeDrawer({ id, onFechar }: { id: number | null; onFechar: () => void }) {
  const { pode } = useAuth();
  const editar = pode("comercial.oportunidades.editar");
  const editarPropostas = pode("comercial.propostas.editar");
  const editarAtividades = pode("comercial.atividades.editar");
  const enviarEmail = pode("comercial.comunicacoes.editar");
  const invalidar = useInvalidarComercial();
  const { data: opcoes } = useOpcoes();
  const [aba, setAba] = useState<Aba>("anotacoes");
  const [ganho, setGanho] = useState(false);
  const [perda, setPerda] = useState(false);
  const [edicao, setEdicao] = useState(false);
  const [gerarProposta, setGerarProposta] = useState(false);
  const [proposta, setProposta] = useState<Proposta | null>(null);
  const [novaAtividade, setNovaAtividade] = useState(false);
  const [atividade, setAtividade] = useState<Atividade | null>(null);
  const [email, setEmail] = useState(false);
  const [focoAnotacao, setFocoAnotacao] = useState(0);

  const { data: o, isPending } = useQuery({
    queryKey: [CHAVE, "oportunidade", id],
    queryFn: () => api.get<OportunidadeDetalhe>(`/comercial/oportunidades/${id}`),
    enabled: id != null,
  });

  const mover = useMutation({
    mutationFn: (etapaId: number) => api.post<Oportunidade>(`/comercial/oportunidades/${id}/mover`, { etapa_id: etapaId }),
    onSuccess: (r) => {
      invalidar();
      notificar(`Movida para ${r.etapa_nome}`);
    },
  });
  const reabrir = useMutation({
    mutationFn: () => api.post<Oportunidade>(`/comercial/oportunidades/${id}/reabrir`),
    onSuccess: () => {
      invalidar();
      notificar("Oportunidade reaberta");
    },
  });

  // "Ver tarefa do workflow" no card do playbook: abre a ficha da tarefa
  const abrirTarefa = (tarefaId: number) => {
    api
      .get<Atividade>(`/comercial/atividades/${tarefaId}`)
      .then(setAtividade)
      .catch((e: unknown) => notificar(e instanceof Error ? e.message : "Não foi possível abrir a tarefa."));
  };

  const fechar = () => {
    setAba("anotacoes");
    onFechar();
  };

  const etapas = opcoes?.funis.find((f) => f.id === o?.funil_id)?.etapas ?? [];
  const ordemAtual = etapas.find((e) => e.id === o?.etapa_id)?.ordem ?? -1;
  const aberta = o?.resultado === "aberta";
  const rotulo = o ? `OPORTUNIDADE / ${(aberta ? (o.etapa_nome ?? "Aberta") : o.resultado === "ganha" ? "Ganha" : "Perdida").toUpperCase()}` : undefined;

  return (
    <>
      <Drawer
        aberto={id != null}
        onFechar={fechar}
        largura="metade"
        className="md:w-[max(760px,80vw)]"
        rotulo={rotulo}
        titulo={o?.titulo}
        descricao={o ? `${o.empresa_nome ?? "Empresa a definir"} · ${o.responsavel_nome ?? ""}` : undefined}
      >
        {isPending || !o ? (
          <div className="space-y-3">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-60 w-full" />
          </div>
        ) : (
          <>
            {/* etapas clicáveis + resultado */}
            <div className="flex flex-wrap items-center gap-3">
              <ol className="flex min-w-0 flex-1 flex-wrap gap-1" aria-label="Etapas do funil">
                {etapas.map((e) => {
                  const atual = aberta && e.id === o.etapa_id;
                  const passou = aberta ? e.ordem < ordemAtual : o.resultado === "ganha";
                  return (
                    <li key={e.id}>
                      <button
                        type="button"
                        disabled={!editar || !aberta || atual || mover.isPending}
                        onClick={() => mover.mutate(e.id)}
                        title={aberta && !atual ? `Mover para ${e.nome}` : e.nome}
                        className={cn(
                          "rounded-[7px] border px-3 py-1.5 text-xs font-semibold transition",
                          atual ? "border-primary bg-primary text-primary-foreground" : passou ? "border-primary/30 bg-primary/10 text-primary" : "border-line bg-surface text-muted",
                          aberta && !atual && editar && "hover:border-primary hover:text-primary",
                        )}
                      >
                        {e.nome}
                      </button>
                    </li>
                  );
                })}
              </ol>
              <div className="flex shrink-0 flex-wrap gap-2">
                {aberta && editar && (
                  <>
                    <Button onClick={() => setGanho(true)}>Ganho</Button>
                    <Button variant="outline" onClick={() => setPerda(true)}>
                      Perdido
                    </Button>
                  </>
                )}
                {o.resultado === "ganha" && <Etiqueta tom="green">Venda ganha • revisar financeiro</Etiqueta>}
                {o.resultado === "perdida" && (
                  <>
                    <Etiqueta tom="amber">Perdida</Etiqueta>
                    {editar && (
                      <Button variant="outline" size="sm" onClick={() => reabrir.mutate()} disabled={reabrir.isPending}>
                        Reabrir
                      </Button>
                    )}
                  </>
                )}
              </div>
            </div>
            {o.alem_do_limite && aberta && <p className="mt-2 text-xs text-amber-ink">Há {o.dias_na_etapa} dias nesta etapa, além do limite configurado.</p>}

            <div className="mt-5 grid items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
              {/* esquerda: ações e abas */}
              <div className="min-w-0">
                <div className="flex flex-wrap gap-2">
                  {editar && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setAba("anotacoes");
                        setFocoAnotacao((n) => n + 1);
                      }}
                    >
                      <NotebookPen /> Nova anotação
                    </Button>
                  )}
                  {editarAtividades && (
                    <Button variant="outline" size="sm" onClick={() => setNovaAtividade(true)}>
                      <CalendarPlus /> Nova atividade
                    </Button>
                  )}
                  <Button variant="outline" size="sm" onClick={() => setAba("produtos")}>
                    <ShoppingBag /> Condições comerciais
                  </Button>
                  {enviarEmail && (
                    <Button variant="outline" size="sm" onClick={() => setEmail(true)}>
                      <Mail /> E-mail
                    </Button>
                  )}
                  {aberta && editarPropostas && (
                    <Button variant="outline" size="sm" onClick={() => setGerarProposta(true)}>
                      <FileText /> Gerar proposta
                    </Button>
                  )}
                  <Button variant="outline" size="sm" onClick={() => abrirAssistente("Este registro", { tipo: "oportunidade", id: o.id, rotulo: `${o.empresa_nome ?? ""} · ${o.titulo}` })}>
                    <span className="text-accent">✧</span> Analisar registro
                  </Button>
                </div>

                <div className="mt-4 rounded-[8px] border border-electric/20 bg-electric/5 p-4">
                  <h3 className="text-sm font-bold">✧ Contexto da negociação</h3>
                  <p className="mt-2 text-sm leading-relaxed">{o.contexto.texto}</p>
                  <Fonte fonte={o.contexto.fonte ?? undefined} limite={o.contexto.limite} />
                </div>

                <div role="tablist" aria-label="Seções da oportunidade" className="mt-5 flex gap-1 overflow-x-auto overflow-y-hidden border-b border-line">
                  {ABAS.map((a) => (
                    <button
                      key={a.valor}
                      type="button"
                      role="tab"
                      aria-selected={aba === a.valor}
                      onClick={() => setAba(a.valor)}
                      className={cn(
                        "-mb-px shrink-0 border-b-2 px-3 py-2 text-sm font-semibold transition",
                        aba === a.valor ? "border-primary text-primary" : "border-transparent text-muted hover:text-ink",
                      )}
                    >
                      {a.rotulo}
                    </button>
                  ))}
                </div>
                <div className="pt-4" role="tabpanel">
                  {aba === "historico" && <AbaHistorico oportunidadeId={o.id} />}
                  {aba === "atividades" && (
                    <AbaAtividades oportunidadeId={o.id} editar={editarAtividades} onNova={() => setNovaAtividade(true)} onAbrir={setAtividade} />
                  )}
                  {aba === "anotacoes" && <AbaAnotacoes key={focoAnotacao} oportunidadeId={o.id} editar={editar} focar={focoAnotacao > 0} />}
                  {aba === "produtos" && (
                    <CondicoesComerciais oportunidade={o} editar={editar} podeGerarProposta={editarPropostas} onGerarProposta={() => setGerarProposta(true)} />
                  )}
                  {aba === "emails" && <EmailsOportunidade oportunidade={o} podeEnviar={enviarEmail} onCriar={() => setEmail(true)} />}
                  {aba === "propostas" && (
                    <AbaPropostas oportunidadeId={o.id} podeGerar={aberta && editarPropostas} onGerar={() => setGerarProposta(true)} onAbrir={setProposta} />
                  )}
                </div>
              </div>

              {/* direita: dados cadastrados */}
              <aside className="min-w-0 space-y-4">
                <DadosOportunidade
                  o={o}
                  campos={(opcoes?.campos ?? []).filter((c) => c.objeto === "oportunidade")}
                  editar={editar}
                  onEditar={() => setEdicao(true)}
                  playbook={<PlaybookDaEtapa oportunidadeId={o.id} responsavelId={o.responsavel_id} onAbrirTarefa={abrirTarefa} />}
                />
                {/* fica ao lado das abas: dá para anexar de qualquer uma delas */}
                <div className="rounded-[10px] border border-line bg-surface p-4">
                  <Anexos objeto="oportunidade" id={o.id} />
                </div>
                <ContatosOportunidade oportunidadeId={o.id} empresaId={o.empresa_id} editar={editar} />
                <Recebiveis o={o} />
              </aside>
            </div>
          </>
        )}
      </Drawer>
      <GanhoDrawer oportunidade={o ?? null} aberto={ganho} onFechar={() => setGanho(false)} />
      <PerdaModal oportunidade={o ?? null} aberto={perda} onFechar={() => setPerda(false)} />
      <OportunidadeForm aberto={edicao} onFechar={() => setEdicao(false)} oportunidade={o ?? null} />
      <GerarPropostaDrawer
        aberto={gerarProposta}
        onFechar={() => setGerarProposta(false)}
        oportunidadeId={o?.id ?? null}
        comItens={!!o?.tem_itens}
        aoCriar={(p) => {
          setAba("propostas");
          setProposta(p);
        }}
      />
      <PropostaDrawer proposta={proposta} onTrocar={setProposta} />
      <AtividadeForm aberto={novaAtividade} onFechar={() => setNovaAtividade(false)} inicial={o ? { oportunidade_id: o.id, empresa_id: o.empresa_id } : undefined} />
      <AtividadeForm
        aberto={!!atividade}
        atividade={atividade}
        onFechar={() => setAtividade(null)}
        cabecalho={atividade ? <RoteiroDaTarefa atividade={atividade} /> : undefined}
      />
      <CriarEmailDrawer aberto={email} onFechar={() => setEmail(false)} oportunidade={o ?? null} />
    </>
  );
}

// ------------------------------------------------------------------------------------------------ coluna direita
function Linha({ rotulo, children }: { rotulo: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-muted">{rotulo}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </>
  );
}

function valorCampo(c: CampoOpcao, v: unknown): React.ReactNode {
  if (v == null || v === "" || (Array.isArray(v) && v.length === 0)) return "—";
  if (c.tipo === "moeda") return <Dinheiro valor={String(v)} />;
  if (c.tipo === "data" && typeof v === "string") return data(v);
  if (c.tipo === "sim_nao") return v === true || v === "true" ? "Sim" : "Não";
  if (Array.isArray(v)) return v.map(String).join(", ");
  if (c.tipo === "link" && typeof v === "string") {
    return (
      <a href={v} target="_blank" rel="noopener noreferrer" className="text-primary underline">
        {v}
      </a>
    );
  }
  return String(v);
}

function DadosOportunidade({
  o,
  campos,
  editar,
  onEditar,
  playbook,
}: {
  o: OportunidadeDetalhe;
  campos: CampoOpcao[];
  editar: boolean;
  onEditar: () => void;
  playbook?: React.ReactNode;
}) {
  const calculado = !!o.tem_itens;
  return (
    <section className="card-surface p-4" aria-label="Dados da oportunidade">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-bold">Dados da oportunidade</h3>
        {editar && (
          <Button variant="outline" size="sm" onClick={onEditar}>
            Editar
          </Button>
        )}
      </div>
      <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-sm">
        <Linha rotulo="Empresa">{o.empresa_nome ?? "A definir"}</Linha>
        <Linha rotulo="Contato">{o.contato_nome ?? "Não informado"}</Linha>
        <Linha rotulo="Responsável">{o.responsavel_nome ?? "—"}</Linha>
        <Linha rotulo="Funil">{o.funil_nome ?? "—"}</Linha>
        <Linha rotulo="Etapa">{o.resultado === "aberta" ? (o.etapa_nome ?? "—") : o.resultado === "ganha" ? "Ganha" : "Perdida"}</Linha>
      </dl>
      {/* playbook da etapa: logo depois da identificação do negócio e antes dos valores */}
      {playbook}
      <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-sm">
        <Linha rotulo="Previsão">{o.previsao_fechamento ? data(o.previsao_fechamento) : "Não definida"}</Linha>
        <Linha rotulo="Interesse">{o.interesse_rotulo ?? rotuloInteresse(o.interesse)}</Linha>
        <Linha rotulo="Valor recorrente">
          <Dinheiro valor={o.valor_recorrente ?? o.valor_recorrente_mensal} />
        </Linha>
        <Linha rotulo="Frequência">{rotuloFrequencia(o.frequencia)}</Linha>
        <Linha rotulo="Valor do contrato">
          <Dinheiro valor={o.valor_contrato ?? "0"} />
        </Linha>
        <Linha rotulo="Vigência">{o.vigencia_meses ?? 12} meses</Linha>
        <Linha rotulo="Origem">{o.origem ?? "—"}</Linha>
        {o.necessidade && <Linha rotulo="Necessidade">{o.necessidade}</Linha>}
        {o.decisor && <Linha rotulo="Decisor">{o.decisor}</Linha>}
        {o.orcamento_concorrencia && <Linha rotulo="Orçamento">{o.orcamento_concorrencia}</Linha>}
        {o.criterio_sucesso && <Linha rotulo="Sucesso">{o.criterio_sucesso}</Linha>}
        <Linha rotulo="Criada em">{dataHora(o.criado_em)}</Linha>
      </dl>
      {calculado && <p className="mt-2 text-xs text-muted">Valores calculados das condições comerciais.</p>}
      {o.resultado === "aberta" && (o.etapa_objetivo || o.etapa_descricao) && (
        <div className="mt-3 rounded-[8px] border border-line bg-subtle p-3 text-sm">
          {o.etapa_objetivo && (
            <p>
              <span className="eyebrow mr-2">Objetivo da etapa</span>
              {o.etapa_objetivo}
            </p>
          )}
          {o.etapa_descricao && <p className="mt-1.5 whitespace-pre-line text-muted">{o.etapa_descricao}</p>}
        </div>
      )}
      {o.resultado === "perdida" && (
        <div className="mt-3 rounded-[8px] border border-line bg-subtle p-3 text-sm">
          <p>
            <span className="eyebrow mr-2">Motivo de perda</span>
            {o.motivo_perda ?? "—"}
          </p>
          {o.perda_observacao && <p className="mt-1.5 whitespace-pre-line text-muted">{o.perda_observacao}</p>}
          {o.concorrente && <p className="mt-1 text-muted">Concorrente: {o.concorrente}</p>}
          {o.data_retomada && <p className="mt-1 text-muted">Possível retomada: {data(o.data_retomada)}</p>}
        </div>
      )}
      {campos.length > 0 && (
        <>
          <h4 className="eyebrow mt-4">Campos personalizados</h4>
          <dl className="mt-2 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-sm">
            {campos.map((c) => (
              <Linha key={c.id} rotulo={c.nome}>
                {valorCampo(c, o.campos_custom[c.slug])}
              </Linha>
            ))}
          </dl>
        </>
      )}
    </section>
  );
}

function Recebiveis({ o }: { o: OportunidadeDetalhe }) {
  if (o.recebiveis.length === 0 && o.recebiveis_preparados === 0) return null;
  return (
    <section className="card-surface p-4">
      <h3 className="text-sm font-bold">Recebíveis de origem</h3>
      {o.recebiveis.length > 0 ? (
        <>
          <ul className="mt-2 divide-y divide-line text-sm">
            {o.recebiveis.map((t) => (
              <li key={t.id} className="flex items-center justify-between gap-2 py-2">
                <span className="min-w-0">
                  <span className="block truncate">{t.descricao}</span>
                  <span className="block text-xs text-muted">Vence {data(t.vencimento)}</span>
                </span>
                <span className="shrink-0 text-right">
                  <Dinheiro valor={t.valor_original} />
                  <Etiqueta className="ml-2" tom={t.status === "rascunho" ? "amber" : "neutra"}>
                    {t.status === "rascunho" ? "Rascunho" : t.status}
                  </Etiqueta>
                </span>
              </li>
            ))}
          </ul>
          <Button variant="link" className="px-0" render={<Link href="/financeiro/receber" />}>
            Revisar no Financeiro › A receber
          </Button>
        </>
      ) : (
        <p className="mt-2 text-sm text-muted">
          {o.recebiveis_preparados} recebível(is) preparado(s) para o Financeiro. Valores e situação ficam com quem tem acesso aos títulos.
        </p>
      )}
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ abas
/** Histórico (mais recente primeiro); `tipos` filtra no servidor (ex.: anotações). */
function useHistorico(oportunidadeId: number, tipos?: string) {
  return useQuery({
    queryKey: [CHAVE, "oportunidade", oportunidadeId, "historico", tipos ?? "todos"],
    queryFn: async () => eventosDe(await api.get<Evento[] | Pagina<Evento>>(`/comercial/oportunidades/${oportunidadeId}/historico`, { tipo: tipos })),
  });
}

function ListaEventos({ eventos, vazio }: { eventos: Evento[]; vazio: string }) {
  if (eventos.length === 0) return <p className="text-sm text-muted">{vazio}</p>;
  return (
    <ol className="space-y-2 text-sm">
      {eventos.map((e) => (
        <li key={e.id} className={cn("rounded-[8px] border-l-2 py-1 pl-3", e.tipo === "anotacao" || e.tipo === "nota" ? "border-amber bg-amber/5" : "border-line")}>
          <span className="text-xs text-muted">
            {dataHora(e.quando)} · {ROTULO_EVENTO[e.tipo] ?? e.tipo}
            {e.usuario_nome ? ` · ${e.usuario_nome}` : ""}
          </span>
          <p className="whitespace-pre-line">{e.texto}</p>
        </li>
      ))}
    </ol>
  );
}

function AbaHistorico({ oportunidadeId }: { oportunidadeId: number }) {
  const { data: eventos, isPending } = useHistorico(oportunidadeId);
  const [filtro, setFiltro] = useState("todos");
  const tipos = FILTROS_HISTORICO.find((f) => f.valor === filtro)?.tipos ?? [];
  const lista = (eventos ?? []).filter((e) => tipos.length === 0 || tipos.includes(e.tipo));
  return (
    <>
      <label className="mb-3 flex items-center gap-2 text-sm font-semibold">
        Exibir
        <NativeSelect value={filtro} onChange={(e) => setFiltro(e.target.value)} className="w-56">
          {FILTROS_HISTORICO.map((f) => (
            <option key={f.valor} value={f.valor}>
              {f.rotulo}
            </option>
          ))}
        </NativeSelect>
      </label>
      {isPending ? <Skeleton className="h-24 w-full" /> : <ListaEventos eventos={lista} vazio="Sem eventos neste filtro." />}
    </>
  );
}

function AbaAnotacoes({ oportunidadeId, editar, focar }: { oportunidadeId: number; editar: boolean; focar: boolean }) {
  const invalidar = useInvalidarComercial();
  const { data: eventos, isPending } = useHistorico(oportunidadeId, "anotacao,nota");
  const [texto, setTexto] = useState("");
  const anotar = useMutation({
    mutationFn: async (t: string) => {
      try {
        return await api.post<Evento>(`/comercial/oportunidades/${oportunidadeId}/anotacoes`, { texto: t });
      } catch (e) {
        // servidor sem a rota nova: registra pela rota de notas
        if (e instanceof ApiError && e.status === 404) return api.post<Evento>(`/comercial/oportunidades/${oportunidadeId}/notas`, { texto: t });
        throw e;
      }
    },
    onSuccess: () => {
      setTexto("");
      invalidar();
      notificar("Anotação registrada no histórico");
    },
  });
  const anotacoes = (eventos ?? []).filter((e) => e.tipo === "anotacao" || e.tipo === "nota");
  return (
    <>
      {editar && (
        <form
          className="mb-4 flex flex-col gap-2"
          onSubmit={(ev) => {
            ev.preventDefault();
            if (texto.trim()) anotar.mutate(texto.trim());
          }}
        >
          <Textarea value={texto} onChange={(ev) => setTexto(ev.target.value)} placeholder="Escreva uma anotação" aria-label="Anotação" maxLength={5000} autoFocus={focar} />
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs text-muted">
              <span className="num">{texto.length}</span>/5000
            </span>
            <Button type="submit" size="sm" disabled={!texto.trim() || anotar.isPending}>
              Salvar anotação
            </Button>
          </div>
        </form>
      )}
      {isPending ? <Skeleton className="h-20 w-full" /> : <ListaEventos eventos={anotacoes} vazio="Nenhuma anotação ainda." />}
    </>
  );
}

function AbaAtividades({
  oportunidadeId,
  editar,
  onNova,
  onAbrir,
}: {
  oportunidadeId: number;
  editar: boolean;
  onNova: () => void;
  onAbrir: (a: Atividade) => void;
}) {
  const { data: lista, isPending } = useQuery({
    queryKey: [CHAVE, "atividades", "oportunidade", oportunidadeId],
    queryFn: () => api.get<Atividade[]>("/comercial/atividades", { oportunidade_id: oportunidadeId }),
  });
  // consulta exigida e pendente: o servidor recusa e o roteiro da tarefa abre com a mensagem
  const concluir = useConcluirAtividade();
  return (
    <>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-sm text-muted">Tarefas, ligações, e-mails, WhatsApp e reuniões desta oportunidade.</p>
        {editar && (
          <Button size="sm" onClick={onNova}>
            + Atividade
          </Button>
        )}
      </div>
      {isPending ? (
        <Skeleton className="h-20 w-full" />
      ) : (lista ?? []).length === 0 ? (
        <p className="text-sm text-muted">Nenhuma atividade vinculada. Sem atividade pendente, a oportunidade fica sem próxima ação.</p>
      ) : (
        <ul className="divide-y divide-line rounded-[8px] border border-line">
          {(lista ?? []).map((a) => (
            <li key={a.id} className="flex items-center gap-3 px-3 py-2.5">
              <button type="button" className="min-w-0 flex-1 text-left" onClick={() => onAbrir(a)}>
                <strong className={cn("block truncate text-sm", a.status === "concluida" && "text-muted line-through")}>{a.assunto}</strong>
                <span className={cn("text-xs", a.atrasada ? "text-amber-ink" : "text-muted")}>
                  {rotuloTipoAtividade(a.tipo)} · {data(a.prazo)}
                  {a.hora_inicio ? ` · ${hora(a.hora_inicio)}` : ""} · {a.responsavel_nome}
                </span>
                {temRoteiro(a) && (
                  <span className="block text-xs text-primary">
                    Playbook: {a.playbook_nome ?? "roteiro da etapa"} · v{a.playbook_versao ?? 1}
                    {a.consulta_situacao === "confirmada" ? " · consulta confirmada" : a.exige_consulta ? " · consulta exigida" : ""}
                  </span>
                )}
              </button>
              {a.status === "concluida" ? (
                <Etiqueta tom="green">Concluída</Etiqueta>
              ) : (
                <>
                  {a.atrasada && <Etiqueta tom="amber">Atrasada</Etiqueta>}
                  {editar && (
                    <Button size="sm" variant="outline" onClick={() => concluir.concluir(a)} disabled={concluir.pendente}>
                      <Check /> Concluir
                    </Button>
                  )}
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {concluir.painel}
    </>
  );
}

function AbaPropostas({
  oportunidadeId,
  podeGerar,
  onGerar,
  onAbrir,
}: {
  oportunidadeId: number;
  podeGerar: boolean;
  onGerar: () => void;
  onAbrir: (p: Proposta) => void;
}) {
  const { data: lista, isPending } = useQuery({
    queryKey: [CHAVE, "propostas", "oportunidade", oportunidadeId],
    queryFn: () => api.get<Proposta[]>("/comercial/propostas", { oportunidade_id: oportunidadeId }),
  });
  return (
    <>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-sm text-muted">Versões geradas com os modelos de proposta. Abra para baixar o PDF ou enviar.</p>
        {podeGerar && (
          <Button size="sm" onClick={onGerar}>
            Gerar proposta
          </Button>
        )}
      </div>
      {isPending ? (
        <Skeleton className="h-20 w-full" />
      ) : (lista ?? []).length === 0 ? (
        <p className="text-sm text-muted">Nenhuma proposta ainda. Monte as condições comerciais e gere a primeira.</p>
      ) : (
        <ul className="divide-y divide-line rounded-[8px] border border-line">
          {(lista ?? []).map((p) => (
            <li key={p.id}>
              <button type="button" className="flex w-full items-center gap-3 px-3 py-2.5 text-left hover:bg-subtle" onClick={() => onAbrir(p)}>
                <span className="min-w-0 flex-1">
                  <strong className="block truncate text-sm">
                    {p.titulo} <span className="num text-muted">v{p.versao}</span>
                  </strong>
                  <span className="text-xs text-muted">Validade {data(p.validade)}</span>
                </span>
                <Dinheiro valor={p.total} />
                <Etiqueta tom={tomStatusProposta(p.status)}>{rotuloStatusProposta(p.status)}</Etiqueta>
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-xs text-muted">Registrar “Aceita” não fecha a oportunidade. Use Ganho para revisar o financeiro.</p>
    </>
  );
}
