"use client";

import { useQuery } from "@tanstack/react-query";
import { CalendarCheck, CalendarDays } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { AtividadeForm } from "@/components/comercial/atividade-form";
import { CHAVE, hora, useUsuarios } from "@/components/comercial/dados";
import { BarraFiltros } from "@/components/flic/barra-filtros";
import { type Coluna, DataTable } from "@/components/flic/data-table";
import { Drawer } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { useAtalhoNovo } from "@/components/flic/eventos";
import { NativeSelect } from "@/components/flic/form";
import { PageHeader } from "@/components/flic/page-header";
import { useConcluirAtividade } from "@/components/playbooks/concluir-atividade";
import { ConsultaPlaybook } from "@/components/playbooks/consulta-playbook";
import { RoteiroDaTarefa, temRoteiro } from "@/components/playbooks/roteiro-tarefa";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data } from "@/lib/format";
import { type Atividade, type ResponsaveisAtividades, rotuloTipoAtividade, TIPOS_ATIVIDADE } from "@/lib/tipos-comercial";
import type { Integracao } from "@/lib/tipos-orquestracao";

const CHIPS = [
  { valor: "todos", rotulo: "Todos" },
  ...TIPOS_ATIVIDADE.map((t) => ({ valor: t.valor, rotulo: t.rotulo })),
  { valor: "concluida", rotulo: "Concluída" },
  { valor: "pendente", rotulo: "Pendente" },
  { valor: "atrasadas", rotulo: "Atrasadas" },
];

/** Agendas mostradas no painel "Agenda e sincronização" (Calendly ainda sem conector). */
const AGENDAS: { tipo: Integracao["tipo"] | "calendly"; nome: string }[] = [
  { tipo: "google_calendar", nome: "Google Calendar" },
  { tipo: "outlook", nome: "Outlook" },
  { tipo: "calendly", nome: "Calendly" },
];

/** Quem o usuário pode filtrar: a rota de responsáveis; sem ela, a lista de usuários (o servidor filtra a visão). */
function useResponsaveis(): ResponsaveisAtividades {
  const r = useQuery({
    queryKey: [CHAVE, "atividades", "responsaveis"],
    queryFn: () => api.get<ResponsaveisAtividades>("/comercial/atividades/responsaveis"),
    staleTime: 5 * 60_000,
    retry: false,
    meta: { silencioso: true },
  });
  const { data: usuarios } = useUsuarios();
  return r.data ?? { todos: true, usuarios: usuarios ?? [] };
}

export default function AtividadesPage() {
  const { pode, podeVer } = useAuth();
  const editar = pode("comercial.atividades.editar");
  const [q, setQ] = useState("");
  const [chip, setChip] = useState("todos");
  const [responsavel, setResponsavel] = useState("");
  const [agenda, setAgenda] = useState(false);
  const responsaveis = useResponsaveis();
  const [form, setForm] = useState<{ aberto: boolean; atividade: Atividade | null }>({ aberto: false, atividade: null });
  const [roteiro, setRoteiro] = useState<Atividade | null>(null);
  useAtalhoNovo(() => editar && setForm({ aberto: true, atividade: null }));

  const filtro = {
    q,
    tipo: TIPOS_ATIVIDADE.some((t) => t.valor === chip) ? chip : undefined,
    status: chip === "concluida" || chip === "pendente" ? chip : undefined,
    atrasadas: chip === "atrasadas" ? true : undefined,
    responsavel_id: responsavel ? Number(responsavel) : undefined,
  };
  const { data: lista, isPending } = useQuery({
    queryKey: [CHAVE, "atividades", filtro],
    queryFn: () => api.get<Atividade[]>("/comercial/atividades", filtro),
  });

  // consulta exigida e pendente: o servidor recusa e o roteiro da tarefa abre com a mensagem
  const concluir = useConcluirAtividade();

  const colunas: Coluna<Atividade>[] = [
    {
      id: "atividade",
      titulo: "Atividade",
      celula: (a) => (
        <>
          <strong>{a.assunto}</strong>
          <p className="text-muted">
            {a.empresa_nome ?? "Sem empresa vinculada"}
            {a.oportunidade_titulo ? ` · ${a.oportunidade_titulo}` : ""}
          </p>
          {temRoteiro(a) && (
            <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-primary">
              <span>
                Playbook: {a.playbook_nome ?? "roteiro da etapa"} · v{a.playbook_versao ?? 1}
              </span>
              {a.consulta_situacao === "confirmada" ? (
                <Etiqueta tom="green">Consulta confirmada</Etiqueta>
              ) : a.exige_consulta ? (
                <Etiqueta tom="amber">Consulta exigida</Etiqueta>
              ) : null}
              <button
                type="button"
                className="font-semibold underline-offset-4 hover:underline"
                onClick={(e) => {
                  e.stopPropagation();
                  setRoteiro(a);
                }}
              >
                Consultar playbook
              </button>
            </p>
          )}
          {a.fluxo_execucao_id && <p className="text-xs text-muted">Workflow: {a.fluxo_nome ?? "fluxo de trabalho"}</p>}
        </>
      ),
    },
    {
      id: "tipo",
      titulo: "Tipo",
      celula: (a) => (
        <>
          {rotuloTipoAtividade(a.tipo)}
          {a.origem !== "manual" && (
            <Etiqueta className="ml-1.5" tom="green">
              {a.origem === "ia" ? "Sugerida pela IA" : "Automação"}
            </Etiqueta>
          )}
        </>
      ),
    },
    { id: "resp", titulo: "Responsável", celula: (a) => a.responsavel_nome ?? "—" },
    {
      id: "prazo",
      titulo: "Prazo",
      celula: (a) => (
        <span className={a.atrasada ? "text-amber-ink" : undefined}>
          {data(a.prazo)}
          {a.hora_inicio && ` · ${hora(a.hora_inicio)}${a.hora_fim ? `–${hora(a.hora_fim)}` : ""}`}
        </span>
      ),
    },
    {
      id: "status",
      titulo: "Status",
      celula: (a) =>
        a.status === "concluida" ? <Etiqueta tom="green">Concluída</Etiqueta> : a.atrasada ? <Etiqueta tom="amber">Atrasada</Etiqueta> : <Etiqueta>Pendente</Etiqueta>,
    },
    {
      id: "cmd",
      titulo: "Comandos",
      alinhar: "direita",
      celula: (a) =>
        editar ? (
          <span className="inline-flex gap-1.5" onClick={(e) => e.stopPropagation()}>
            <Button variant="outline" size="sm" onClick={() => setForm({ aberto: true, atividade: a })}>
              Editar
            </Button>
            {a.status !== "concluida" && (
              <Button variant="outline" size="sm" onClick={() => concluir.concluir(a)} disabled={concluir.pendente}>
                Concluir
              </Button>
            )}
          </span>
        ) : null,
    },
  ];

  return (
    <>
      <PageHeader
        titulo="Atividades"
        descricao="Tarefas, e-mails, ligações, WhatsApp e reuniões no mesmo ambiente."
        acoes={
          <Button variant="outline" onClick={() => setAgenda(true)}>
            <CalendarDays /> Agenda e sincronização
          </Button>
        }
        acao={editar ? <Button onClick={() => setForm({ aberto: true, atividade: null })}>+ Atividade</Button> : undefined}
      />
      <BarraFiltros
        busca={{ valor: q, onChange: setQ, placeholder: "Filtrar atividade ou empresa" }}
        chips={{ opcoes: CHIPS, valor: chip, onChange: setChip }}
        exportar={{
          nome: "atividades",
          linhas: lista ?? [],
          colunas: [
            { titulo: "Assunto", valor: (a) => a.assunto },
            { titulo: "Tipo", valor: (a) => rotuloTipoAtividade(a.tipo) },
            { titulo: "Empresa", valor: (a) => a.empresa_nome ?? "" },
            { titulo: "Oportunidade", valor: (a) => a.oportunidade_titulo ?? "" },
            { titulo: "Responsável", valor: (a) => a.responsavel_nome ?? "" },
            { titulo: "Prazo", valor: (a) => data(a.prazo) },
            { titulo: "Status", valor: (a) => (a.status === "concluida" ? "Concluída" : "Pendente") },
            { titulo: "Playbook", valor: (a) => (temRoteiro(a) ? `${a.playbook_nome ?? ""} · v${a.playbook_versao ?? 1}` : "") },
            { titulo: "Consulta", valor: (a) => (temRoteiro(a) ? (a.consulta_situacao === "confirmada" ? "Confirmada" : "Pendente") : "") },
          ],
        }}
      >
        <NativeSelect aria-label="Responsável" className="w-52" value={responsavel} onChange={(e) => setResponsavel(e.target.value)}>
          {responsaveis.todos ? <option value="">Todos os responsáveis</option> : <option value="">Todos que posso ver</option>}
          {responsaveis.usuarios.map((u) => (
            <option key={u.id} value={u.id}>
              {u.nome}
            </option>
          ))}
        </NativeSelect>
      </BarraFiltros>
      <DataTable
        colunas={colunas}
        linhas={lista}
        chave={(a) => a.id}
        carregando={isPending}
        onLinha={editar ? (a) => setForm({ aberto: true, atividade: a }) : undefined}
        vazio={{ icone: CalendarCheck, titulo: "Nenhuma atividade por aqui.", descricao: "Uma próxima ação visível para cada relacionamento." }}
      />
      <AgendaSincronizacao aberto={agenda} onFechar={() => setAgenda(false)} podeVerIntegracoes={podeVer("orquestracao.integracoes")} />
      <AtividadeForm
        aberto={form.aberto}
        atividade={form.atividade}
        onFechar={() => setForm({ aberto: false, atividade: null })}
        cabecalho={form.atividade ? <RoteiroDaTarefa atividade={form.atividade} /> : undefined}
      />
      <ConsultaPlaybook
        aberto={roteiro != null}
        aplicacaoId={roteiro?.playbook_aplicacao_id ?? null}
        atividadeId={roteiro?.id ?? null}
        onFechar={() => setRoteiro(null)}
      />
      {concluir.painel}
    </>
  );
}

/** Painel estreito à direita: agendas e o estado de cada integração (sem permissão de integrações, só os nomes). */
function AgendaSincronizacao({ aberto, onFechar, podeVerIntegracoes }: { aberto: boolean; onFechar: () => void; podeVerIntegracoes: boolean }) {
  const { data: integracoes, isPending } = useQuery({
    queryKey: ["orquestracao", "integracoes"],
    queryFn: () => api.get<Integracao[]>("/orquestracao/integracoes"),
    enabled: aberto && podeVerIntegracoes,
    meta: { silencioso: true },
  });
  return (
    <Drawer aberto={aberto} onFechar={onFechar} largura="estreito" titulo="Agenda e sincronização">
      <ul className="divide-y divide-line rounded-[8px] border border-line">
        {AGENDAS.map((a) => {
          const i = integracoes?.find((x) => x.tipo === a.tipo);
          return (
            <li key={a.tipo} className="flex items-center justify-between gap-3 px-3 py-3 text-sm">
              <span className="flex items-center gap-2 font-medium">
                <CalendarDays className="size-4 text-muted" aria-hidden />
                {a.nome}
              </span>
              {a.tipo === "calendly" ? (
                <Etiqueta>Sem conector</Etiqueta>
              ) : !podeVerIntegracoes ? null : isPending ? (
                <span className="text-xs text-muted">…</span>
              ) : i?.estado === "conectado" ? (
                <Etiqueta tom="green">Conectada{i.conta ? ` · ${i.conta}` : ""}</Etiqueta>
              ) : i?.estado === "erro" ? (
                <Etiqueta tom="amber">Com erro</Etiqueta>
              ) : (
                <Etiqueta>Não conectada</Etiqueta>
              )}
            </li>
          );
        })}
      </ul>
      {!podeVerIntegracoes && <p className="mt-3 text-xs text-muted">O estado das conexões aparece para quem vê Integrações.</p>}
      <p className="mt-6 text-sm leading-relaxed">Criar atividade não envia mensagens nem convites: o envio depende de um canal conectado.</p>
      <Button variant="outline" className="mt-4" render={<Link href="/nucleo/integracoes" />}>
        Ver integrações
      </Button>
    </Drawer>
  );
}
