"use client";

import { useQuery } from "@tanstack/react-query";
import { Gauge } from "lucide-react";
import { useState } from "react";

import { AtividadeForm } from "@/components/comercial/atividade-form";
import { pct, useEquipesOpcoes, useOpcoes, useUsuarios } from "@/components/comercial/dados";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Dinheiro } from "@/components/flic/dinheiro";
import { Drawer } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { Fonte } from "@/components/flic/fonte";
import { NativeSelect } from "@/components/flic/form";
import { KpiCard, Metricas } from "@/components/flic/kpi-card";
import { PageHeader } from "@/components/flic/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data, hojeISO, numero } from "@/lib/format";
import type { Desempenho, Evidencias, FiltrosDesempenho, Oportunidade, VendedorDesempenho } from "@/lib/tipos-comercial";

const inicioDoMes = () => `${hojeISO().slice(0, 8)}01`;

/**
 * Equipes e pessoas que o usuário pode ver (gestor vê a própria equipe; com visão total, todas).
 * Sem a rota de filtros no servidor, usa as equipes ativas e os usuários (o servidor filtra os dados de qualquer forma).
 */
function useFiltrosDesempenho(): FiltrosDesempenho {
  const r = useQuery({
    queryKey: ["comercial", "desempenho", "filtros"],
    queryFn: () => api.get<FiltrosDesempenho>("/comercial/desempenho/filtros"),
    staleTime: 5 * 60_000,
    retry: false,
    meta: { silencioso: true },
  });
  const { data: equipes } = useEquipesOpcoes();
  const { data: usuarios } = useUsuarios();
  if (r.data) return r.data;
  return {
    equipes: (equipes ?? []).map((e) => ({ id: e.id, nome: e.nome, gestor_id: null, gestor_nome: null, membros: [] })),
    responsaveis: usuarios ?? [],
    equipe_padrao_id: null,
    todas: true,
  };
}

export default function DesempenhoPage() {
  const { pode } = useAuth();
  const [inicio, setInicio] = useState(inicioDoMes);
  const [fim, setFim] = useState(hojeISO);
  const [funilId, setFunilId] = useState("");
  const { data: opcoes } = useOpcoes();
  const funis = opcoes?.funis ?? [];
  const carteira = funis.find((f) => String(f.id) === funilId)?.nome ?? "Todas as carteiras";
  const funil_id = funilId ? Number(funilId) : undefined;
  const filtros = useFiltrosDesempenho();
  // null = ainda não escolheu: vale a equipe padrão (gestor de uma única equipe)
  const [equipeEscolhida, setEquipeEscolhida] = useState<string | null>(null);
  const equipeId = equipeEscolhida ?? (filtros.equipe_padrao_id != null ? String(filtros.equipe_padrao_id) : "");
  const [responsavelId, setResponsavelId] = useState("");
  const equipeSel = filtros.equipes.find((e) => String(e.id) === equipeId);
  const pessoasDaEquipe =
    equipeSel && (equipeSel.membros.length > 0 || equipeSel.gestor_id != null)
      ? [
          ...(equipeSel.gestor_id != null && equipeSel.gestor_nome ? [{ id: equipeSel.gestor_id, nome: `${equipeSel.gestor_nome} (gestor)` }] : []),
          ...equipeSel.membros.filter((m) => m.id !== equipeSel.gestor_id),
        ]
      : filtros.responsaveis;
  const equipe_id = equipeId ? Number(equipeId) : undefined;
  const responsavel_id = responsavelId ? Number(responsavelId) : undefined;
  const [sel, setSel] = useState<VendedorDesempenho | null>(null);
  const [acao, setAcao] = useState<string | null>(null);

  const periodoOk = !!inicio && !!fim && fim >= inicio;
  const { data: d, isPending } = useQuery({
    queryKey: ["comercial", "desempenho", inicio, fim, funil_id, equipe_id, responsavel_id],
    queryFn: () => api.get<Desempenho>("/comercial/desempenho", { inicio, fim, funil_id, equipe_id, responsavel_id }),
    enabled: periodoOk,
  });
  const { data: ev, isPending: carregandoEv } = useQuery({
    queryKey: ["comercial", "desempenho", "evidencias", sel?.usuario_id, inicio, fim, funil_id],
    queryFn: () => api.get<Evidencias>("/comercial/desempenho/evidencias", { usuario_id: sel?.usuario_id, inicio, fim, funil_id }),
    enabled: !!sel && periodoOk,
  });

  const colunas: Coluna<VendedorDesempenho>[] = [
    { id: "nome", titulo: "Vendedor", celula: (v) => <strong>{v.nome}</strong> },
    { id: "ge", titulo: "Ganhas / encerradas", celula: (v) => <span className="num">{`${v.ganhas} / ${v.encerradas}`}</span> },
    { id: "conv", titulo: "Conversão", celula: (v) => <span className="num">{pct(v.conversao)}</span> },
    { id: "receita", titulo: "Receita ganha", alinhar: "direita", celula: (v) => <Dinheiro valor={v.receita} /> },
    { id: "sem", titulo: "Sem próxima ação", alinhar: "centro", celula: (v) => <span className="num">{v.sem_proxima_acao}</span> },
    {
      id: "analise",
      titulo: "Análise",
      celula: (v) => (
        <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); setSel(v); }}>
          Ver evidências
        </Button>
      ),
    },
  ];

  return (
    <>
      <PageHeader titulo="Desempenho da equipe" descricao="Indicadores verificáveis para orientar o desenvolvimento." />
      <div className="mb-5 flex flex-wrap items-end gap-3">
        <label className="text-xs">
          Início
          <Input type="date" value={inicio} onChange={(e) => setInicio(e.target.value)} className="mt-1 w-auto" />
        </label>
        <label className="text-xs">
          Fim
          <Input type="date" value={fim} onChange={(e) => setFim(e.target.value)} className="mt-1 w-auto" />
        </label>
        <label className="text-xs">
          Carteira
          <NativeSelect value={funilId} onChange={(e) => setFunilId(e.target.value)} className="mt-1 w-auto">
            <option value="">Todas as carteiras</option>
            {funis.map((f) => (
              <option key={f.id} value={f.id}>
                {f.nome}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="text-xs">
          Equipe
          <NativeSelect
            value={equipeId}
            onChange={(e) => {
              setEquipeEscolhida(e.target.value);
              setResponsavelId("");
            }}
            className="mt-1 w-auto"
          >
            <option value="">{filtros.todas ? "Todas as equipes" : "Minhas equipes"}</option>
            {filtros.equipes.map((e) => (
              <option key={e.id} value={e.id}>
                {e.nome}
                {e.gestor_nome ? ` · gestor ${e.gestor_nome}` : ""}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="text-xs">
          Responsável
          <NativeSelect value={responsavelId} onChange={(e) => setResponsavelId(e.target.value)} className="mt-1 w-auto">
            <option value="">Todos</option>
            {pessoasDaEquipe.map((u) => (
              <option key={u.id} value={u.id}>
                {u.nome}
              </option>
            ))}
          </NativeSelect>
        </label>
        {!periodoOk && <Etiqueta tom="amber">A data final deve ser igual ou posterior ao início</Etiqueta>}
        {d && <Etiqueta>{`${d.encerradas} oportunidades encerradas`}</Etiqueta>}
        <Etiqueta>{carteira}</Etiqueta>
      </div>
      <Metricas>
        <KpiCard rotulo="Conversão" valor={pct(d?.conversao.valor)} detalhe={d?.conversao.detalhe} formula={d?.conversao.formula} carregando={isPending && periodoOk} />
        <KpiCard rotulo="Receita ganha" valor={<Dinheiro valor={d?.receita_ganha.valor} compacto />} detalhe={d?.receita_ganha.detalhe} formula={d?.receita_ganha.formula} carregando={isPending && periodoOk} />
        <KpiCard rotulo="Ticket médio" valor={<Dinheiro valor={d?.ticket_medio.valor} compacto />} detalhe={d?.ticket_medio.detalhe} formula={d?.ticket_medio.formula} carregando={isPending && periodoOk} />
        <KpiCard
          rotulo="Ciclo mediano"
          valor={d?.ciclo_mediano.valor != null ? `${numero(d.ciclo_mediano.valor)} dias` : "—"}
          detalhe={d?.ciclo_mediano.detalhe}
          formula={d?.ciclo_mediano.formula}
          carregando={isPending && periodoOk}
        />
      </Metricas>
      <DataTable
        colunas={colunas}
        linhas={d?.vendedores}
        chave={(v) => v.usuario_id}
        onLinha={setSel}
        carregando={isPending && periodoOk}
        vazio={{ icone: Gauge, titulo: "Sem oportunidades no escopo.", descricao: "Os indicadores aparecem quando houver registros no período." }}
      />

      <Drawer aberto={!!sel} onFechar={() => setSel(null)} titulo={sel ? `Desenvolvimento · ${sel.nome}` : undefined} descricao={`${data(inicio)} – ${data(fim)}`}>
        {carregandoEv || !ev ? (
          <p className="text-sm text-muted">Carregando evidências…</p>
        ) : (
          <>
            <div className="rounded-[10px] border border-line bg-subtle p-4">
              <h3 className="text-sm font-bold">Gargalo observado</h3>
              <p className="mt-1 text-sm">{ev.gargalo}</p>
              <h3 className="mt-4 text-sm font-bold">Ação sugerida</h3>
              <p className="mt-1 text-sm">{ev.acao_sugerida}</p>
              <Fonte limite={ev.limites} />
            </div>
            <ListaOps titulo="Ganhas no período" ops={ev.ganhas} />
            <ListaOps titulo="Perdidas no período" ops={ev.perdidas} />
            <ListaOps titulo="Abertas sem próxima ação" ops={ev.sem_proxima_acao} />
            <ListaOps titulo="Além do limite da etapa" ops={ev.alem_do_limite} />
            <h3 className="mt-5 text-sm font-bold">Atividades atrasadas ({ev.atividades_atrasadas.length})</h3>
            {ev.atividades_atrasadas.length === 0 ? (
              <p className="text-xs text-muted">Nenhuma.</p>
            ) : (
              <ul className="mt-1 text-xs">
                {ev.atividades_atrasadas.map((a) => (
                  <li key={a.id} className="border-b border-line py-1.5">
                    {a.assunto} · {data(a.prazo)}
                    {a.empresa_nome ? ` · ${a.empresa_nome}` : ""}
                  </li>
                ))}
              </ul>
            )}
            {pode("comercial.atividades.editar") && (
              <Button className="mt-5" onClick={() => setAcao(ev.nome)}>
                Criar ação de desenvolvimento
              </Button>
            )}
          </>
        )}
      </Drawer>
      <AtividadeForm
        aberto={!!acao}
        onFechar={() => setAcao(null)}
        titulo="Ação de desenvolvimento"
        inicial={{ assunto: `Revisar próximas ações com ${acao ?? ""}`, tipo: "tarefa", objetivo: ev?.acao_sugerida }}
      />
    </>
  );
}

function ListaOps({ titulo, ops }: { titulo: string; ops: Oportunidade[] }) {
  return (
    <>
      <h3 className="mt-5 text-sm font-bold">
        {titulo} ({ops.length})
      </h3>
      {ops.length === 0 ? (
        <p className="text-xs text-muted">Nenhuma.</p>
      ) : (
        <ul className="mt-1 text-xs">
          {ops.map((o) => (
            <li key={o.id} className="flex justify-between gap-2 border-b border-line py-1.5">
              <span>
                {o.titulo}
                {o.empresa_nome ? ` · ${o.empresa_nome}` : ""}
                {o.etapa_nome && o.resultado === "aberta" ? ` · ${o.etapa_nome}` : ""}
              </span>
              <Dinheiro valor={o.valor_contrato ?? "0"} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
