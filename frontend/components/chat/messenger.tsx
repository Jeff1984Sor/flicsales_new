"use client";

/**
 * Messenger flutuante do Chat interno (montado no shell, some na tela `/chat`).
 *  - Botão redondo no rodapé, no lado ESQUERDO da área de conteúdo (logo à direita da lateral escura), com o contador
 *    de não lidas (GET /comercial/chat/nao-lidas a cada 30 s).
 *  - Clique abre a lista de conversas (atualiza a cada 5 s só enquanto está aberta), "+ Nova conversa" e "Abrir chat".
 *  - Escolher uma conversa abre uma janelinha encaixada no rodapé, à direita do botão: minimizável, até 3 lado a lado
 *    (a 4ª fecha a mais antiga). As janelas acompanham a navegação; mensagens atualizam a cada 5 s só com a janela
 *    aberta (minimizada não consulta). No celular aparece só a última janela.
 *  - `abrirNoMessenger(conversa)` abre uma conversa de qualquer tela.
 */
import { ChevronDown, ChevronUp, Maximize2, MessagesSquare, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { UserAvatar } from "@/components/flic/user-avatar";
import { Button } from "@/components/ui/button";
import type { ConversaChat } from "@/lib/tipos-chat";
import { cn } from "@/lib/utils";

import { ItemConversa } from "./chat-interno";
import { useConversas, useNaoLidas } from "./dados";
import { NovaConversaDrawer } from "./nova-conversa";
import { nomeConversa, PainelConversa } from "./painel-conversa";

const MAX_JANELAS = 3;
const EVENTO = "flic:messenger-abrir";

/** Abre uma conversa numa janela do messenger flutuante (de qualquer tela). */
export function abrirNoMessenger(conversa: ConversaChat) {
  window.dispatchEvent(new CustomEvent<ConversaChat>(EVENTO, { detail: conversa }));
}

interface Janela {
  conversa: ConversaChat;
  minimizada: boolean;
}

function ListaConversas({ onEscolher, onNova, onFechar }: { onEscolher: (c: ConversaChat) => void; onNova: () => void; onFechar: () => void }) {
  // montada só com a lista aberta: o polling de 5 s para quando ela fecha
  const { data, isPending } = useConversas();
  const lista = data ?? [];
  return (
    <div
      role="dialog"
      aria-label="Conversas"
      className="card-surface pointer-events-auto flex max-h-[min(70dvh,520px)] w-[min(340px,calc(100vw-24px))] flex-col overflow-hidden shadow-[0_10px_40px_color-mix(in_oklab,var(--ink)_18%,transparent)]"
    >
      <div className="flex items-center gap-2 border-b border-line px-3 py-2.5">
        <strong className="flex-1 text-sm">Chat interno</strong>
        <Button size="sm" variant="outline" onClick={onNova}>
          + Nova
        </Button>
        <Button size="icon-sm" variant="ghost" onClick={onFechar} aria-label="Fechar lista">
          <X />
        </Button>
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto">
        {isPending ? (
          <li className="p-4 text-sm text-muted">Carregando…</li>
        ) : lista.length === 0 ? (
          <li className="p-4 text-sm text-muted">Nenhuma conversa ainda.</li>
        ) : (
          lista.map((c) => (
            <li key={c.id}>
              <ItemConversa c={c} ativa={false} onClick={() => onEscolher(c)} />
            </li>
          ))
        )}
      </ul>
      <Link href="/chat" onClick={onFechar} className="border-t border-line px-3 py-2.5 text-center text-xs font-medium text-primary hover:underline">
        Abrir o chat em tela cheia
      </Link>
    </div>
  );
}

function JanelaConversa({
  janela,
  ultima,
  onAlternar,
  onFechar,
}: {
  janela: Janela;
  ultima: boolean;
  onAlternar: () => void;
  onFechar: () => void;
}) {
  const { conversa, minimizada } = janela;
  const nome = nomeConversa(conversa);
  const fechar = (
    <Button size="icon-sm" variant="ghost" onClick={onFechar} aria-label={`Fechar conversa com ${nome}`} title="Fechar">
      <X />
    </Button>
  );
  return (
    <section
      aria-label={`Conversa: ${nome}`}
      className={cn(
        "pointer-events-auto flex w-[min(320px,calc(100vw-84px))] shrink-0 flex-col overflow-hidden rounded-t-[10px] border border-b-0 border-line bg-surface shadow-[0_-6px_30px_color-mix(in_oklab,var(--ink)_16%,transparent)]",
        !ultima && "hidden md:flex",
        minimizada ? "h-11" : "h-[min(440px,70dvh)]",
      )}
    >
      {minimizada ? (
        <div className="flex h-11 items-center gap-2 px-3">
          <button type="button" onClick={onAlternar} className="flex min-w-0 flex-1 items-center gap-2 text-left" aria-label={`Abrir conversa com ${nome}`}>
            <UserAvatar nome={nome} className="size-6" textoClassName="text-[10px]" />
            <span className="truncate text-sm font-semibold">{nome}</span>
          </button>
          <Button size="icon-sm" variant="ghost" onClick={onAlternar} aria-label="Abrir" title="Abrir">
            <ChevronUp />
          </Button>
          {fechar}
        </div>
      ) : (
        <PainelConversa
          compacto
          conversa={conversa}
          onVoltar={onAlternar}
          aoSair={onFechar}
          acoes={
            <>
              <Button size="icon-sm" variant="ghost" onClick={onAlternar} aria-label="Minimizar" title="Minimizar">
                <ChevronDown />
              </Button>
              {fechar}
            </>
          }
        />
      )}
    </section>
  );
}

export function Messenger() {
  const pathname = usePathname();
  const naChat = pathname === "/chat" || pathname.startsWith("/chat/");
  const { data } = useNaoLidas(true);
  const total = data?.total ?? 0;
  const [listaAberta, setListaAberta] = useState(false);
  const [nova, setNova] = useState(false);
  const [janelas, setJanelas] = useState<Janela[]>([]);
  const raiz = useRef<HTMLDivElement>(null);

  const abrir = useCallback((c: ConversaChat) => {
    setListaAberta(false);
    setJanelas((js) => {
      const ja = js.find((j) => j.conversa.id === c.id);
      if (ja) return js.map((j) => (j.conversa.id === c.id ? { conversa: c, minimizada: false } : j));
      return [...js, { conversa: c, minimizada: false }].slice(-MAX_JANELAS);
    });
  }, []);

  // abrir de outras telas
  useEffect(() => {
    const on = (e: Event) => abrir((e as CustomEvent<ConversaChat>).detail);
    window.addEventListener(EVENTO, on);
    return () => window.removeEventListener(EVENTO, on);
  }, [abrir]);

  // clique fora fecha a lista
  useEffect(() => {
    if (!listaAberta) return;
    const on = (e: MouseEvent) => {
      if (raiz.current && !raiz.current.contains(e.target as Node)) setListaAberta(false);
    };
    document.addEventListener("mousedown", on);
    return () => document.removeEventListener("mousedown", on);
  }, [listaAberta]);

  if (naChat) return null;

  return (
    <>
      <div
        ref={raiz}
        className="pointer-events-none fixed bottom-0 left-3 z-[35] flex items-end gap-3 md:left-[248px] no-print"
        aria-label="Messenger do Chat interno"
      >
        <div className="relative mb-4 shrink-0">
          {listaAberta && (
            <div className="absolute bottom-[60px] left-0">
              <ListaConversas
                onEscolher={abrir}
                onNova={() => {
                  setListaAberta(false);
                  setNova(true);
                }}
                onFechar={() => setListaAberta(false)}
              />
            </div>
          )}
          <button
            type="button"
            onClick={() => setListaAberta((v) => !v)}
            aria-expanded={listaAberta}
            aria-label={total > 0 ? `Chat interno: ${total} não lidas` : "Chat interno"}
            title="Chat interno"
            className="pointer-events-auto relative grid size-12 place-items-center rounded-full bg-primary text-primary-foreground shadow-[0_6px_24px_color-mix(in_oklab,var(--primary)_40%,transparent)] transition hover:scale-105"
          >
            <MessagesSquare className="size-5" />
            {total > 0 && (
              <span className="absolute -top-1 -right-1 grid h-[20px] min-w-[20px] place-items-center rounded-full bg-accent px-1.5 font-mono text-[10px] font-bold text-ink">
                {total > 99 ? "99+" : total}
              </span>
            )}
          </button>
        </div>
        {janelas.map((j, i) => (
          <JanelaConversa
            key={j.conversa.id}
            janela={j}
            ultima={i === janelas.length - 1}
            onAlternar={() => setJanelas((js) => js.map((x) => (x.conversa.id === j.conversa.id ? { ...x, minimizada: !x.minimizada } : x)))}
            onFechar={() => setJanelas((js) => js.filter((x) => x.conversa.id !== j.conversa.id))}
          />
        ))}
        {janelas.length > 0 && (
          <Link
            href="/chat"
            className="pointer-events-auto mb-4 hidden size-8 shrink-0 place-items-center rounded-full border border-line bg-surface text-muted transition hover:border-primary hover:text-primary md:grid"
            aria-label="Abrir o chat em tela cheia"
            title="Abrir o chat em tela cheia"
          >
            <Maximize2 className="size-3.5" />
          </Link>
        )}
      </div>
      <NovaConversaDrawer aberto={nova} onFechar={() => setNova(false)} aoCriar={abrir} />
    </>
  );
}
