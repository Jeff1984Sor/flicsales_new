"use client";

/**
 * T01 — Núcleo › Fluxos de trabalho (protótipo v9 `wfPage`): filtro por aplicação, 4 indicadores, abas
 * Meus fluxos · Pendências · Entradas de teste · Histórico. Comandos conforme `orquestracao.fluxos.editar`
 * (Novo fluxo, Configurar, Ativar, Pausar); Abrir solicitação para quem vê.
 * Entradas de teste simulam o que aconteceria (sem gravar), separadas do recebimento real.
 * `?execucao=<id>` abre a solicitação direto (links de outras telas).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, History, Inbox, Workflow } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { BarraFiltros } from "@/components/flic/barra-filtros";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { EmptyState } from "@/components/flic/empty-state";
import { Etiqueta } from "@/components/flic/etiqueta";
import { useAtalhoNovo } from "@/components/flic/eventos";
import { NativeSelect } from "@/components/flic/form";
import { KpiCard, Metricas } from "@/components/flic/kpi-card";
import { PageHeader } from "@/components/flic/page-header";
import { Painel } from "@/components/flic/painel";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data, dataHora } from "@/lib/format";
import type { Proposta, Oportunidade } from "@/lib/tipos-comercial";
import type { Titulo } from "@/lib/tipos-financeiro";
import type {
  AplicacaoFluxo,
  ConfigFluxo,
  ExecucaoResumo,
  Fluxo,
  FluxoIn,
  ListaFluxos,
  ModeloFluxo,
  ModeloInicialFluxo,
  ModuloFluxo,
  SimulacaoIn,
  SimulacaoOut,
} from "@/lib/tipos-fluxos";
import type { Empresa } from "@/lib/tipos-nucleo";
import type { Pagina } from "@/lib/types";
import { cn } from "@/lib/utils";

import { AssistenteFluxo } from "./assistente-fluxo";
import {
  APLICACOES,
  descricaoModelo,
  fluxoNovo,
  MODELOS,
  modulosDe,
  paraEntrada,
  porRamo,
  ramoPadrao,
  quandoFluxo,
  regraTexto,
  responsavelTexto,
  ROTULO_APLICACAO,
  ROTULO_MODULO,
  rotuloModelo,
  SITUACAO_FLUXO,
  situacaoExecucao,
  useApoio,
} from "./comum";
import { ExecucaoFluxo } from "./execucao-fluxo";

type Aba = "Meus fluxos" | "Pendências" | "Entradas de teste" | "Histórico";
const ABAS: Aba[] = ["Meus fluxos", "Pendências", "Entradas de teste", "Histórico"];
type Filtro = "todas" | AplicacaoFluxo;
const POR_PAGINA = 20;

export function TelaFluxos() {
  const { pode } = useAuth();
  const qc = useQueryClient();
  const params = useSearchParams();
  const podeEditar = pode("orquestracao.fluxos.editar");
  const apoio = useApoio();

  const [aba, setAba] = useState<Aba>("Meus fluxos");
  const [filtro, setFiltro] = useState<Filtro>("todas");
  const [modelos, setModelos] = useState(false);
  const [editor, setEditor] = useState<{ id: number | null; dados: FluxoIn } | null>(null);
  const [execucao, setExecucao] = useState<number | null>(() => {
    const p = Number(params.get("execucao"));
    return Number.isInteger(p) && p > 0 ? p : null;
  });
  const [testar, setTestar] = useState<number | null>(null);
  const [pagina, setPagina] = useState(1);

  useAtalhoNovo(() => {
    if (podeEditar) setModelos(true);
  });

  const aplicacao = filtro;
  const lista = useQuery({
    queryKey: ["fluxos", "lista", filtro],
    queryFn: () => api.get<ListaFluxos>("/orquestracao/fluxos", { aplicacao }),
  });
  const pendencias = useQuery({
    queryKey: ["fluxos", "pendencias", filtro],
    queryFn: () => api.get<ExecucaoResumo[]>("/orquestracao/fluxos/pendencias", { aplicacao }),
  });
  const historico = useQuery({
    queryKey: ["fluxos", "historico", filtro, pagina],
    queryFn: () => api.get<Pagina<ExecucaoResumo>>("/orquestracao/fluxos/execucoes", { aplicacao, pagina, por_pagina: POR_PAGINA }),
    enabled: aba === "Histórico",
  });
  const catalogo = useQuery({
    queryKey: ["fluxos", "modelos"],
    queryFn: () => api.get<ModeloInicialFluxo[]>("/orquestracao/fluxos/modelos"),
    enabled: modelos,
    retry: false,
    meta: { silencioso: true },
  });

  const recarregar = () => void qc.invalidateQueries({ queryKey: ["fluxos"] });
  const alternar = useMutation({
    mutationFn: (f: Fluxo) => api.post<Fluxo>(`/orquestracao/fluxos/${f.id}/${f.situacao === "ativo" ? "pausar" : "ativar"}`),
    onSuccess: (f) => {
      notificar(f.situacao === "pausado" ? "Novas entradas não iniciarão este fluxo. As solicitações em andamento continuam disponíveis." : "Fluxo ativo para novas entradas.");
      recarregar();
    },
  });

  const fluxos = lista.data?.itens ?? [];
  const podeCriar = podeEditar && (!lista.data || Object.values(lista.data.pode_criar).some(Boolean));
  const ind = lista.data?.indicadores;
  const pend = pendencias.data ?? [];

  const colunasPend: Coluna<ExecucaoResumo>[] = [
    {
      id: "sol",
      titulo: "Solicitação",
      celula: (r) => (
        <>
          <strong>{r.fluxo_nome}</strong>
          <p className="text-muted">#{r.id}</p>
        </>
      ),
    },
    { id: "reg", titulo: "Registro de origem", celula: (r) => r.objeto_rotulo },
    { id: "mod", titulo: "Módulo", celula: (r) => ROTULO_MODULO[r.modulo] },
    { id: "resp", titulo: "Responsável atual", celula: (r) => r.responsavel_atual_nome ?? "Não atribuído" },
    { id: "prazo", titulo: "Prazo", celula: (r) => <span className="num">{data(r.prazo)}</span> },
    {
      id: "sit",
      titulo: "Situação",
      celula: (r) => {
        const s = situacaoExecucao(r.situacao);
        return <Etiqueta tom={s.tom}>{s.rotulo}</Etiqueta>;
      },
    },
    {
      id: "acao",
      titulo: "Ação",
      celula: (r) => (
        <Button size="sm" variant="outline" onClick={() => setExecucao(r.id)}>
          Abrir solicitação
        </Button>
      ),
    },
  ];

  const colunasHist: Coluna<ExecucaoResumo>[] = [
    {
      id: "exe",
      titulo: "Execução",
      celula: (r) => (
        <>
          <strong>{r.fluxo_nome}</strong>
          <p className="text-muted">
            #{r.id} · versão {r.fluxo_versao}
          </p>
        </>
      ),
    },
    {
      id: "orig",
      titulo: "Origem",
      celula: (r) => (
        <>
          {r.objeto_rotulo}
          <p className="text-muted">{ROTULO_MODULO[r.modulo]}</p>
        </>
      ),
    },
    { id: "resp", titulo: "Responsável", celula: (r) => r.responsavel_atual_nome ?? "Não atribuído" },
    {
      id: "res",
      titulo: "Resultado",
      celula: (r) => {
        const s = situacaoExecucao(r.situacao);
        return <Etiqueta tom={s.tom}>{s.rotulo}</Etiqueta>;
      },
    },
    {
      id: "datas",
      titulo: "Datas",
      celula: (r) => (
        <span className="num text-[11px]">
          {dataHora(r.criado_em)}
          {r.concluida_em && <span className="block text-muted">fim {dataHora(r.concluida_em)}</span>}
        </span>
      ),
    },
    {
      id: "acao",
      titulo: "Ação",
      celula: (r) => (
        <Button size="sm" variant="outline" onClick={() => setExecucao(r.id)}>
          Ver histórico
        </Button>
      ),
    },
  ];

  const escolherModelo = (dados: FluxoIn) => {
    setModelos(false);
    setEditor({ id: null, dados });
  };

  return (
    <>
      <PageHeader
        titulo="Fluxos de Trabalho"
        descricao="Crie fluxos para o Comercial, para o Financeiro ou gerais, aplicáveis aos dois módulos."
        acao={podeCriar ? <Button onClick={() => setModelos(true)}>Novo fluxo</Button> : undefined}
      />

      <Painel className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <span className="eyebrow">CRIAÇÃO GUIADA</span>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed">
            Escolha onde aplicar, selecione um modelo e indique quem assume. Um fluxo geral organiza ações nos dois módulos, com responsáveis próprios em
            cada área.
          </p>
        </div>
        {podeEditar && (
          <Button variant="outline" onClick={() => setModelos(true)}>
            Conhecer os modelos
          </Button>
        )}
      </Painel>

      <BarraFiltros
        className="mb-0"
        chips={{
          opcoes: [{ valor: "todas", rotulo: "Todas" }, ...APLICACOES.map((a) => ({ valor: a, rotulo: a === "geral" ? "Geral" : ROTULO_MODULO[a] }))],
          valor: filtro,
          onChange: (v) => {
            setFiltro(v as Filtro);
            setPagina(1);
          },
        }}
      />

      <Metricas>
        <KpiCard rotulo="Fluxos ativos" valor={ind?.fluxos_ativos ?? 0} detalhe="Regras para novas entradas" carregando={lista.isPending} />
        <KpiCard
          rotulo="Pendências humanas"
          valor={ind?.pendencias_humanas ?? 0}
          detalhe="Revisões, aprovações e correções"
          tom={(ind?.pendencias_humanas ?? 0) > 0 ? "atencao" : "padrao"}
          carregando={lista.isPending}
        />
        <KpiCard rotulo="Registros distribuídos" valor={ind?.registros_distribuidos ?? 0} detalhe="Leads e cobranças atribuídos" carregando={lista.isPending} />
        <KpiCard rotulo="Tarefas geradas" valor={ind?.tarefas_geradas ?? 0} detalhe="Disponíveis nas atividades de cada módulo" carregando={lista.isPending} />
      </Metricas>

      <div className="mb-[22px] flex flex-wrap gap-1.5 border-b border-line" role="tablist">
        {ABAS.map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={aba === t}
            onClick={() => setAba(t)}
            className={cn("-mb-px border-b-2 px-3 py-2 text-sm font-medium transition-colors", aba === t ? "border-primary text-primary" : "border-transparent text-muted hover:text-ink")}
          >
            {t}
            {t === "Pendências" && pend.length > 0 ? ` (${pend.length})` : ""}
          </button>
        ))}
      </div>

      {aba === "Meus fluxos" &&
        (fluxos.length === 0 && !lista.isPending ? (
          <div className="card-surface">
            <EmptyState
              icone={Workflow}
              titulo="Crie o primeiro fluxo para esta aplicação."
              descricao="Revisão, aprovação, distribuição ou tarefa: comece por um modelo."
              acao={podeCriar ? <Button onClick={() => setModelos(true)}>Novo fluxo</Button> : undefined}
            />
          </div>
        ) : (
          <div className="grid gap-[18px] md:grid-cols-2 min-[1300px]:grid-cols-3">
            {fluxos.map((f) => {
              const s = SITUACAO_FLUXO[f.situacao];
              return (
                <section key={f.id} className="card-surface flex flex-col p-[22px]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="eyebrow">{rotuloModelo(f.modelo, f.aplicacao)}</span>
                    <Etiqueta tom={s.tom}>{s.rotulo}</Etiqueta>
                  </div>
                  <h2 className="mt-3 text-[17px] font-bold">{f.nome}</h2>
                  <div className="mt-1.5">
                    <Etiqueta tom="azul">{ROTULO_APLICACAO[f.aplicacao]}</Etiqueta>
                  </div>
                  <p className="mt-2 text-sm text-muted">{descricaoModelo(f.modelo, f.aplicacao)}</p>
                  <div className="mt-3 grid gap-2 rounded-[9px] bg-subtle p-3 text-sm">
                    <div>
                      <small className="eyebrow">QUANDO</small>
                      <b className="block">{f.frase.quando || quandoFluxo(f)}</b>
                    </div>
                    <div>
                      <small className="eyebrow">REGRA</small>
                      <b className="block">{f.frase.regra || porRamo(f, (m, r) => regraTexto(f.modelo, m, r, apoio))}</b>
                    </div>
                    <div>
                      <small className="eyebrow">RESPONSÁVEL</small>
                      <b className="block">{f.frase.responsavel || porRamo(f, (_m, r) => responsavelTexto(f.modelo, r, apoio))}</b>
                    </div>
                  </div>
                  <p className="mt-3 text-sm">{f.frase.resumo}</p>
                  <p className="mt-3 text-xs text-muted">
                    {f.pendencias} {f.pendencias === 1 ? "pendência" : "pendências"} · versão {f.versao}
                    {f.autor_nome ? ` · ${f.autor_nome}` : ""}
                  </p>
                  <div className="mt-auto flex flex-wrap gap-2 pt-4">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setTestar(f.id);
                        setAba("Entradas de teste");
                      }}
                    >
                      Testar entrada
                    </Button>
                    {podeEditar && f.pode_configurar && (
                      <>
                        <Button variant="outline" size="sm" onClick={() => setEditor({ id: f.id, dados: paraEntrada(f) })}>
                          Configurar
                        </Button>
                        <Button variant="outline" size="sm" disabled={alternar.isPending} onClick={() => alternar.mutate(f)}>
                          {f.situacao === "ativo" ? "Pausar" : "Ativar"}
                        </Button>
                      </>
                    )}
                  </div>
                </section>
              );
            })}
          </div>
        ))}

      {aba === "Pendências" && (
        <Painel titulo="Trabalho aguardando uma pessoa" semPadding>
          <DataTable
            semCartao
            className="px-2 md:px-4"
            colunas={colunasPend}
            linhas={pend}
            chave={(r) => r.id}
            onLinha={(r) => setExecucao(r.id)}
            carregando={pendencias.isPending}
            vazio={{ icone: Inbox, titulo: "As revisões e aprovações foram tratadas." }}
          />
        </Painel>
      )}

      {aba === "Entradas de teste" && <EntradasTeste fluxos={fluxos.filter((f) => f.pode_configurar)} inicial={testar} />}

      {aba === "Histórico" && (
        <>
          <BarraFiltros
            exportar={{
              nome: "fluxos-historico",
              linhas: historico.data?.itens ?? [],
              colunas: [
                { titulo: "Execução", valor: (r) => `#${r.id}` },
                { titulo: "Fluxo", valor: (r) => r.fluxo_nome },
                { titulo: "Versão", valor: (r) => String(r.fluxo_versao) },
                { titulo: "Módulo", valor: (r) => ROTULO_MODULO[r.modulo] },
                { titulo: "Origem", valor: (r) => r.objeto_rotulo },
                { titulo: "Responsável", valor: (r) => r.responsavel_atual_nome ?? "" },
                { titulo: "Resultado", valor: (r) => situacaoExecucao(r.situacao).rotulo },
                { titulo: "Início", valor: (r) => dataHora(r.criado_em) },
                { titulo: "Conclusão", valor: (r) => (r.concluida_em ? dataHora(r.concluida_em) : "") },
              ],
            }}
          />
          <Painel titulo="Execuções e resultados" semPadding>
            <DataTable
              semCartao
              className="px-2 md:px-4"
              colunas={colunasHist}
              linhas={historico.data?.itens}
              chave={(r) => r.id}
              onLinha={(r) => setExecucao(r.id)}
              carregando={historico.isPending}
              vazio={{ icone: History, titulo: "Nenhuma entrada processada." }}
              paginacao={historico.data ? { pagina, porPagina: POR_PAGINA, total: historico.data.total, onChange: setPagina } : undefined}
            />
          </Painel>
        </>
      )}

      <Drawer aberto={modelos} onFechar={() => setModelos(false)} eyebrow="FLUXOS DE TRABALHO" titulo="Criar fluxo de trabalho" descricao="Comece com um modelo. Os passos e responsáveis podem ser ajustados antes de ativar.">
        <div className="grid gap-3 sm:grid-cols-2">
          {(catalogo.data && catalogo.data.length > 0
            ? catalogo.data.map((m) => ({ chave: m.modelo, rotulo: m.rotulo, area: m.aplicacao_sugerida, descricao: m.descricao, dados: doCatalogo(m) }))
            : MODELOS.map((m: ModeloFluxo) => {
                const area: AplicacaoFluxo = m === "aprovacao" || m === "distribuicao" ? "comercial" : "geral";
                return { chave: m, rotulo: rotuloModelo(m, area), area, descricao: descricaoModelo(m, area), dados: fluxoNovo(m, area) };
              })
          ).map((m) => (
            <button
              key={m.chave}
              type="button"
              onClick={() => escolherModelo(m.dados)}
              className="card-surface card-hover flex flex-col items-start gap-1.5 p-4 text-left"
            >
              <span className="eyebrow">{ROTULO_APLICACAO[m.area]}</span>
              <b>{m.rotulo}</b>
              <span className="text-sm text-muted">{m.descricao}</span>
              <em className="mt-1 text-xs font-semibold text-primary not-italic">Usar modelo</em>
            </button>
          ))}
        </div>
        <p className="mt-4 text-xs text-muted">
          A aprovação atende propostas no Comercial e pagamentos no Financeiro. A distribuição atende leads no Comercial e cobranças no Financeiro.
        </p>
      </Drawer>

      {editor && (
        <AssistenteFluxo
          key={editor.id ?? `novo-${editor.dados.modelo}-${editor.dados.aplicacao}`}
          inicial={editor}
          apoio={apoio}
          podeCriar={lista.data?.pode_criar}
          onFechar={() => setEditor(null)}
          onTrocarModelo={
            editor.id == null
              ? () => {
                  setEditor(null);
                  setModelos(true);
                }
              : undefined
          }
          onSalvo={() => {
            setEditor(null);
            setAba("Meus fluxos");
            recarregar();
          }}
        />
      )}

      <ExecucaoFluxo id={execucao} onFechar={() => setExecucao(null)} />
    </>
  );
}

/** Modelo do catálogo → fluxo novo na aplicação sugerida, com o exemplo de cada área sobre o ramo padrão. */
function doCatalogo(m: ModeloInicialFluxo): FluxoIn {
  const base = fluxoNovo(m.modelo, m.aplicacao_sugerida);
  const config: ConfigFluxo = {};
  for (const mod of modulosDe(m.aplicacao_sugerida)) {
    const padrao = ramoPadrao(m.modelo, mod);
    const ex = m.areas[mod]?.exemplo ?? {};
    config[mod] = { ...padrao, ...ex, regra: { ...padrao.regra, ...(ex.regra ?? {}) }, tarefa: ex.tarefa ?? padrao.tarefa, prazo_dias: ex.prazo_dias ?? padrao.prazo_dias };
  }
  return { ...base, nome: m.nome_sugerido || base.nome, config };
}

// ------------------------------------------------------------------ Entradas de teste (simulação, sem gravar)

type ObjetoTipo = "empresa" | "proposta" | "oportunidade" | "titulo_pagar" | "titulo_receber";

function tipoDoObjeto(modelo: ModeloFluxo, modulo: ModuloFluxo): ObjetoTipo {
  if (modelo === "revisao") return "empresa";
  if (modulo === "financeiro") return modelo === "aprovacao" ? "titulo_pagar" : "titulo_receber";
  return modelo === "aprovacao" ? "proposta" : "oportunidade";
}

const ROTULO_OBJETO: Record<ObjetoTipo, string> = {
  empresa: "Empresa (cadastro salvo)",
  proposta: "Proposta encaminhada para aprovação",
  oportunidade: "Oportunidade",
  titulo_pagar: "Título a pagar",
  titulo_receber: "Título a receber",
};

interface OpcaoObjeto {
  id: number;
  rotulo: string;
}

async function buscarObjetos(tipo: ObjetoTipo, q: string): Promise<OpcaoObjeto[]> {
  const termo = q.trim() || undefined;
  if (tipo === "empresa") {
    const r = await api.get<Pagina<Empresa>>("/nucleo/empresas", { q: termo, por_pagina: 20 });
    return r.itens.map((e) => ({ id: e.id, rotulo: e.nome }));
  }
  if (tipo === "proposta") {
    const r = await api.get<Proposta[]>("/comercial/propostas", { q: termo });
    return r.slice(0, 30).map((p) => ({ id: p.id, rotulo: `${p.empresa_nome ?? "—"} · ${p.titulo} · versão ${p.versao}` }));
  }
  if (tipo === "oportunidade") {
    const r = await api.get<Oportunidade[]>("/comercial/oportunidades", { q: termo });
    return r.slice(0, 30).map((o) => ({ id: o.id, rotulo: `${o.empresa_nome ?? "—"} · ${o.titulo}` }));
  }
  const r = await api.get<Pagina<Titulo>>("/financeiro/titulos", { direcao: tipo === "titulo_pagar" ? "pagar" : "receber", q: termo, por_pagina: 30 });
  return r.itens.map((t) => ({ id: t.id, rotulo: `${t.empresa_nome} · ${t.descricao} · venc. ${data(t.vencimento)}` }));
}

function EntradasTeste({ fluxos, inicial }: { fluxos: Fluxo[]; inicial: number | null }) {
  const [fluxoId, setFluxoId] = useState<number | null>(inicial ?? fluxos[0]?.id ?? null);
  const fluxo = fluxos.find((f) => f.id === fluxoId) ?? null;
  const modulos = fluxo ? modulosDe(fluxo.aplicacao) : [];
  const [moduloEscolhido, setModulo] = useState<ModuloFluxo | null>(null);
  const modulo = moduloEscolhido && modulos.includes(moduloEscolhido) ? moduloEscolhido : (modulos[0] ?? null);
  const tipo = fluxo && modulo ? tipoDoObjeto(fluxo.modelo, modulo) : null;
  const [busca, setBusca] = useState("");
  const [objetoId, setObjetoId] = useState<number | null>(null);

  const objetos = useQuery({
    queryKey: ["fluxos", "teste", "objetos", tipo, busca],
    queryFn: () => buscarObjetos(tipo!, busca),
    enabled: tipo != null,
    meta: { silencioso: true },
  });

  const simular = useMutation({
    mutationFn: (corpo: SimulacaoIn) => api.post<SimulacaoOut>("/orquestracao/fluxos/simular", corpo),
  });

  const r = simular.data;
  return (
    <Painel titulo="Entradas de teste" acao={<Etiqueta tom="azul">Simulação · nada é gravado</Etiqueta>}>
      <p className="text-sm text-muted">
        Dados para homologação: escolha um fluxo e um registro para ver quem receberia o trabalho, a tarefa, o prazo e o playbook indicado. A simulação fica
        separada do recebimento real de leads e dos eventos financeiros e não cria execução, tarefa nem distribuição.
      </p>
      {fluxos.length === 0 ? (
        <EmptyState icone={FlaskConical} titulo="Nenhum fluxo para testar." descricao="Testar uma entrada exige poder configurar o fluxo da área." />
      ) : (
        <div className="mt-4 grid gap-6 lg:grid-cols-2">
          <div>
            <CampoDrawer rotulo="Fluxo">
              <NativeSelect
                value={fluxoId ?? ""}
                onChange={(e) => {
                  setFluxoId(e.target.value ? Number(e.target.value) : null);
                  setObjetoId(null);
                  simular.reset();
                }}
              >
                {fluxos.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.nome} · {SITUACAO_FLUXO[f.situacao].rotulo}
                  </option>
                ))}
              </NativeSelect>
            </CampoDrawer>
            {modulos.length > 1 && (
              <CampoDrawer rotulo="Testar no módulo">
                <NativeSelect
                  value={modulo ?? ""}
                  onChange={(e) => {
                    setModulo(e.target.value as ModuloFluxo);
                    setObjetoId(null);
                    simular.reset();
                  }}
                >
                  {modulos.map((m) => (
                    <option key={m} value={m}>
                      {ROTULO_MODULO[m]}
                    </option>
                  ))}
                </NativeSelect>
              </CampoDrawer>
            )}
            {tipo && (
              <>
                <CampoDrawer rotulo={`Buscar ${ROTULO_OBJETO[tipo].toLowerCase()}`}>
                  <Input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Nome, empresa ou descrição" />
                </CampoDrawer>
                <CampoDrawer rotulo="Registro de entrada" obrigatorio>
                  <NativeSelect value={objetoId ?? ""} onChange={(e) => setObjetoId(e.target.value ? Number(e.target.value) : null)}>
                    <option value="">{objetos.isPending ? "Carregando…" : "Escolha"}</option>
                    {(objetos.data ?? []).map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.rotulo}
                      </option>
                    ))}
                  </NativeSelect>
                </CampoDrawer>
              </>
            )}
            <Button
              className="mt-5"
              disabled={!fluxo || !modulo || objetoId == null || simular.isPending}
              onClick={() => fluxo && modulo && objetoId != null && simular.mutate({ fluxo_id: fluxo.id, modulo, objeto_id: objetoId })}
            >
              Simular entrada
            </Button>
            {fluxo && fluxo.situacao !== "ativo" && <p className="mt-2 text-xs text-muted">Este fluxo não está ativo: entradas reais não o iniciariam agora.</p>}
          </div>
          <div>
            {!r ? (
              <div className="rounded-[9px] border border-dashed border-line p-5 text-sm text-muted">O resultado da simulação aparece aqui.</div>
            ) : (
              <div className={cn("rounded-[9px] border p-5 text-sm", r.atende ? "border-accent/40 bg-accent/5" : "border-amber/40 bg-amber/10")}>
                <h3 className="font-bold">{r.atende ? "A entrada atende à regra" : "A entrada não atende à regra"}</h3>
                <p className="mt-1 text-muted">
                  {r.evento_rotulo} · {r.objeto_rotulo}
                </p>
                {r.regra && <p className="mt-2">Regra: {r.regra}</p>}
                {r.motivo && <p className="mt-1">{r.motivo}</p>}
                {r.atende && (
                  <dl className="mt-3 grid grid-cols-[minmax(110px,36%)_1fr] gap-x-3 gap-y-2">
                    <dt className="text-muted">Situação inicial</dt>
                    <dd>{r.situacao_rotulo ?? "—"}</dd>
                    <dt className="text-muted">Quem receberia</dt>
                    <dd className="font-semibold">{r.responsavel_nome ?? "Sem responsável elegível"}</dd>
                    <dt className="text-muted">Tarefa</dt>
                    <dd>{r.tarefa ?? "—"}</dd>
                    <dt className="text-muted">Prazo</dt>
                    <dd className="num">{data(r.prazo)}</dd>
                    {modulo === "comercial" && (
                      <>
                        <dt className="text-muted">Playbook</dt>
                        <dd>
                          {r.playbook ? `${r.playbook.nome} · versão ${r.playbook.versao}` : "Sem playbook"}
                          {r.exige_consulta ? " · exige confirmação de consulta" : ""}
                          {r.playbook_observacao && <span className="block text-xs text-muted">{r.playbook_observacao}</span>}
                        </dd>
                      </>
                    )}
                  </dl>
                )}
                <p className="mt-3 text-xs text-muted">{r.calendario}.</p>
                <p className="mt-1 text-xs text-muted">{r.observacao}</p>
              </div>
            )}
          </div>
        </div>
      )}
    </Painel>
  );
}
