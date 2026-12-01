"use client";

/**
 * PlaybookDaEtapa (T05) — card "Playbook da etapa" no detalhe da oportunidade, logo depois da identificação do negócio
 * e antes dos valores. ABRIR NÃO CRIA NADA (nem execução, nem aplicação, nem roteiro): só lê
 * GET /comercial/oportunidades/{id}/playbook.
 *
 * Props:
 *  - `oportunidadeId: number`
 *  - `responsavelId?: number | null`         responsável do negócio (sugerido em "Criar roteiro desta etapa")
 *  - `onAbrirTarefa?: (id: number) => void`  "Ver tarefa do workflow" / "Ver atividade vinculada"
 *
 * Partes: identificação (nome, versão, funil, etapa) · consulta pendente/confirmada (autor e data) · critérios X de Y ·
 * objetivo + Consultar playbook · workflow vinculado (nome + situação) · tarefa vinculada (assunto, responsável, prazo,
 * situação) · Ver consultas anteriores. Sem roteiro: "Roteiro ainda não definido" + funil/etapa + "Criar roteiro desta
 * etapa" (quem mantém) ou quem pode resolver. Oportunidade encerrada: prioriza o histórico.
 */
import { useQuery } from "@tanstack/react-query";
import { History } from "lucide-react";
import { useState } from "react";

import { CHAVE } from "@/components/comercial/dados";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Drawer } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { data, dataHora, hojeISO } from "@/lib/format";
import type { ConsultaPlaybookHistorico, PlaybookEtapa } from "@/lib/tipos-comercial";
import { cn } from "@/lib/utils";

import { ConsultaPlaybook } from "./consulta-playbook";
import { PlaybookForm } from "./playbook-form";
import { usePrepararProximaAtividade } from "./preparar-atividade";
import { ROTAS_PLAYBOOK } from "./rotas";

/** Situação da execução do fluxo em texto curto (o código vem do servidor). */
const SITUACOES: Record<string, string> = {
  aguardando_revisao: "Aguardando revisão",
  aguardando_aprovacao: "Aguardando aprovação",
  em_ajustes: "Em ajustes",
  aprovado: "Aprovado",
  reprovado: "Reprovado",
  revisado: "Revisado",
  distribuido: "Distribuído",
  tarefa_criada: "Tarefa criada",
  concluido: "Concluído",
  excecao: "Exceção",
};
const rotuloSituacao = (s: string) => SITUACOES[s] ?? s.replace(/_/g, " ").replace(/^./, (l) => l.toUpperCase());

export function PlaybookDaEtapa({
  oportunidadeId,
  responsavelId,
  onAbrirTarefa,
}: {
  oportunidadeId: number;
  responsavelId?: number | null;
  onAbrirTarefa?: (id: number) => void;
}) {
  const [consulta, setConsulta] = useState<{ aplicacaoId?: number } | null>(null);
  const [historico, setHistorico] = useState(false);
  const [criar, setCriar] = useState(false);
  const preparar = usePrepararProximaAtividade();
  const { data: c, isPending, isError } = useQuery({
    queryKey: [CHAVE, "oportunidade", oportunidadeId, "playbook"],
    queryFn: () => api.get<PlaybookEtapa>(ROTAS_PLAYBOOK.daOportunidade(oportunidadeId)),
    retry: false,
    meta: { silencioso: true },
  });

  if (isPending) return <div className="mt-4 h-28 animate-pulse rounded-[9px] bg-tint" aria-hidden />;
  if (isError || !c) return null;

  const local = `${c.funil_nome ?? "Funil"} / ${c.etapa_nome ?? "Etapa"}`;
  const confirmada = c.consulta.situacao === "confirmada";
  const verAnteriores = (
    <Button variant="outline" size="sm" onClick={() => setHistorico(true)}>
      <History /> Ver consultas anteriores
    </Button>
  );

  return (
    <section className="my-4 rounded-[9px] border border-electric/30 border-l-4 border-l-electric bg-tint p-4" aria-label="Playbook da etapa">
      {!c.playbook ? (
        <>
          <span className="eyebrow">Playbook da etapa</span>
          <h3 className="mt-2 text-base font-bold">{c.encerrada ? "Histórico de orientação" : "Roteiro ainda não definido"}</h3>
          <p className="text-[13px] text-muted">{local}</p>
          {!c.encerrada && !c.pode_criar_roteiro && (
            <p className="mt-2 text-[13px]">
              {c.mantenedores.length > 0
                ? `Quem pode configurar o roteiro: ${c.mantenedores.map((m) => m.nome).join(", ")}.`
                : "Peça à gestão comercial para configurar o roteiro desta etapa."}
            </p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {!c.encerrada && c.pode_criar_roteiro && (
              <Button size="sm" onClick={() => setCriar(true)}>
                Criar roteiro desta etapa
              </Button>
            )}
            {verAnteriores}
          </div>
        </>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="eyebrow">Playbook da etapa</span>
            <Etiqueta tom={confirmada ? "green" : "amber"}>{confirmada ? "Consulta confirmada" : "Consulta pendente"}</Etiqueta>
          </div>
          <h3 className="mt-2 text-base font-bold">{c.playbook.nome}</h3>
          <p className="text-[13px] text-muted">
            {local} · versão <span className="num">{c.playbook.versao}</span>
          </p>
          {!c.encerrada && <p className="mt-2 text-sm leading-relaxed">{c.playbook.objetivo}</p>}
          <p className="mt-2 text-[13px] font-semibold text-primary">
            <span className="num">{c.criterios.feitos}</span> de <span className="num">{c.criterios.total}</span> critérios preenchidos
            {confirmada &&
              ` · por ${c.consulta.confirmada_por_nome ?? "—"}${c.consulta.confirmada_em ? ` em ${dataHora(c.consulta.confirmada_em)}` : ""}`}
          </p>

          {(c.workflow || c.tarefa) && (
            <div className="mt-3 space-y-1 border-t border-electric/20 pt-3 text-[13px]">
              {c.workflow && (
                <p>
                  <strong>Workflow: {c.workflow.fluxo_nome ?? "fluxo de trabalho"}</strong>
                  <span className="text-muted"> · {rotuloSituacao(c.workflow.situacao)}</span>
                </p>
              )}
              {c.tarefa && (
                <p className="text-muted">
                  {!c.workflow && <strong className="text-ink">Tarefa vinculada: </strong>}
                  {c.tarefa.assunto} · {c.tarefa.responsavel_nome ?? "—"} ·{" "}
                  <span className={cn(c.tarefa.status === "pendente" && c.tarefa.prazo < hojeISO() && "text-amber-ink")}>{data(c.tarefa.prazo)}</span> ·{" "}
                  {c.tarefa.status === "concluida" ? "Concluída" : "Pendente"}
                </p>
              )}
            </div>
          )}

          <div className="mt-3 flex flex-wrap gap-2">
            {c.encerrada ? (
              verAnteriores
            ) : (
              <>
                <Button size="sm" onClick={() => setConsulta(c.aplicacao_id ? { aplicacaoId: c.aplicacao_id } : {})}>
                  Consultar playbook
                </Button>
                {c.tarefa && onAbrirTarefa ? (
                  <Button variant="outline" size="sm" onClick={() => onAbrirTarefa(c.tarefa?.id ?? 0)}>
                    {c.workflow ? "Ver tarefa do workflow" : "Ver atividade vinculada"}
                  </Button>
                ) : c.aplicacao_id ? (
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={preparar.pendente}
                    onClick={() => preparar.preparar({ aplicacaoId: c.aplicacao_id ?? 0, rotulo: `${c.playbook?.nome ?? ""} · v${c.playbook?.versao ?? 1}` })}
                  >
                    Preparar próxima atividade
                  </Button>
                ) : null}
                {verAnteriores}
              </>
            )}
          </div>
        </>
      )}

      <ConsultaPlaybook
        aberto={!!consulta}
        oportunidadeId={consulta?.aplicacaoId ? null : oportunidadeId}
        aplicacaoId={consulta?.aplicacaoId ?? null}
        origem="oportunidade"
        onFechar={() => setConsulta(null)}
      />
      <HistoricoConsultas
        aberto={historico}
        oportunidadeId={oportunidadeId}
        onFechar={() => setHistorico(false)}
        onAbrir={(id) => setConsulta({ aplicacaoId: id })}
      />
      <PlaybookForm
        aberto={criar}
        onFechar={() => setCriar(false)}
        inicial={{ nome: `Roteiro de ${c.etapa_nome ?? "etapa"}`, funil_id: c.funil_id, etapa_id: c.etapa_id, responsavel_id: responsavelId ?? null }}
      />
      {preparar.painel}
    </section>
  );
}

/** "Consultas de playbooks da oportunidade" — inclui outras etapas e versões; abrir uma linha abre o roteiro (T06). */
function HistoricoConsultas({
  aberto,
  oportunidadeId,
  onFechar,
  onAbrir,
}: {
  aberto: boolean;
  oportunidadeId: number;
  onFechar: () => void;
  onAbrir: (aplicacaoId: number) => void;
}) {
  const { data: lista, isPending } = useQuery({
    queryKey: [CHAVE, "oportunidade", oportunidadeId, "playbook", "historico"],
    queryFn: () => api.get<ConsultaPlaybookHistorico[]>(ROTAS_PLAYBOOK.historico(oportunidadeId)),
    enabled: aberto,
  });
  const colunas: Coluna<ConsultaPlaybookHistorico>[] = [
    {
      id: "roteiro",
      titulo: "Roteiro",
      celula: (h) => (
        <>
          <strong>{h.playbook_nome}</strong> <span className="num text-muted">v{h.versao}</span>
          {h.etapa_atual && (
            <Etiqueta className="ml-1.5" tom="azul">
              Etapa atual
            </Etiqueta>
          )}
        </>
      ),
    },
    { id: "etapa", titulo: "Etapa", celula: (h) => h.etapa_nome ?? "—" },
    {
      id: "consulta",
      titulo: "Consulta",
      celula: (h) =>
        h.consulta.situacao === "confirmada" ? (
          <>
            {h.consulta.confirmada_por_nome ?? "—"}
            <p className="text-xs text-muted">{dataHora(h.consulta.confirmada_em)}</p>
          </>
        ) : h.respostas_qtd > 0 ? (
          <span className="text-muted">Respostas salvas; leitura não confirmada</span>
        ) : (
          <span className="text-muted">Pendente</span>
        ),
    },
    {
      id: "criterios",
      titulo: "Critérios",
      alinhar: "direita",
      celula: (h) => (
        <span className="num">
          {h.criterios.feitos} / {h.criterios.total}
        </span>
      ),
    },
  ];
  return (
    <Drawer aberto={aberto} onFechar={onFechar} titulo="Consultas de playbooks da oportunidade" descricao="Respostas, critérios e confirmações de todas as etapas e versões.">
      <DataTable
        colunas={colunas}
        linhas={lista}
        chave={(h) => h.aplicacao_id}
        carregando={isPending}
        onLinha={(h) => onAbrir(h.aplicacao_id)}
        vazio={{ icone: History, titulo: "Nenhuma consulta ainda.", descricao: "As consultas e respostas salvas aparecerão aqui." }}
      />
      <div className="mt-5">
        <Button variant="outline" onClick={onFechar}>
          Voltar à oportunidade
        </Button>
      </div>
    </Drawer>
  );
}
