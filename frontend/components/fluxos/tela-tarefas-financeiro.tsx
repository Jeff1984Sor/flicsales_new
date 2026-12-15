"use client";

/**
 * Financeiro › Tarefas: trabalho do Financeiro gerado pelos fluxos (programar pagamento, revisar cobrança…) ou criado
 * à mão, sempre ligado ao título. Filtros situação/responsável, Exportar CSV, ficha no drawer com Concluir e
 * atalhos para o título e para a execução do fluxo. `?id=<tarefa>` abre a ficha direto.
 * Concluir a tarefa não mexe no saldo: o título só muda com uma baixa própria.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListChecks } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { Anexos } from "@/components/flic/anexos";
import { BarraFiltros } from "@/components/flic/barra-filtros";
import { DataTable, type Coluna } from "@/components/flic/data-table";
import { Dinheiro } from "@/components/flic/dinheiro";
import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { NativeSelect } from "@/components/flic/form";
import { PageHeader } from "@/components/flic/page-header";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data, dataHora } from "@/lib/format";
import type { TarefaFinanceira } from "@/lib/tipos-fluxos";
import type { UsuarioOpcao } from "@/lib/tipos-orquestracao";
import type { Pagina } from "@/lib/types";


type Situacao = "pendente" | "atrasada" | "concluida" | "todas";

function linkTitulo(t: TarefaFinanceira) {
  return t.titulo_id ? `/financeiro/${t.titulo_direcao === "pagar" ? "pagar" : "receber"}?titulo=${t.titulo_id}` : null;
}

export function TelaTarefasFinanceiro() {
  const { pode, usuario } = useAuth();
  const qc = useQueryClient();
  const params = useSearchParams();
  const pessoas = useQuery({
    queryKey: ["usuarios-opcoes"],
    queryFn: () => api.get<UsuarioOpcao[]>("/config/usuarios/opcoes"),
    staleTime: 60_000,
    meta: { silencioso: true },
  });
  const podeEditar = pode("financeiro.titulos.editar");

  const [q, setQ] = useState("");
  const [situacao, setSituacao] = useState<Situacao>("pendente");
  const [responsavel, setResponsavel] = useState<string>("");
  const [selId, setSelId] = useState<number | null>(() => {
    const p = Number(params.get("id"));
    return Number.isInteger(p) && p > 0 ? p : null;
  });
  const [resultado, setResultado] = useState("");

  const lista = useQuery({
    queryKey: ["financeiro", "tarefas", situacao, responsavel],
    queryFn: () =>
      api.get<Pagina<TarefaFinanceira>>("/financeiro/tarefas", {
        situacao,
        responsavel_id: responsavel ? Number(responsavel) : undefined,
        por_pagina: 200,
      }),
  });

  const itens = useMemo(() => {
    const termo = q.trim().toLowerCase();
    const todos = lista.data?.itens ?? [];
    if (!termo) return todos;
    return todos.filter((t) => [t.assunto, t.empresa_nome, t.titulo_descricao, t.responsavel_nome].some((x) => x?.toLowerCase().includes(termo)));
  }, [lista.data, q]);

  const sel = (lista.data?.itens ?? []).find((t) => t.id === selId) ?? null;
  // link direto (?id=) para tarefa fora do filtro atual: procura entre todas
  const detalhe = useQuery({
    queryKey: ["financeiro", "tarefas", "todas-para-link", selId],
    queryFn: () => api.get<Pagina<TarefaFinanceira>>("/financeiro/tarefas", { situacao: "todas", por_pagina: 200 }),
    enabled: selId != null && !sel && !lista.isPending,
    select: (r) => r.itens.find((t) => t.id === selId) ?? null,
  });
  const atual = sel ?? detalhe.data ?? null;

  const concluir = useMutation({
    mutationFn: (t: TarefaFinanceira) => api.post<TarefaFinanceira>(`/financeiro/tarefas/${t.id}/concluir`, { resultado: resultado.trim() || null }),
    onSuccess: () => {
      notificar("Tarefa concluída. O título continua com o mesmo saldo até uma baixa.");
      setResultado("");
      void qc.invalidateQueries({ queryKey: ["financeiro", "tarefas"] });
      void qc.invalidateQueries({ queryKey: ["fluxos"] });
    },
  });

  const colunas: Coluna<TarefaFinanceira>[] = [
    {
      id: "assunto",
      titulo: "Tarefa",
      celula: (t) => (
        <>
          <strong>{t.assunto}</strong>
          {t.fluxo_nome && <p className="text-muted">Fluxo: {t.fluxo_nome}</p>}
        </>
      ),
    },
    {
      id: "titulo",
      titulo: "Título",
      celula: (t) =>
        t.titulo_id ? (
          <>
            {t.empresa_nome ?? "—"}
            <p className="text-muted">{t.titulo_descricao ?? `#${t.titulo_id}`}</p>
          </>
        ) : (
          <span className="text-muted">—</span>
        ),
    },
    { id: "saldo", titulo: "Saldo do título", alinhar: "direita", celula: (t) => <Dinheiro valor={t.titulo_saldo} /> },
    { id: "resp", titulo: "Responsável", celula: (t) => t.responsavel_nome ?? "—" },
    {
      id: "prazo",
      titulo: "Prazo",
      celula: (t) => <span className={t.atrasada ? "num text-amber-ink" : "num"}>{data(t.prazo)}</span>,
    },
    {
      id: "sit",
      titulo: "Situação",
      celula: (t) =>
        t.status === "concluida" ? (
          <Etiqueta tom="green">Concluída</Etiqueta>
        ) : t.atrasada ? (
          <Etiqueta tom="amber">Atrasada</Etiqueta>
        ) : (
          <Etiqueta tom="azul">Pendente</Etiqueta>
        ),
    },
  ];

  return (
    <>
      <PageHeader titulo="Tarefas" descricao="O trabalho do Financeiro, ligado a cada título. Concluir uma tarefa não muda o saldo." />
      <BarraFiltros
        busca={{ valor: q, onChange: setQ, placeholder: "Buscar tarefa, empresa ou título" }}
        chips={{
          opcoes: [
            { valor: "pendente", rotulo: "Pendentes" },
            { valor: "atrasada", rotulo: "Atrasadas" },
            { valor: "concluida", rotulo: "Concluídas" },
            { valor: "todas", rotulo: "Todas" },
          ],
          valor: situacao,
          onChange: (v) => setSituacao(v as Situacao),
        }}
        exportar={{
          nome: "tarefas-financeiro",
          linhas: itens,
          colunas: [
            { titulo: "Tarefa", valor: (t) => t.assunto },
            { titulo: "Empresa", valor: (t) => t.empresa_nome ?? "" },
            { titulo: "Título", valor: (t) => t.titulo_descricao ?? "" },
            { titulo: "Saldo", valor: (t) => t.titulo_saldo ?? "" },
            { titulo: "Responsável", valor: (t) => t.responsavel_nome ?? "" },
            { titulo: "Prazo", valor: (t) => data(t.prazo) },
            { titulo: "Situação", valor: (t) => (t.status === "concluida" ? "Concluída" : "Pendente") },
            { titulo: "Fluxo", valor: (t) => t.fluxo_nome ?? "" },
          ],
        }}
      >
        <div className="w-full sm:w-56">
          <NativeSelect aria-label="Responsável" value={responsavel} onChange={(e) => setResponsavel(e.target.value)}>
            <option value="">Todos os responsáveis</option>
            {usuario && <option value={usuario.id}>Minhas tarefas</option>}
            {(pessoas.data ?? [])
              .filter((p) => p.id !== usuario?.id)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nome}
                </option>
              ))}
          </NativeSelect>
        </div>
      </BarraFiltros>

      <DataTable
        colunas={colunas}
        linhas={itens}
        chave={(t) => t.id}
        onLinha={(t) => {
          setResultado("");
          setSelId(t.id);
        }}
        carregando={lista.isPending}
        vazio={{
          icone: ListChecks,
          titulo: situacao === "pendente" ? "Nenhuma tarefa pendente." : "Nenhuma tarefa encontrada.",
          descricao: "As tarefas criadas pelos fluxos de trabalho do Financeiro aparecem aqui.",
        }}
      />

      <Drawer
        aberto={selId != null}
        onFechar={() => setSelId(null)}
        eyebrow="FLICSALES / CONTEXTO"
        rotulo="TAREFA / FINANCEIRO"
        titulo={atual?.assunto ?? "Tarefa"}
        rodape={
          atual && atual.status === "pendente" && podeEditar ? (
            <Button disabled={concluir.isPending} onClick={() => concluir.mutate(atual)}>
              Concluir tarefa
            </Button>
          ) : undefined
        }
      >
        {atual && (
          <>
            <dl className="grid grid-cols-[minmax(120px,34%)_1fr] gap-x-4 gap-y-2.5 text-sm">
              <dt className="text-muted">Situação</dt>
              <dd>{atual.status === "concluida" ? "Concluída" : "Pendente"}</dd>
              <dt className="text-muted">Responsável</dt>
              <dd>{atual.responsavel_nome ?? "—"}</dd>
              <dt className="text-muted">Prazo</dt>
              <dd className="num">{data(atual.prazo)}</dd>
              <dt className="text-muted">Título financeiro</dt>
              <dd>
                {atual.titulo_id ? (
                  <>
                    {atual.empresa_nome ?? "—"} · {atual.titulo_descricao ?? `#${atual.titulo_id}`}
                    {atual.titulo_saldo != null && (
                      <span className="block text-xs text-muted">
                        Saldo <Dinheiro valor={atual.titulo_saldo} />
                      </span>
                    )}
                  </>
                ) : (
                  "—"
                )}
              </dd>
              <dt className="text-muted">Fluxo de trabalho</dt>
              <dd>
                {atual.fluxo_execucao_id ? `${atual.fluxo_nome ?? "Fluxo"} · execução #${atual.fluxo_execucao_id}${atual.fluxo_versao ? ` · versão ${atual.fluxo_versao}` : ""}` : "Criada à mão"}
              </dd>
              {atual.objetivo && (
                <>
                  <dt className="text-muted">Objetivo</dt>
                  <dd>{atual.objetivo}</dd>
                </>
              )}
              {atual.status === "concluida" && (
                <>
                  <dt className="text-muted">Conclusão</dt>
                  <dd>
                    {atual.concluida_por_nome ?? "—"} · {dataHora(atual.concluida_em)}
                    {atual.resultado && <span className="block text-muted">{atual.resultado}</span>}
                  </dd>
                </>
              )}
            </dl>

            <div className="mt-5 flex flex-wrap gap-2">
              {linkTitulo(atual) && (
                <Button variant="outline" render={<Link href={linkTitulo(atual)!} />}>
                  Abrir título
                </Button>
              )}
              {atual.fluxo_execucao_id && (
                <Button variant="outline" render={<Link href={`/nucleo/fluxos?execucao=${atual.fluxo_execucao_id}`} />}>
                  Acompanhar fluxo
                </Button>
              )}
            </div>

            {atual.status === "pendente" && podeEditar && (
              <CampoDrawer rotulo="Resultado da conclusão" className="mt-6" dica="Opcional. Fica no histórico da tarefa.">
                <Textarea value={resultado} onChange={(e) => setResultado(e.target.value)} rows={3} maxLength={1000} />
              </CampoDrawer>
            )}
            <Anexos objeto="tarefa" id={atual.id} className="mt-6" />
            <p className="mt-5 rounded-[9px] bg-subtle p-3 text-xs text-muted">
              A tarefa organiza o acompanhamento. O saldo e o caixa só mudam com uma baixa gerencial no título.
            </p>
          </>
        )}
      </Drawer>
    </>
  );
}
