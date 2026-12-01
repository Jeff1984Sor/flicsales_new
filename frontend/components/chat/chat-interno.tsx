"use client";

/**
 * Chat interno (rota `/chat`, item "Chat interno" de todos os módulos): lista de conversas à esquerda (busca, não
 * lidas, "+ Nova conversa") e a conversa aberta à direita. No celular mostra uma coisa de cada vez.
 * `abas` (opcional) aparece logo abaixo do cabeçalho. Fora desta tela, as conversas abrem no messenger flutuante.
 */
import { MessagesSquare, Search, Users } from "lucide-react";
import { useMemo, useState } from "react";

import { EmptyState } from "@/components/flic/empty-state";
import { useAtalhoNovo } from "@/components/flic/eventos";
import { PageHeader } from "@/components/flic/page-header";
import { UserAvatar } from "@/components/flic/user-avatar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ConversaChat } from "@/lib/tipos-chat";
import { cn } from "@/lib/utils";

import { quando, useConversas } from "./dados";
import { NovaConversaDrawer } from "./nova-conversa";
import { nomeConversa, PainelConversa } from "./painel-conversa";

const normal = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();

export function ChatInterno({ abas }: { abas?: React.ReactNode }) {
  const { data: conversas, isPending } = useConversas();
  const [q, setQ] = useState("");
  const [soNaoLidas, setSoNaoLidas] = useState(false);
  const [selId, setSelId] = useState<number | null>(null);
  const [nova, setNova] = useState(false);
  // conversa recém-criada que a lista ainda não trouxe
  const [recente, setRecente] = useState<ConversaChat | null>(null);
  useAtalhoNovo(() => setNova(true));

  const lista = useMemo(() => conversas ?? [], [conversas]);
  const visiveis = useMemo(() => {
    const t = normal(q.trim());
    return lista.filter(
      (c) =>
        (!soNaoLidas || c.nao_lidas > 0) &&
        (!t || normal(`${nomeConversa(c)} ${c.participantes.map((p) => p.nome).join(" ")} ${c.ultima_mensagem?.texto ?? ""}`).includes(t)),
    );
  }, [lista, q, soNaoLidas]);
  const sel = lista.find((c) => c.id === selId) ?? (recente?.id === selId ? recente : null);
  const totalNaoLidas = lista.reduce((s, c) => s + c.nao_lidas, 0);

  return (
    <>
      <PageHeader
        titulo="Chat interno"
        descricao="Converse com a equipe sem perder o contexto do negócio."
        acao={<Button onClick={() => setNova(true)}>+ Nova conversa</Button>}
      />
      {abas}
      <div className="grid h-[calc(100dvh-260px)] min-h-[460px] overflow-hidden rounded-[10px] border border-line bg-surface md:grid-cols-[300px_1fr] lg:grid-cols-[340px_1fr]">
        <aside className={cn("min-h-0 flex-col border-line md:flex md:border-r", sel ? "hidden" : "flex")} aria-label="Conversas">
          <div className="space-y-2 border-b border-line p-3">
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar conversa" className="pl-9" aria-label="Buscar conversa" />
            </div>
            <div className="flex gap-1.5" role="group" aria-label="Filtro">
              {(
                [
                  [false, "Todas"],
                  [true, totalNaoLidas > 0 ? `Não lidas · ${totalNaoLidas}` : "Não lidas"],
                ] as const
              ).map(([v, rotulo]) => (
                <button
                  key={String(v)}
                  type="button"
                  aria-pressed={soNaoLidas === v}
                  onClick={() => setSoNaoLidas(v)}
                  className={cn(
                    "rounded-[7px] border px-3 py-1.5 text-xs transition",
                    soNaoLidas === v ? "border-primary bg-primary font-semibold text-primary-foreground" : "border-line bg-surface hover:border-primary",
                  )}
                >
                  {rotulo}
                </button>
              ))}
            </div>
          </div>
          <ul className="min-h-0 flex-1 overflow-y-auto">
            {isPending ? (
              <li className="p-4 text-sm text-muted">Carregando…</li>
            ) : visiveis.length === 0 ? (
              <li className="p-4 text-sm text-muted">{lista.length === 0 ? "Nenhuma conversa ainda." : "Nada encontrado."}</li>
            ) : (
              visiveis.map((c) => (
                <li key={c.id}>
                  <ItemConversa c={c} ativa={c.id === selId} onClick={() => setSelId(c.id)} />
                </li>
              ))
            )}
          </ul>
        </aside>
        <div className={cn("min-h-0 md:block", sel ? "block" : "hidden")}>
          {sel ? (
            <PainelConversa
              key={sel.id}
              conversa={sel}
              onVoltar={() => setSelId(null)}
              aoSair={() => {
                setSelId(null);
                setRecente(null);
              }}
            />
          ) : (
            <div className="grid h-full place-items-center">
              <EmptyState
                icone={MessagesSquare}
                titulo="Escolha uma conversa."
                descricao="Ou comece uma nova com uma pessoa, um grupo ou uma equipe."
                acao={
                  <Button variant="outline" onClick={() => setNova(true)}>
                    + Nova conversa
                  </Button>
                }
              />
            </div>
          )}
        </div>
      </div>
      <p className="mt-3 text-xs text-muted">Conversas internas não são enviadas a clientes e não são lidas pela IA. Nada é apagado.</p>

      <NovaConversaDrawer
        aberto={nova}
        onFechar={() => setNova(false)}
        aoCriar={(c) => {
          setRecente(c);
          setSelId(c.id);
        }}
      />
    </>
  );
}

export function ItemConversa({ c, ativa, onClick }: { c: ConversaChat; ativa: boolean; onClick: () => void }) {
  const nome = nomeConversa(c);
  const um = c.ultima_mensagem;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={ativa ? "true" : undefined}
      className={cn(
        "flex w-full items-center gap-3 border-b border-line px-3 py-3 text-left transition-colors",
        ativa ? "bg-tint shadow-[inset_3px_0_var(--accent)]" : "hover:bg-subtle",
      )}
    >
      {c.tipo === "grupo" ? (
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-sidebar text-accent" aria-hidden>
          <Users className="size-4" />
        </span>
      ) : (
        <UserAvatar nome={nome} className="size-9 shrink-0" />
      )}
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline gap-2">
          <span className={cn("min-w-0 flex-1 truncate text-sm", c.nao_lidas > 0 ? "font-bold" : "font-medium")}>{nome}</span>
          {um && <span className="shrink-0 font-mono text-[10px] text-muted">{quando(um.criado_em)}</span>}
        </span>
        <span className="flex items-center gap-2">
          <span className="min-w-0 flex-1 truncate text-xs text-muted">
            {um ? `${c.tipo === "grupo" && um.autor_nome ? `${um.autor_nome.split(" ")[0]}: ` : ""}${um.texto}` : "Sem mensagens"}
          </span>
          {c.nao_lidas > 0 && (
            <span
              className="grid h-[18px] min-w-[18px] shrink-0 place-items-center rounded-full bg-primary px-1.5 font-mono text-[10px] font-bold text-primary-foreground"
              aria-label={`${c.nao_lidas} não lidas`}
            >
              {c.nao_lidas > 99 ? "99+" : c.nao_lidas}
            </span>
          )}
        </span>
      </span>
    </button>
  );
}
