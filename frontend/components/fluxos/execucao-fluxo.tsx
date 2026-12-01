"use client";

/**
 * T03 — Execução do fluxo (protótipo v9 `wfOpenRun`): dados do registro analisado, decisão (motivo obrigatório para
 * ajustes/reprovar), aviso de dados alterados, exceção (tentar de novo / atribuir), tarefas geradas (com o roteiro do
 * playbook, componente T06) e histórico da execução.
 *
 * Props: `{ id: number | null; onFechar: () => void }` — abre no drawer quando `id` não é nulo.
 * A decisão manda a revisão (carimbo) que a pessoa viu; se o registro mudou o servidor responde 409, registra a
 * interrupção no histórico e a tela recarrega a versão atual para nova análise.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, BookOpenCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { Dinheiro } from "@/components/flic/dinheiro";
import { Etiqueta } from "@/components/flic/etiqueta";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { ConsultaPlaybook } from "@/components/playbooks/consulta-playbook";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api } from "@/lib/api";
import { data, dataHora } from "@/lib/format";
import type { AcaoExecucao, DecisaoIn, ExecucaoDetalhe, TarefaGerada, ValorObjeto } from "@/lib/tipos-fluxos";

import { linkOrigem, ROTULO_MODULO, rotuloModelo, situacaoExecucao, useApoio } from "./comum";

const ROTULO_ACAO: Record<AcaoExecucao, string> = {
  concluir: "Concluir revisão",
  aprovar: "Aprovar",
  ajustes: "Solicitar ajustes",
  reprovar: "Reprovar solicitação",
  reenviar: "Reenviar para revisão",
  reprocessar: "Tentar novamente",
  atribuir: "Atribuir responsável",
};

const EXIGE_MOTIVO: AcaoExecucao[] = ["ajustes", "reprovar"];
/** Ações que não são "decisão" sobre o conteúdo (têm bloco próprio). */
const OPERACIONAIS: AcaoExecucao[] = ["reenviar", "reprocessar", "atribuir"];

const STATUS_PROPOSTA: Record<string, string> = {
  rascunho: "Rascunho",
  em_aprovacao: "Em aprovação",
  aprovada_internamente: "Aprovada internamente",
  enviada: "Enviada",
  aceita: "Aceita",
  recusada: "Recusada",
};
const APROVACAO_TITULO: Record<string, string> = { pendente: "Pendente", aprovado: "Aprovado", reprovado: "Reprovado", nao_exige: "Não exige" };

function rotuloAcao(a: AcaoExecucao, e: ExecucaoDetalhe) {
  if (a === "aprovar") return e.objeto_tipo === "titulo" ? "Aprovar pagamento" : e.objeto_tipo === "proposta" ? "Aprovar proposta" : "Aprovar";
  return ROTULO_ACAO[a];
}

const texto = (v: ValorObjeto) => (v == null || v === "" ? null : String(v));
const vazio = <span className="text-muted">Não preenchido</span>;
const dinheiro = (v: ValorObjeto) => (texto(v) ? <Dinheiro valor={String(v)} /> : vazio);
const dia = (v: ValorObjeto) => (texto(v) ? <span className="num">{data(String(v))}</span> : vazio);
const simples = (v: ValorObjeto) => texto(v) ?? vazio;

/** Campos do registro analisado, por tipo (o servidor manda o snapshot bruto). */
function camposObjeto(e: ExecucaoDetalhe): [string, React.ReactNode][] {
  const o = e.objeto;
  if (e.objeto_tipo === "empresa")
    return [
      ["Empresa", simples(o.nome)],
      ["Responsável", simples(o.responsavel_nome)],
      ["E-mail financeiro", simples(o.email_financeiro)],
    ];
  if (e.objeto_tipo === "proposta") {
    const bruto = Number(o.quantidade ?? 0) * Number(o.preco_unitario ?? 0);
    return [
      ["Proposta", `${texto(o.titulo) ?? "—"} · versão ${texto(o.versao) ?? "—"}`],
      ["Preço sem desconto", Number.isFinite(bruto) && bruto > 0 ? <Dinheiro valor={bruto} /> : vazio],
      ["Desconto", texto(o.desconto_pct) ? <span className="num">{String(Number(o.desconto_pct)).replace(".", ",")}%</span> : vazio],
      ["Total", dinheiro(o.total)],
      ["Pagamento", simples(o.condicao)],
      ["Validade", dia(o.validade)],
      ["Situação", STATUS_PROPOSTA[String(o.status)] ?? simples(o.status)],
      ["Solicitante", simples(o.responsavel_nome)],
    ];
  }
  if (e.objeto_tipo === "titulo")
    return [
      ["Descrição", simples(o.descricao)],
      ["Valor original", dinheiro(o.valor_original)],
      ["Saldo do título", dinheiro(o.saldo)],
      ["Vencimento", dia(o.vencimento)],
      ["Aprovação", o.aprovacao == null ? "Não exige" : (APROVACAO_TITULO[String(o.aprovacao)] ?? simples(o.aprovacao))],
      ["Responsável", simples(o.responsavel_nome)],
    ];
  if (e.objeto_tipo === "oportunidade")
    return [
      ["Oportunidade", simples(o.titulo)],
      ["Origem", simples(o.origem)],
      ["Responsável", simples(o.responsavel_nome)],
      ["Próxima ação", simples(o.proxima_acao)],
      ["Prazo da próxima ação", dia(o.proxima_acao_prazo)],
    ];
  return [];
}

export function ExecucaoFluxo({ id, onFechar }: { id: number | null; onFechar: () => void }) {
  const qc = useQueryClient();
  const [acao, setAcao] = useState<AcaoExecucao | "">("");
  const [motivo, setMotivo] = useState("");
  const [email, setEmail] = useState<string | null>(null);
  const [roteiro, setRoteiro] = useState<TarefaGerada | null>(null);
  const [atribuirA, setAtribuirA] = useState("");

  const q = useQuery({
    queryKey: ["fluxos", "execucao", id],
    queryFn: () => api.get<ExecucaoDetalhe>(`/orquestracao/fluxos/execucoes/${id}`),
    enabled: id != null,
  });
  const e = q.data;
  const apoio = useApoio(!!e?.acoes.includes("atribuir"));

  const limpar = () => {
    setAcao("");
    setMotivo("");
    setEmail(null);
    setAtribuirA("");
  };

  const decidir = useMutation({
    mutationFn: (corpo: DecisaoIn) => api.post<ExecucaoDetalhe>(`/orquestracao/fluxos/execucoes/${id}/decidir`, corpo),
    onSuccess: (r, corpo) => {
      qc.setQueryData(["fluxos", "execucao", id], r);
      void qc.invalidateQueries({ queryKey: ["fluxos"] });
      void qc.invalidateQueries({ queryKey: ["financeiro", "tarefas"] });
      limpar();
      notificar(
        r.situacao === "excecao"
          ? "A entrada continua sem responsável elegível e segue na fila de exceções."
          : corpo.acao === "reenviar"
            ? "Cadastro reenviado para revisão."
            : "Decisão registrada e próximas tarefas atualizadas.",
      );
    },
    onError: (err) => {
      // 409: o registro mudou desde a análise — o servidor registrou a interrupção; recarrega a versão atual
      if (err instanceof ApiError && err.status === 409) void qc.invalidateQueries({ queryKey: ["fluxos"] });
    },
  });

  const fechar = () => {
    limpar();
    onFechar();
  };

  const emailInformado = () => (email == null ? null : email.trim() || null);

  const registrar = () => {
    if (!e || !acao) {
      notificar("Escolha a decisão.");
      return;
    }
    if (EXIGE_MOTIVO.includes(acao) && !motivo.trim()) {
      notificar("Registre o motivo para solicitar ajustes ou reprovar.");
      return;
    }
    decidir.mutate({
      acao,
      motivo: motivo.trim() || null,
      revisao: e.objeto_revisao,
      ...(e.objeto_tipo === "empresa" ? { email_financeiro: emailInformado() } : {}),
    });
  };

  const decisoes = (e?.acoes ?? []).filter((a) => !OPERACIONAIS.includes(a));
  const podeReenviar = !!e?.acoes.includes("reenviar");
  const podeReprocessar = !!e?.acoes.includes("reprocessar");
  const podeAtribuir = !!e?.acoes.includes("atribuir");
  const origem = e
    ? linkOrigem({
        objeto_tipo: e.objeto_tipo,
        objeto_id: e.objeto_id,
        oportunidade_id: typeof e.objeto.oportunidade_id === "number" ? e.objeto.oportunidade_id : null,
        titulo_direcao: e.objeto.direcao === "pagar" ? "pagar" : e.objeto.direcao === "receber" ? "receber" : null,
      })
    : null;
  const sit = e ? situacaoExecucao(e.situacao) : null;
  const emailAtual = e && typeof e.objeto.email_financeiro === "string" ? e.objeto.email_financeiro : "";
  const pessoasAtribuir = e ? apoio.pessoas[e.modulo] : [];

  return (
    <>
      <Drawer
        aberto={id != null}
        onFechar={fechar}
        eyebrow="ACOMPANHAMENTO DO FLUXO"
        rotulo={e ? `${rotuloModelo(e.modelo, e.modulo)} · ${ROTULO_MODULO[e.modulo]} · SOLICITAÇÃO #${e.id}`.toUpperCase() : undefined}
        titulo={e?.fluxo_nome ?? "Solicitação"}
      >
        {q.isPending || !e || !sit ? (
          <div className="space-y-3">
            <Skeleton className="h-6 w-40" />
            <Skeleton className="h-32 w-full" />
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Etiqueta tom={sit.tom}>{e.situacao_rotulo || sit.rotulo}</Etiqueta>
              <span className="text-xs text-muted">
                {e.evento_rotulo} · Responsável atual: <strong className="text-ink">{e.responsavel_atual_nome ?? "Não atribuído"}</strong>
                {e.prazo && (
                  <>
                    {" "}
                    · prazo <span className="num">{data(e.prazo)}</span>
                  </>
                )}
              </span>
            </div>

            <dl className="mt-5 grid grid-cols-[minmax(120px,38%)_1fr] gap-x-4 gap-y-2.5 rounded-[9px] border border-line p-4 text-sm">
              <dt className="text-muted">Registro de origem</dt>
              <dd className="font-semibold">{e.objeto_rotulo}</dd>
              {camposObjeto(e).map(([rotulo, valor]) => (
                <div key={rotulo} className="contents">
                  <dt className="text-muted">{rotulo}</dt>
                  <dd>{valor}</dd>
                </div>
              ))}
            </dl>
            {e.regra && <p className="mt-3 text-sm text-muted">Regra: {e.regra}.</p>}
            {e.objeto_tipo === "titulo" && (
              <p className="mt-2 rounded-[9px] bg-subtle p-3 text-xs text-muted">
                {e.modelo === "aprovacao"
                  ? "A aprovação libera a programação do pagamento. O saldo e o caixa só mudam após uma baixa gerencial."
                  : "A tarefa organiza o acompanhamento da cobrança. O título continua com o mesmo saldo."}
              </p>
            )}

            {e.dados_alterados && (
              <div className="mt-4 flex gap-2.5 rounded-[9px] border border-amber/40 bg-amber/10 p-3.5 text-sm text-amber-ink">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                <p>Os dados do registro mudaram depois da análise. Uma decisão sobre o conteúdo anterior é interrompida: confira a versão atual antes de decidir.</p>
              </div>
            )}

            {e.motivo && (
              <p className="mt-4 text-sm">
                <span className="text-muted">Motivo registrado: </span>
                {e.motivo}
              </p>
            )}
            {e.decidido_em && (
              <p className="mt-1 text-xs text-muted">
                Decisão de {e.decidido_por_nome ?? "—"} em {dataHora(e.decidido_em)}
              </p>
            )}

            {decisoes.length > 0 && (
              <section className="mt-6 rounded-[10px] border border-primary/30 bg-tint/40 p-4">
                <h3 className="font-bold">Decisão de {e.responsavel_atual_nome ?? "responsável"}</h3>
                {e.objeto_tipo === "empresa" && (
                  <CampoDrawer rotulo="E-mail financeiro conferido" dica="Obrigatório para concluir a revisão.">
                    <Input type="email" value={email ?? emailAtual} maxLength={200} onChange={(ev) => setEmail(ev.target.value)} />
                  </CampoDrawer>
                )}
                <CampoDrawer rotulo="Decisão" obrigatorio>
                  <NativeSelect value={acao} onChange={(ev) => setAcao(ev.target.value as AcaoExecucao | "")}>
                    <option value="">Escolha</option>
                    {decisoes.map((a) => (
                      <option key={a} value={a}>
                        {rotuloAcao(a, e)}
                      </option>
                    ))}
                  </NativeSelect>
                </CampoDrawer>
                <CampoDrawer rotulo="Parecer / motivo" obrigatorio={acao !== "" && EXIGE_MOTIVO.includes(acao)} dica="Para solicitar ajustes ou reprovar, informe o motivo.">
                  <Textarea value={motivo} onChange={(ev) => setMotivo(ev.target.value)} rows={3} maxLength={2000} />
                </CampoDrawer>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button onClick={registrar} disabled={decidir.isPending}>
                    Registrar decisão
                  </Button>
                </div>
                <p className="mt-3 text-xs text-muted">Consultar o roteiro não substitui a decisão: a aprovação humana continua obrigatória.</p>
              </section>
            )}

            {podeReenviar && (
              <section className="mt-6 rounded-[10px] border border-amber/40 p-4">
                <h3 className="font-bold">Correção de {e.responsavel_atual_nome ?? "responsável"}</h3>
                <p className="mt-1 text-sm text-muted">
                  {e.objeto_tipo === "proposta"
                    ? "A versão analisada fica preservada. Ajuste a proposta e reenvie para nova aprovação."
                    : "Corrija o cadastro e reenvie para nova conferência."}
                </p>
                {e.objeto_tipo === "empresa" && (
                  <CampoDrawer rotulo="E-mail financeiro corrigido" obrigatorio>
                    <Input type="email" value={email ?? emailAtual} maxLength={200} onChange={(ev) => setEmail(ev.target.value)} />
                  </CampoDrawer>
                )}
                <div className="mt-3 flex flex-wrap gap-2">
                  {origem && (
                    <Button variant="outline" render={<Link href={origem.href} />}>
                      {origem.rotulo}
                    </Button>
                  )}
                  <Button
                    disabled={decidir.isPending}
                    onClick={() =>
                      decidir.mutate({
                        acao: "reenviar",
                        motivo: null,
                        revisao: e.objeto_revisao,
                        ...(e.objeto_tipo === "empresa" ? { email_financeiro: emailInformado() } : {}),
                      })
                    }
                  >
                    Reenviar para revisão
                  </Button>
                </div>
              </section>
            )}

            {(podeReprocessar || podeAtribuir) && (
              <section className="mt-6 rounded-[10px] border border-amber/40 p-4">
                <h3 className="font-bold">Exceção: entrada sem tratamento automático</h3>
                <p className="mt-1 text-sm text-muted">A entrada e o histórico foram preservados. Ajuste o fluxo e tente novamente, ou indique quem assume.</p>
                {podeAtribuir && (
                  <CampoDrawer rotulo="Quem assume">
                    <NativeSelect value={atribuirA} onChange={(ev) => setAtribuirA(ev.target.value)}>
                      <option value="">Escolha</option>
                      {pessoasAtribuir.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.nome ?? `Pessoa #${p.id}`}
                        </option>
                      ))}
                    </NativeSelect>
                  </CampoDrawer>
                )}
                <div className="mt-3 flex flex-wrap gap-2">
                  {podeReprocessar && (
                    <Button variant="outline" disabled={decidir.isPending} onClick={() => decidir.mutate({ acao: "reprocessar", motivo: null, revisao: e.objeto_revisao })}>
                      Tentar novamente
                    </Button>
                  )}
                  {podeAtribuir && (
                    <Button
                      disabled={decidir.isPending || !atribuirA}
                      onClick={() => decidir.mutate({ acao: "atribuir", motivo: null, revisao: e.objeto_revisao, responsavel_id: Number(atribuirA) })}
                    >
                      Atribuir responsável
                    </Button>
                  )}
                </div>
              </section>
            )}

            <h3 className="mt-7 mb-2 font-bold">Tarefas geradas</h3>
            {e.tarefas.length === 0 ? (
              <p className="text-sm text-muted">Nenhuma tarefa gerada até aqui.</p>
            ) : (
              <ul className="space-y-2">
                {e.tarefas.map((t) => (
                  <li key={t.id} className="flex flex-wrap items-center justify-between gap-3 rounded-[9px] border border-line p-3">
                    <div className="min-w-0">
                      <p className="font-semibold">{t.assunto}</p>
                      <p className="text-xs text-muted">
                        {t.responsavel_nome ?? "—"} · <span className="num">{data(t.prazo)}</span> · {t.status === "concluida" ? "Concluída" : "Pendente"}
                      </p>
                      {t.playbook_versao_id != null && (
                        <p className="mt-1 text-xs text-primary">Roteiro de apoio indicado{t.exige_consulta ? " · consulta exigida antes de concluir" : ""}</p>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {t.playbook_versao_id != null && (
                        <Button size="sm" variant="outline" onClick={() => setRoteiro(t)}>
                          <BookOpenCheck /> Consultar playbook
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        render={<Link href={t.modulo === "financeiro" ? `/financeiro/tarefas?id=${t.id}` : `/comercial/atividades?id=${t.id}`} />}
                      >
                        Abrir tarefa
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-5 flex flex-wrap gap-2">
              {origem && (
                <Button variant="outline" render={<Link href={origem.href} />}>
                  {origem.rotulo}
                </Button>
              )}
              <Button variant="outline" render={<Link href={e.modulo === "financeiro" ? "/financeiro/tarefas" : "/comercial/atividades"} />}>
                Ver atividades do módulo
              </Button>
            </div>

            <h3 className="mt-7 mb-2 font-bold">Histórico desta execução</h3>
            <ol className="space-y-3 border-l-2 border-line pl-4">
              {e.historico.map((h, i) => (
                <li key={`${h.quando}-${i}`}>
                  <span className="text-xs text-muted">
                    {dataHora(h.quando)} · {h.usuario_nome ?? "FlicSales · automático"}
                  </span>
                  <p className="text-sm">{h.texto || h.acao}</p>
                </li>
              ))}
            </ol>
            <p className="mt-5 text-xs text-muted">Regras da versão {e.fluxo_versao} do fluxo. Solicitações em andamento preservam a configuração com que começaram.</p>
          </>
        )}
      </Drawer>
      <ConsultaPlaybook aberto={roteiro != null} onFechar={() => setRoteiro(null)} atividadeId={roteiro?.id ?? null} origem="fluxo" />
    </>
  );
}
