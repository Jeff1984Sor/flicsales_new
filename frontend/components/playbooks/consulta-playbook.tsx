"use client";

/**
 * ConsultaPlaybook (T06) — consulta e aplicação do roteiro, a MESMA experiência pela oportunidade, pela tarefa ou pela
 * execução do fluxo. O contexto decide o negócio e a versão: tarefa → versão ORIGINAL atribuída; oportunidade → versão
 * ativa da etapa atual (obter-ou-criar a aplicação da entrada atual); aplicação → ela mesma.
 *
 * Props (precedência: aplicacaoId > atividadeId > oportunidadeId):
 *  - `aplicacaoId?: number`      abrir uma aplicação conhecida (histórico, execução do fluxo)
 *  - `atividadeId?: number`      abrir o roteiro de uma tarefa (habilita "Concluir tarefa vinculada")
 *  - `oportunidadeId?: number`   abrir o roteiro da etapa atual da oportunidade
 *  - `aberto: boolean`, `onFechar: () => void`
 *  - `mensagem?: string`         aviso no topo (ex.: tentativa de concluir com consulta pendente)
 *  - `origem?: OrigemConsulta`   origem registrada na confirmação (padrão: tarefa/oportunidade/fluxo pelo contexto)
 *  - `onVoltar?: () => void`     "Voltar à oportunidade" (padrão: fecha quando aberto pela oportunidade; senão abre a ficha)
 *
 * Rotas: GET /comercial/playbook-aplicacoes/{id} · POST /comercial/playbook-aplicacoes/contexto
 * `{oportunidade_id}|{atividade_id}` · PUT …/{id} · POST …/{id}/confirmar · POST …/{id}/proxima-atividade.
 * Regras: salvar respostas NÃO confirma a leitura; confirmar a consulta NÃO marca critérios; a revisão da aplicação vai
 * em cada gravação (409 = outra pessoa salvou: o preenchimento digitado é preservado e a revisão atual é carregada).
 * "Preparar próxima atividade" abre o formulário preenchido, que só salva ao confirmar.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { CHAVE, useInvalidarComercial } from "@/components/comercial/dados";
import { Drawer } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dataHora, hojeISO } from "@/lib/format";
import type {
  AplicacaoPlaybook,
  AplicacaoPlaybookEntrada,
  Atividade,
  ConfirmarConsultaEntrada,
  ConflitoAplicacao,
  OrigemConsulta,
  RascunhoAtividade,
} from "@/lib/tipos-comercial";
import { cn } from "@/lib/utils";

import { usePrepararProximaAtividade } from "./preparar-atividade";
import { MSG_CONSULTA_EXIGIDA, ROTAS_PLAYBOOK } from "./rotas";

type Contexto = { tipo: "aplicacao" | "tarefa" | "oportunidade"; id: number };

export interface ConsultaPlaybookProps {
  aplicacaoId?: number | null;
  oportunidadeId?: number | null;
  atividadeId?: number | null;
  aberto: boolean;
  onFechar: () => void;
  mensagem?: string | null;
  origem?: OrigemConsulta;
  onVoltar?: () => void;
}

function contextoDe(p: Pick<ConsultaPlaybookProps, "aplicacaoId" | "oportunidadeId" | "atividadeId">): Contexto | null {
  if (p.aplicacaoId) return { tipo: "aplicacao", id: p.aplicacaoId };
  if (p.atividadeId) return { tipo: "tarefa", id: p.atividadeId };
  if (p.oportunidadeId) return { tipo: "oportunidade", id: p.oportunidadeId };
  return null;
}

function carregar(c: Contexto): Promise<AplicacaoPlaybook> {
  if (c.tipo === "aplicacao") return api.get<AplicacaoPlaybook>(ROTAS_PLAYBOOK.aplicacao(c.id));
  // obter-ou-criar: pela tarefa → a aplicação ATRIBUÍDA (versão original); pela oportunidade → entrada atual + versão ativa
  return api.post<AplicacaoPlaybook>(ROTAS_PLAYBOOK.contexto, c.tipo === "tarefa" ? { atividade_id: c.id } : { oportunidade_id: c.id });
}

/** Chave da consulta da aplicação (tudo sob `["comercial", "playbook"]`, invalidado junto com o Comercial). */
export const chaveAplicacao = (c: Contexto | null) => [CHAVE, "playbook", "aplicacao", c?.tipo ?? null, c?.id ?? null] as const;

function ehConflito(b: unknown): b is ConflitoAplicacao {
  if (!b || typeof b !== "object" || !("atual" in b)) return false;
  const atual: unknown = (b as { atual: unknown }).atual;
  return !!atual && typeof atual === "object" && "revisao" in atual;
}

export function ConsultaPlaybook({ aplicacaoId, oportunidadeId, atividadeId, aberto, onFechar, mensagem, origem, onVoltar }: ConsultaPlaybookProps) {
  const contexto = contextoDe({ aplicacaoId, oportunidadeId, atividadeId });
  const { data: ap, isPending, error } = useQuery({
    queryKey: chaveAplicacao(contexto),
    queryFn: () => carregar(contexto as Contexto),
    enabled: aberto && !!contexto,
    retry: false,
    meta: { silencioso: true },
  });
  const origemEfetiva: OrigemConsulta = origem ?? (atividadeId ? "tarefa" : contexto?.tipo === "oportunidade" ? "oportunidade" : "fluxo");

  return (
    <Drawer
      aberto={aberto}
      onFechar={onFechar}
      rotulo={ap ? `PLAYBOOK / ${(ap.etapa_nome ?? "ETAPA").toUpperCase()} / VERSÃO ${ap.playbook.versao}` : "PLAYBOOK"}
      titulo={ap?.playbook.nome ?? "Roteiro da etapa"}
      descricao={ap ? `${ap.empresa_nome ?? "Empresa a definir"} · ${ap.oportunidade_titulo}${ap.responsavel_nome ? ` · execução de ${ap.responsavel_nome}` : ""}` : undefined}
    >
      {aberto && !contexto ? (
        <p className="text-sm text-muted">Abra o roteiro a partir de uma oportunidade, tarefa ou execução de fluxo.</p>
      ) : isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      ) : error || !ap ? (
        <SemRoteiro
          erro={error instanceof ApiError ? error.message : "Não foi possível abrir o roteiro."}
          oportunidadeId={contexto?.tipo === "oportunidade" ? contexto.id : null}
          onFechar={onFechar}
        />
      ) : (
        <Roteiro
          key={ap.id}
          ap={ap}
          contexto={contexto as Contexto}
          atividadeId={atividadeId ?? null}
          mensagem={mensagem ?? null}
          origem={origemEfetiva}
          onFechar={onFechar}
          onVoltar={onVoltar}
        />
      )}
    </Drawer>
  );
}

/** Roteiro ausente ou incompatível: mostra o motivo e onde corrigir (sem apagar tarefa nem histórico). */
function SemRoteiro({ erro, oportunidadeId, onFechar }: { erro: string; oportunidadeId: number | null; onFechar: () => void }) {
  return (
    <div>
      <h3 className="text-base font-bold">Configurar orientação da etapa</h3>
      <p className="mt-2 text-sm leading-relaxed">{erro}</p>
      <p className="mt-2 text-sm text-muted">Defina um playbook ativo para o funil e a etapa para orientar a oportunidade e as tarefas.</p>
      <div className="mt-5 flex flex-wrap gap-2">
        <Button variant="outline" render={<Link href="/comercial/playbooks" />}>
          Abrir catálogo de playbooks
        </Button>
        {oportunidadeId ? (
          <Button variant="outline" onClick={onFechar}>
            Voltar à oportunidade
          </Button>
        ) : null}
      </div>
    </div>
  );
}

function Secao({ titulo, children, className }: { titulo: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={cn("mt-6 border-t border-line pt-5", className)}>
      <h3 className="mb-3 text-[15px] font-bold">{titulo}</h3>
      {children}
    </section>
  );
}

function Nota({ tom, children }: { tom: "aviso" | "info"; children: React.ReactNode }) {
  return (
    <div
      className={cn(
        "mt-4 rounded-[8px] border-l-[3px] px-3 py-2.5 text-sm",
        tom === "aviso" ? "border-amber bg-amber/10 text-amber-ink" : "border-electric bg-tint text-ink",
      )}
    >
      {children}
    </div>
  );
}

function Roteiro({
  ap,
  contexto,
  atividadeId,
  mensagem,
  origem,
  onFechar,
  onVoltar,
}: {
  ap: AplicacaoPlaybook;
  contexto: Contexto;
  atividadeId: number | null;
  mensagem: string | null;
  origem: OrigemConsulta;
  onFechar: () => void;
  onVoltar?: () => void;
}) {
  const { pode } = useAuth();
  const router = useRouter();
  const qc = useQueryClient();
  const invalidar = useInvalidarComercial();
  const podeResponder = pode("comercial.oportunidades.editar");
  const podeAtividades = pode("comercial.atividades.editar");
  const rb = ap.playbook;

  const [respostas, setRespostas] = useState<Record<string, string>>(() => ({ ...ap.respostas }));
  const [marcados, setMarcados] = useState<Set<string>>(() => new Set(ap.criterios_marcados));
  const [observacoes, setObservacoes] = useState(ap.observacoes ?? "");
  const [revisao, setRevisao] = useState(ap.revisao);
  const [conflito, setConflito] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(mensagem);

  const idsCriterios = new Set(rb.criterios.map((c) => c.id));
  const feitos = [...marcados].filter((id) => idsCriterios.has(id)).length;
  const total = rb.criterios.length;
  const confirmada = ap.consulta.situacao === "confirmada";

  // tarefa vinculada: a do contexto (aberta pela tarefa) ou a pendente que compartilha esta aplicação
  const tarefa = (atividadeId ? ap.tarefas.find((t) => t.id === atividadeId) : ap.tarefas.find((t) => t.status === "pendente")) ?? null;
  const idTarefa = tarefa?.id ?? atividadeId;
  const tarefaPendente = idTarefa != null && (tarefa ? tarefa.status === "pendente" : true);

  const atualizarCache = (r: AplicacaoPlaybook) => qc.setQueryData(chaveAplicacao(contexto), r);

  const corpo = (): AplicacaoPlaybookEntrada => {
    const r: Record<string, string | null> = {};
    for (const p of rb.perguntas) r[p.id] = (respostas[p.id] ?? "").trim() || null;
    return {
      respostas: r,
      criterios_marcados: rb.criterios.map((c) => c.id).filter((id) => marcados.has(id)),
      observacoes: observacoes.trim() || null,
      revisao,
    };
  };

  const salvar = useMutation({
    mutationFn: (confirmar: boolean) => {
      if (!confirmar) return api.put<AplicacaoPlaybook>(ROTAS_PLAYBOOK.aplicacao(ap.id), corpo());
      const c: ConfirmarConsultaEntrada = { ...corpo(), origem };
      return api.post<AplicacaoPlaybook>(ROTAS_PLAYBOOK.confirmar(ap.id), c);
    },
    meta: { silencioso: true },
    onSuccess: (r, confirmar) => {
      setRevisao(r.revisao);
      setConflito(null);
      if (confirmar) setAviso(null);
      atualizarCache(r);
      invalidar();
      notificar(confirmar ? "Consulta registrada. As respostas e os critérios foram salvos." : "Respostas e critérios salvos nesta oportunidade.");
    },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 409 && ehConflito(e.body)) {
        // outra pessoa salvou: carrega a revisão atual e preserva o que foi digitado aqui
        setRevisao(e.body.atual.revisao);
        atualizarCache(e.body.atual);
        setConflito(e.body.detail || "Este roteiro foi atualizado por outra pessoa. Revise o preenchimento e salve novamente.");
        return;
      }
      notificar(e instanceof Error ? e.message : "Não foi possível salvar o roteiro.");
    },
  });

  const preparar = usePrepararProximaAtividade();
  const prepararAgora = () =>
    preparar.preparar({
      aplicacaoId: ap.id,
      rotulo: `${rb.nome} · v${rb.versao}`,
      // servidor sem a rota: rascunho local com os mesmos dados (nada é salvo até confirmar)
      reserva: (): RascunhoAtividade => ({
        assunto: rb.proxima_acao || `Combinar próximo passo com ${ap.empresa_nome ?? "o cliente"}`,
        tipo: "reuniao",
        responsavel_id: null,
        empresa_id: ap.empresa_id,
        oportunidade_id: ap.oportunidade_id,
        objetivo: rb.objetivo,
        prazo: hojeISO(),
        hora_inicio: "10:00",
        hora_fim: "10:30",
        fuso: "America/Sao_Paulo",
        participantes_ids: [],
        playbook_aplicacao_id: ap.id,
        playbook_versao_id: rb.versao_id,
        oportunidade_carimbo: null,
        etapa_atual: ap.etapa_atual,
      }),
    });

  const concluir = useMutation({
    mutationFn: (id: number) => api.post<Atividade>(ROTAS_PLAYBOOK.concluirAtividade(id), {}),
    meta: { silencioso: true },
    onSuccess: () => {
      setAviso(null);
      invalidar();
      notificar("Tarefa concluída. A consulta permanece no histórico da oportunidade.");
    },
    onError: (e) => {
      const msg = e instanceof Error ? e.message : MSG_CONSULTA_EXIGIDA;
      setAviso(msg);
      notificar(msg);
    },
  });

  const voltar = () => {
    if (onVoltar) return onVoltar();
    onFechar();
    if (contexto.tipo !== "oportunidade") router.push(`/comercial/oportunidades?id=${ap.oportunidade_id}`);
  };

  const alternar = (id: string) =>
    setMarcados((m) => {
      const n = new Set(m);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  return (
    <>
      <p className="text-sm text-muted">
        {ap.funil_nome ?? "Funil"} / {ap.etapa_nome ?? "Etapa"} · versão <span className="num">{rb.versao}</span>
      </p>

      {aviso && <Nota tom="aviso">{aviso}</Nota>}
      {ap.aviso_etapa && <Nota tom="info">{ap.aviso_etapa}</Nota>}
      {ap.aviso_original && <Nota tom="info">{ap.aviso_original}</Nota>}
      {conflito && <Nota tom="aviso">{conflito}</Nota>}

      <div className="mt-4 rounded-[8px] bg-tint px-4 py-3">
        <Etiqueta tom={confirmada ? "green" : "amber"}>{confirmada ? "Consulta confirmada" : "Consulta pendente"}</Etiqueta>
        <p className="mt-2 text-[13px]">
          <span className="num">{feitos}</span> de <span className="num">{total}</span> critérios preenchidos
          {confirmada ? ` · ${ap.consulta.confirmada_por_nome ?? "—"} · ${dataHora(ap.consulta.confirmada_em)}` : ""}
        </p>
      </div>

      <section className="mt-5">
        <h3 className="mb-2 text-[15px] font-bold">Objetivo da etapa</h3>
        <p className="text-sm leading-relaxed whitespace-pre-line">{rb.objetivo}</p>
      </section>

      <form
        id="form-consulta-playbook"
        onSubmit={(e) => {
          e.preventDefault();
          const quem = (e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
          salvar.mutate(quem?.value === "confirmar");
        }}
      >
        <fieldset disabled={!podeResponder}>
          <Secao titulo="Perguntas e respostas do negócio">
            {rb.perguntas.length === 0 ? (
              <p className="text-sm text-muted">Este roteiro não tem perguntas cadastradas.</p>
            ) : (
              <div className="space-y-4">
                {rb.perguntas.map((p) => (
                  <div key={p.id}>
                    <label htmlFor={`pb-q-${p.id}`} className="mb-[7px] block text-sm font-medium">
                      {p.texto}
                    </label>
                    <Textarea
                      id={`pb-q-${p.id}`}
                      value={respostas[p.id] ?? ""}
                      onChange={(e) => setRespostas((r) => ({ ...r, [p.id]: e.target.value }))}
                      placeholder="Registre a resposta do cliente"
                      maxLength={5000}
                    />
                  </div>
                ))}
              </div>
            )}
          </Secao>

          <Secao titulo="Critérios para avançar">
            <p className="mb-2 text-xs text-muted">
              <span className="num">{feitos}</span> de <span className="num">{total}</span> preenchidos
            </p>
            <ul className="space-y-1.5">
              {rb.criterios.map((c) => (
                <li key={c.id}>
                  <label className="flex cursor-pointer items-start gap-2 rounded-[7px] border border-line p-2.5 text-sm hover:border-primary">
                    <input type="checkbox" className="mt-0.5 accent-primary" checked={marcados.has(c.id)} onChange={() => alternar(c.id)} />
                    <span>{c.texto}</span>
                  </label>
                </li>
              ))}
            </ul>
          </Secao>

          {rb.objecoes && (
            <Secao titulo="Objeções e orientações">
              <div className="rounded-[8px] border border-line bg-subtle p-3 text-sm leading-relaxed whitespace-pre-line">{rb.objecoes}</div>
            </Secao>
          )}

          <Secao titulo="Próximo passo sugerido">
            <p className="text-sm">{rb.proxima_acao || "Combine o próximo passo com o cliente."}</p>
            {podeAtividades && ap.oportunidade_aberta && (
              <Button type="button" variant="outline" size="sm" className="mt-3" onClick={prepararAgora} disabled={preparar.pendente}>
                {preparar.pendente && <Loader2 className="animate-spin" />}
                Preparar próxima atividade
              </Button>
            )}
          </Secao>

          <Secao titulo="Observações desta aplicação">
            <Textarea aria-label="Observações desta aplicação" value={observacoes} onChange={(e) => setObservacoes(e.target.value)} maxLength={5000} />
          </Secao>
        </fieldset>

        <p className="mt-4 text-xs text-muted">Confirmar a consulta registra a leitura. Os critérios indicam o que já foi executado nesta oportunidade.</p>

        <div className="mt-5 flex flex-wrap gap-2">
          {podeResponder && (
            <>
              <Button type="submit" variant="outline" value="salvar" disabled={salvar.isPending}>
                {salvar.isPending && salvar.variables === false && <Loader2 className="animate-spin" />}
                Salvar respostas
              </Button>
              <Button type="submit" value="confirmar" variant={confirmada ? "outline" : "default"} disabled={salvar.isPending}>
                {salvar.isPending && salvar.variables === true && <Loader2 className="animate-spin" />}
                {confirmada ? "Atualizar consulta" : "Confirmar consulta"}
              </Button>
            </>
          )}
          {podeAtividades && tarefaPendente && idTarefa != null && (
            <Button type="button" variant={confirmada ? "default" : "outline"} onClick={() => concluir.mutate(idTarefa)} disabled={concluir.isPending}>
              {concluir.isPending && <Loader2 className="animate-spin" />}
              Concluir tarefa vinculada
            </Button>
          )}
          <Button type="button" variant="ghost" onClick={voltar}>
            Voltar à oportunidade
          </Button>
        </div>
        {tarefa && (
          <p className="mt-3 text-xs text-muted">
            Tarefa vinculada: {tarefa.assunto}
            {tarefa.responsavel_nome ? ` · ${tarefa.responsavel_nome}` : ""} · {tarefa.status === "concluida" ? "Concluída" : "Pendente"}
            {tarefa.exige_consulta ? " · consulta exigida para concluir" : ""}
          </p>
        )}
      </form>

      {preparar.painel}
    </>
  );
}
