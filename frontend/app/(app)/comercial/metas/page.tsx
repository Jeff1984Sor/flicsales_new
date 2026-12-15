"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { ChartLine, Loader2, Target } from "lucide-react";
import { useState } from "react";

import { lerForm, numeroOuNulo, pct, useEquipesOpcoes, useInvalidarComercial, useOpcoes, useUsuarios } from "@/components/comercial/dados";
import { Anexos } from "@/components/flic/anexos";
import { BarraFiltros } from "@/components/flic/barra-filtros";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Dinheiro } from "@/components/flic/dinheiro";
import { CampoDrawer, Drawer, LinhaCampos } from "@/components/flic/drawer";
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
import { data, numero } from "@/lib/format";
import {
  type Forecast,
  INDICADORES_META,
  type IndicadorMeta,
  type Meta,
  type MetaDetalhe,
  type OportunidadeForecast,
  rotuloFrequencia,
  UNIDADES_META,
  type UnidadeMeta,
} from "@/lib/tipos-comercial";

const unidadeDoIndicador = (i: string): UnidadeMeta => INDICADORES_META.find((x) => x.valor === i)?.unidade ?? "numero";
const unidadeDe = (m: Meta): UnidadeMeta => m.unidade ?? unidadeDoIndicador(m.indicador);
const rotuloIndicador = (i: string) => INDICADORES_META.find((x) => x.valor === i)?.rotulo ?? i;
const LEGADO = "legado";
const equipeDe = (m: Meta) => m.equipe_nome ?? m.equipe;
const valorMeta = (u: UnidadeMeta, v: string) =>
  u === "moeda" ? <Dinheiro valor={v} /> : u === "percentual" ? <span className="num">{pct(v)}</span> : <span className="num">{numero(v)}</span>;

const COLUNAS_FORECAST: Coluna<OportunidadeForecast>[] = [
  { id: "op", titulo: "Oportunidade", celula: (o) => <strong>{o.titulo}</strong> },
  { id: "emp", titulo: "Empresa", celula: (o) => o.empresa_nome ?? "—" },
  {
    id: "prev",
    titulo: "Previsão de fechamento",
    celula: (o) => (o.previsao_fechamento ? data(o.previsao_fechamento) : <span className="text-amber-ink">Sem previsão</span>),
  },
  {
    id: "rec",
    titulo: "Valor recorrente",
    alinhar: "direita",
    celula: (o) => (
      <>
        <Dinheiro valor={o.valor_recorrente} />
        {o.frequencia && <p className="text-[11px] text-muted">{rotuloFrequencia(o.frequencia)}</p>}
      </>
    ),
  },
  { id: "contrato", titulo: "Valor do contrato", alinhar: "direita", celula: (o) => <Dinheiro valor={o.valor_contrato} /> },
  { id: "resp", titulo: "Responsável", celula: (o) => o.responsavel_nome ?? "—" },
];

export default function MetasPage() {
  const { pode } = useAuth();
  const editar = pode("comercial.metas.editar");
  const [q, setQ] = useState("");
  const [form, setForm] = useState<{ aberto: boolean; meta: Meta | null }>({ aberto: false, meta: null });
  const [composicao, setComposicao] = useState<Meta | null>(null);
  useAtalhoNovo(() => editar && setForm({ aberto: true, meta: null }));

  const { data: metas, isPending } = useQuery({ queryKey: ["comercial", "metas"], queryFn: () => api.get<Meta[]>("/comercial/metas") });
  const { data: fc, isPending: carregandoFc } = useQuery({ queryKey: ["comercial", "forecast"], queryFn: () => api.get<Forecast>("/comercial/forecast") });

  const filtradas = (metas ?? []).filter((m) => `${m.nome} ${m.responsavel_nome ?? ""} ${equipeDe(m) ?? ""}`.toLowerCase().includes(q.toLowerCase()));

  const colunas: Coluna<Meta>[] = [
    {
      id: "nome",
      titulo: "Nome da meta",
      celula: (m) => (
        <>
          <strong>{m.nome}</strong>
          <p className="text-muted">{rotuloIndicador(m.indicador)}</p>
        </>
      ),
    },
    { id: "resp", titulo: "Pessoa / equipe", celula: (m) => (m.responsavel_tipo === "equipe" ? equipeDe(m) : m.responsavel_nome) ?? "—" },
    { id: "periodo", titulo: "Período", celula: (m) => `${data(m.inicio)} – ${data(m.fim)}` },
    { id: "alvo", titulo: "Meta", alinhar: "direita", celula: (m) => valorMeta(unidadeDe(m), m.alvo) },
    {
      id: "ops",
      titulo: "Oportunidade",
      alinhar: "direita",
      celula: (m) => <Contagem valor={m.oportunidades_qtd} onClick={() => setComposicao(m)} rotulo={`Oportunidades da meta ${m.nome}`} />,
    },
    {
      id: "emp",
      titulo: "Empresa",
      alinhar: "direita",
      celula: (m) => <Contagem valor={m.empresas_qtd} onClick={() => setComposicao(m)} rotulo={`Empresas da meta ${m.nome}`} />,
    },
    {
      id: "apuracao",
      titulo: "Realizado",
      celula: (m) => {
        const p = Math.min(100, Math.max(0, Number(m.percentual ?? 0)));
        return (
          <div className="min-w-[160px]" title={`Fórmula: ${m.formula}`}>
            <div className="flex justify-between gap-2">
              {valorMeta(unidadeDe(m), m.realizado)}
              <span className="num text-muted">{pct(m.percentual)}</span>
            </div>
            <div className="mt-1.5 h-1.5 rounded-full bg-subtle">
              <div className="h-1.5 rounded-full bg-primary" style={{ width: `${p}%` }} />
            </div>
            <p className="mt-1 text-[10px] text-muted">{m.formula}</p>
          </div>
        );
      },
    },
  ];

  return (
    <>
      <PageHeader
        titulo="Metas e forecast"
        descricao="Metas por período e pessoa, com apuração verificável e projeção por parâmetros."
        acao={editar ? <Button onClick={() => setForm({ aberto: true, meta: null })}>+ Novo registro</Button> : undefined}
      />
      <BarraFiltros
        busca={{ valor: q, onChange: setQ, placeholder: "Filtrar registros desta tela" }}
        exportar={{
          nome: "metas",
          linhas: filtradas,
          colunas: [
            { titulo: "Meta", valor: (m: Meta) => m.nome },
            { titulo: "Indicador", valor: (m: Meta) => rotuloIndicador(m.indicador) },
            { titulo: "Responsável", valor: (m: Meta) => (m.responsavel_tipo === "equipe" ? equipeDe(m) : m.responsavel_nome) ?? "" },
            { titulo: "Início", valor: (m: Meta) => data(m.inicio) },
            { titulo: "Fim", valor: (m: Meta) => data(m.fim) },
            { titulo: "Alvo", valor: (m: Meta) => m.alvo },
            { titulo: "Realizado", valor: (m: Meta) => m.realizado },
          ],
        }}
      />
      <DataTable
        colunas={colunas}
        linhas={filtradas}
        chave={(m) => m.id}
        onLinha={editar ? (m) => setForm({ aberto: true, meta: m }) : undefined}
        carregando={isPending}
        vazio={{ icone: Target, titulo: "Nenhuma meta cadastrada.", descricao: "Use “Novo registro” para começar." }}
      />

      <Painel titulo="Forecast comercial">
        <Metricas>
          <KpiCard rotulo="Pipeline aberto" valor={<Dinheiro valor={fc?.pipeline_aberto} />} detalhe="Exclui ganhos e perdas" formula={fc?.formulas.pipeline_aberto} carregando={carregandoFc} />
          <KpiCard rotulo="Valor ponderado" valor={<Dinheiro valor={fc?.ponderado} />} detalhe="Valor × probabilidade da etapa" formula={fc?.formulas.ponderado} carregando={carregandoFc} />
          <KpiCard rotulo="MRR potencial" valor={<Dinheiro valor={fc?.mrr_potencial} />} detalhe="Já incluído no valor do contrato" formula={fc?.formulas.mrr_potencial} carregando={carregandoFc} />
          <KpiCard rotulo="Sem previsão" valor={fc?.sem_previsao ?? 0} detalhe="Datas de fechamento ausentes" formula={fc?.formulas.sem_previsao} carregando={carregandoFc} tom={fc && fc.sem_previsao > 0 ? "atencao" : "padrao"} />
        </Metricas>
        <DataTable
          semCartao
          colunas={COLUNAS_FORECAST}
          linhas={fc?.oportunidades ?? (fc ? [] : undefined)}
          chave={(o) => o.id}
          carregando={carregandoFc}
          vazio={{ icone: ChartLine, titulo: "Nenhuma oportunidade aberta.", descricao: "As abertas aparecem aqui, pela previsão de fechamento." }}
        />
      </Painel>

      <ComposicaoDrawer meta={composicao} onFechar={() => setComposicao(null)} />
      <MetaForm aberto={form.aberto} meta={form.meta} onFechar={() => setForm({ aberto: false, meta: null })} />
    </>
  );
}

function Contagem({ valor, onClick, rotulo }: { valor: number | undefined; onClick: () => void; rotulo: string }) {
  if (valor == null) return <span className="text-muted">—</span>;
  return (
    <button
      type="button"
      aria-label={rotulo}
      className="num text-primary hover:underline"
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
    >
      {numero(valor)}
    </button>
  );
}

/** Oportunidades e empresas que compuseram o realizado da meta. */
function ComposicaoDrawer({ meta, onFechar }: { meta: Meta | null; onFechar: () => void }) {
  const { data: c, isPending } = useQuery({
    queryKey: ["comercial", "metas", meta?.id, "detalhe"],
    queryFn: () => api.get<MetaDetalhe>(`/comercial/metas/${meta?.id}`),
    enabled: meta != null,
    meta: { silencioso: true },
  });
  return (
    <Drawer
      aberto={!!meta}
      onFechar={onFechar}
      rotulo="META / REALIZADO"
      titulo={meta?.nome}
      descricao={meta ? `${rotuloIndicador(meta.indicador)} · ${data(meta.inicio)} – ${data(meta.fim)}` : undefined}
    >
      {isPending ? (
        <p className="text-sm text-muted">Carregando…</p>
      ) : !c ? (
        <p className="text-sm text-muted">Composição indisponível no momento.</p>
      ) : (
        <>
          <h3 className="text-sm font-bold">Oportunidades ({c.oportunidades.length})</h3>
          {c.oportunidades.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Nenhuma oportunidade compôs o realizado.</p>
          ) : (
            <ul className="mt-2 divide-y divide-line rounded-[8px] border border-line text-sm">
              {c.oportunidades.map((o) => (
                <li key={o.id} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0">
                    <strong className="block truncate">{o.titulo}</strong>
                    <span className="text-xs text-muted">
                      {o.empresa_nome ?? "Sem empresa"}
                      {o.responsavel_nome ? ` · ${o.responsavel_nome}` : ""}
                      {o.data ? ` · ${data(o.data)}` : ""}
                    </span>
                  </span>
                  <span className="shrink-0 text-right">
                    <Dinheiro valor={o.valor_unico} />
                    {Number(o.valor_recorrente_mensal) > 0 && (
                      <span className="block text-[11px] text-muted">
                        + <Dinheiro valor={o.valor_recorrente_mensal} /> /mês
                      </span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <h3 className="mt-5 text-sm font-bold">Empresas ({c.empresas.length})</h3>
          {c.empresas.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Nenhuma empresa.</p>
          ) : (
            <ul className="mt-2 flex flex-wrap gap-1.5">
              {c.empresas.map((e) => (
                <li key={e.id} className="rounded-[7px] border border-line px-2.5 py-1 text-sm">
                  {e.nome}
                </li>
              ))}
            </ul>
          )}
          <Anexos objeto="meta" id={meta?.id} className="mt-6" />
          {meta && <p className="mt-5 text-xs text-muted">Fórmula: {meta.formula}</p>}
        </>
      )}
    </Drawer>
  );
}

function MetaForm({ aberto, meta, onFechar }: { aberto: boolean; meta: Meta | null; onFechar: () => void }) {
  return (
    <Drawer aberto={aberto} onFechar={onFechar} titulo={meta ? "Editar · Metas e forecast" : "Novo registro · Metas e forecast"}>
      {aberto && <MetaCorpo key={meta?.id ?? "nova"} meta={meta} onFechar={onFechar} />}
      <Anexos objeto="meta" id={meta?.id} className="mt-6" />
    </Drawer>
  );
}

function MetaCorpo({ meta, onFechar }: { meta: Meta | null; onFechar: () => void }) {
  const { data: usuarios } = useUsuarios();
  const { data: opcoes } = useOpcoes();
  const { data: equipes } = useEquipesOpcoes();
  const invalidar = useInvalidarComercial();
  // meta antiga com equipe em texto (sem cadastro): continua aceita até trocar para uma equipe cadastrada
  const legado = !!meta && meta.responsavel_tipo === "equipe" && meta.equipe_id == null && !!meta.equipe;
  const [tipo, setTipo] = useState<"pessoa" | "equipe">(meta?.responsavel_tipo ?? "pessoa");
  const [indicador, setIndicador] = useState<IndicadorMeta>(meta?.indicador ?? "receita_unica_ganha");
  const unidade = unidadeDoIndicador(indicador);
  const salvar = useMutation({
    mutationFn: (corpo: Record<string, unknown>) => (meta ? api.patch<Meta>(`/comercial/metas/${meta.id}`, corpo) : api.post<Meta>("/comercial/metas", corpo)),
    onSuccess: () => {
      invalidar();
      notificar("Meta salva");
      onFechar();
    },
  });

  function enviar(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = lerForm(e.currentTarget);
    if (f.fim < f.inicio) {
      notificar("A data final deve ser igual ou posterior ao início");
      return;
    }
    if (unidade === "percentual" && Number(f.alvo) > 100) {
      notificar("Meta em percentual vai até 100%.");
      return;
    }
    salvar.mutate({
      nome: f.nome.trim(),
      responsavel_tipo: tipo,
      responsavel_id: tipo === "pessoa" ? numeroOuNulo(f.responsavel_id) : null,
      ...(tipo === "equipe"
        ? f.equipe_id === LEGADO
          ? { equipe: meta?.equipe ?? null }
          : { equipe_id: numeroOuNulo(f.equipe_id), equipe: null }
        : { equipe_id: null, equipe: null }),
      inicio: f.inicio,
      fim: f.fim,
      indicador,
      unidade,
      alvo: f.alvo,
      funil_id: numeroOuNulo(f.funil_id),
    });
  }

  return (
    <form id="form-meta" onSubmit={enviar}>
      <CampoDrawer rotulo="Nome da meta" obrigatorio>
        <Input name="nome" required defaultValue={meta?.nome ?? ""} maxLength={150} />
      </CampoDrawer>
      <CampoDrawer rotulo="Pessoa / equipe" obrigatorio>
        <NativeSelect value={tipo} onChange={(e) => setTipo(e.target.value as "pessoa" | "equipe")}>
          <option value="pessoa">Pessoa</option>
          <option value="equipe">Equipe</option>
        </NativeSelect>
      </CampoDrawer>
      {tipo === "pessoa" ? (
        <CampoDrawer rotulo="Pessoa" obrigatorio>
          <NativeSelect name="responsavel_id" required defaultValue={String(meta?.responsavel_id ?? "")}>
            <option value="">Selecione</option>
            {(usuarios ?? []).map((u) => (
              <option key={u.id} value={u.id}>
                {u.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
      ) : (
        <CampoDrawer
          rotulo="Equipe"
          obrigatorio
          dica={(equipes ?? []).length === 0 ? "Cadastre equipes em Configurações › Equipes." : "A apuração soma os membros da equipe."}
        >
          <NativeSelect name="equipe_id" required defaultValue={legado ? LEGADO : String(meta?.equipe_id ?? "")}>
            <option value="">Selecione</option>
            {legado && <option value={LEGADO}>{meta?.equipe} (sem cadastro)</option>}
            {(equipes ?? []).map((eq) => (
              <option key={eq.id} value={eq.id}>
                {eq.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
      )}
      <LinhaCampos>
        <CampoDrawer rotulo="Início" obrigatorio>
          <Input name="inicio" type="date" required defaultValue={meta?.inicio ?? ""} />
        </CampoDrawer>
        <CampoDrawer rotulo="Fim" obrigatorio>
          <Input name="fim" type="date" required defaultValue={meta?.fim ?? ""} />
        </CampoDrawer>
      </LinhaCampos>
      <CampoDrawer rotulo="Indicador" obrigatorio>
        <NativeSelect name="indicador" value={indicador} onChange={(e) => setIndicador(e.target.value as IndicadorMeta)}>
          {INDICADORES_META.map((i) => (
            <option key={i.valor} value={i.valor}>
              {i.rotulo}
            </option>
          ))}
        </NativeSelect>
      </CampoDrawer>
      <CampoDrawer
        rotulo={`Meta · ${UNIDADES_META.find((u) => u.valor === unidade)?.rotulo ?? ""}`}
        obrigatorio
        dica={
          unidade === "percentual"
            ? "Taxa de conversão = ganhas ÷ (ganhas + perdidas) no período."
            : unidade === "moeda"
              ? "Valor em R$ (receita e MRR)."
              : "Quantidade (vendas e atividades)."
        }
      >
        <Input name="alvo" type="number" min="0.01" max={unidade === "percentual" ? 100 : undefined} step="0.01" required defaultValue={meta?.alvo ?? ""} />
      </CampoDrawer>
      <CampoDrawer rotulo="Funil">
        <NativeSelect name="funil_id" defaultValue={String(meta?.funil_id ?? "")}>
          <option value="">Todos os funis</option>
          {(opcoes?.funis ?? []).map((f) => (
            <option key={f.id} value={f.id}>
              {f.nome}
            </option>
          ))}
        </NativeSelect>
      </CampoDrawer>
      <div className="mt-5 flex gap-2">
        <Button type="submit" disabled={salvar.isPending}>
          {salvar.isPending && <Loader2 className="animate-spin" />}
          Salvar registro
        </Button>
        <Button type="button" variant="outline" onClick={onFechar}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
