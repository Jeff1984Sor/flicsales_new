"use client";

/**
 * Painel de uma conversa do Chat interno: cabeçalho (nome, participantes, ações do grupo), mensagens agrupadas por
 * dia (autor + hora; as suas à direita), "Carregar anteriores" (paginação `antes_de`), caixa de texto
 * (Enter envia · Shift+Enter quebra linha) e "Vincular registro". Atualiza a cada 5 s com a aba visível e marca como
 * lida a última mensagem exibida.
 * `compacto` (janela do messenger flutuante): sem botão de voltar, textos menores; `acoes` entra no fim do cabeçalho.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Link2, Loader2, MessagesSquare, SendHorizontal, Users, X } from "lucide-react";
import Link from "next/link";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";

import { useUsuarios } from "@/components/comercial/dados";
import { ConfirmDialog } from "@/components/flic/confirm-dialog";
import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { EmptyState } from "@/components/flic/empty-state";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { UserAvatar } from "@/components/flic/user-avatar";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type ConversaChat, type MensagemChat, type NovaMensagem, type RegistroEscolhido, rotuloRegistroChat } from "@/lib/tipos-chat";
import { cn } from "@/lib/utils";

import { chaveConversas, chaveNaoLidas, diaDe, horaDe, juntarMensagem, rotuloDia, useCarregarAntigas, useMensagens } from "./dados";
import { VincularRegistroDrawer } from "./vincular-registro";

const LIMITE_TEXTO = 4000;

export function nomeConversa(c: ConversaChat) {
  return c.nome || c.participantes.map((p) => p.nome).join(", ") || "Conversa";
}

export function PainelConversa({
  conversa,
  onVoltar,
  aoSair,
  compacto,
  acoes,
}: {
  conversa: ConversaChat;
  onVoltar: () => void;
  aoSair: () => void;
  compacto?: boolean;
  acoes?: React.ReactNode;
}) {
  const { usuario } = useAuth();
  const qc = useQueryClient();
  const { data: estado, isPending } = useMensagens(conversa.id);
  const { carregar, carregando } = useCarregarAntigas(conversa.id);
  const [texto, setTexto] = useState("");
  const [registro, setRegistro] = useState<RegistroEscolhido | null>(null);
  const [vincular, setVincular] = useState(false);
  const [verParticipantes, setVerParticipantes] = useState(false);
  const fim = useRef<HTMLDivElement>(null);

  const itens = useMemo(() => estado?.itens ?? [], [estado]);
  const ultimoId = itens.at(-1)?.id ?? null;

  // mensagens novas: rola para o fim
  useEffect(() => {
    if (ultimoId != null) fim.current?.scrollIntoView({ block: "end" });
  }, [ultimoId, conversa.id]);

  // marca como lida a última mensagem exibida (só com a aba visível)
  const marcada = useRef<{ conversa: number; ate: number } | null>(null);
  const { mutate: marcarLida } = useMutation({
    mutationFn: (ate_id: number) => api.post<unknown>(`/comercial/chat/conversas/${conversa.id}/lida`, { ate_id }),
    meta: { silencioso: true },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: chaveConversas });
      void qc.invalidateQueries({ queryKey: chaveNaoLidas });
    },
  });
  useEffect(() => {
    if (ultimoId == null || document.visibilityState !== "visible") return;
    const m = marcada.current;
    if (m && m.conversa === conversa.id && m.ate >= ultimoId) return;
    marcada.current = { conversa: conversa.id, ate: ultimoId };
    marcarLida(ultimoId);
  }, [ultimoId, conversa.id, marcarLida]);

  const enviar = useMutation({
    mutationFn: (corpo: NovaMensagem) => api.post<MensagemChat>(`/comercial/chat/conversas/${conversa.id}/mensagens`, corpo),
    onSuccess: (m) => {
      juntarMensagem(qc, conversa.id, m);
      setTexto("");
      setRegistro(null);
      void qc.invalidateQueries({ queryKey: chaveConversas });
    },
  });

  const mandar = () => {
    const t = texto.trim();
    if (!t || enviar.isPending) return;
    if (t.length > LIMITE_TEXTO) {
      notificar(`A mensagem passa de ${LIMITE_TEXTO} caracteres.`);
      return;
    }
    enviar.mutate({ texto: t, registro_tipo: registro?.tipo ?? null, registro_id: registro?.id ?? null });
  };

  // agrupa por dia (no fuso de negócio)
  const dias = useMemo(() => {
    const grupos: { dia: string; mensagens: MensagemChat[] }[] = [];
    for (const m of itens) {
      const dia = diaDe(m.criado_em);
      const g = grupos.at(-1);
      if (g && g.dia === dia) g.mensagens.push(m);
      else grupos.push({ dia, mensagens: [m] });
    }
    return grupos;
  }, [itens]);

  const nome = nomeConversa(conversa);
  const grupo = conversa.tipo === "grupo";

  return (
    <section className="flex h-full min-h-0 flex-col" aria-label={`Conversa: ${nome}`}>
      <header className={cn("flex items-center border-b border-line", compacto ? "gap-2 px-3 py-2" : "gap-3 px-4 py-3")}>
        {!compacto && (
          <Button variant="ghost" size="icon" className="md:hidden" onClick={onVoltar} aria-label="Voltar às conversas">
            <ArrowLeft />
          </Button>
        )}
        {grupo ? (
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-sidebar text-accent" aria-hidden>
            <Users className="size-4" />
          </span>
        ) : (
          <UserAvatar nome={nome} className={compacto ? "size-7" : "size-9"} />
        )}
        <div className="min-w-0 flex-1">
          <h2 className={cn("truncate font-bold", compacto ? "text-sm" : "text-[15px]")}>{nome}</h2>
          <p className="truncate text-xs text-muted">
            {grupo ? `${conversa.participantes.length} participantes · ${conversa.participantes.map((p) => p.nome).join(", ")}` : "Conversa direta"}
          </p>
        </div>
        {grupo &&
          (compacto ? (
            <Button variant="ghost" size="icon-sm" onClick={() => setVerParticipantes(true)} aria-label="Participantes" title="Participantes">
              <Users />
            </Button>
          ) : (
            <Button variant="outline" size="sm" onClick={() => setVerParticipantes(true)}>
              <Users /> Participantes
            </Button>
          ))}
        {acoes}
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3" aria-live="polite">
        {estado?.temMais && (
          <div className="mb-3 text-center">
            <Button variant="outline" size="sm" disabled={carregando} onClick={() => void carregar()}>
              {carregando && <Loader2 className="animate-spin" />}
              Carregar anteriores
            </Button>
          </div>
        )}
        {isPending ? (
          <p className="py-10 text-center text-sm text-muted">Carregando…</p>
        ) : itens.length === 0 ? (
          <EmptyState icone={MessagesSquare} titulo="Nenhuma mensagem ainda." descricao="Escreva a primeira. Dá para vincular uma oportunidade, empresa ou proposta." />
        ) : (
          dias.map((g) => (
            <Fragment key={g.dia}>
              <div className="my-3 flex items-center gap-3" role="separator">
                <span className="h-px flex-1 bg-line" />
                <span className="eyebrow text-[10px]">{rotuloDia(g.dia)}</span>
                <span className="h-px flex-1 bg-line" />
              </div>
              {g.mensagens.map((m, i) => {
                const minha = m.autor_id === usuario?.id;
                const mesmoAutor = i > 0 && g.mensagens[i - 1].autor_id === m.autor_id;
                return (
                  <div key={m.id} className={cn("flex", minha ? "justify-end" : "justify-start", mesmoAutor ? "mt-1" : "mt-3")}>
                    <div
                      className={cn(
                        "max-w-[78%] rounded-[10px] border px-3 py-2 text-sm",
                        minha ? "border-primary/30 bg-tint" : "border-line bg-surface",
                      )}
                    >
                      {!mesmoAutor && (
                        <p className="mb-0.5 text-xs font-semibold">
                          {minha ? "Você" : (m.autor_nome ?? "Usuário")}
                        </p>
                      )}
                      <p className="break-words whitespace-pre-wrap">{m.texto}</p>
                      {m.registro && (
                        <p className="mt-1.5">
                          {m.registro.href ? (
                            <Link href={m.registro.href} className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
                              <Link2 className="size-3.5" aria-hidden />
                              {rotuloRegistroChat(m.registro.tipo)}: {m.registro.rotulo}
                            </Link>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-xs text-muted">
                              <Link2 className="size-3.5" aria-hidden />
                              {rotuloRegistroChat(m.registro.tipo)}: {m.registro.rotulo}
                            </span>
                          )}
                        </p>
                      )}
                      <p className="mt-0.5 text-right font-mono text-[10px] text-muted">{horaDe(m.criado_em)}</p>
                    </div>
                  </div>
                );
              })}
            </Fragment>
          ))
        )}
        <div ref={fim} />
      </div>

      <form
        className="border-t border-line px-4 py-3"
        onSubmit={(e) => {
          e.preventDefault();
          mandar();
        }}
      >
        {registro && (
          <div className="mb-2 flex items-center gap-2 rounded-[7px] bg-subtle px-2.5 py-1.5 text-xs">
            <Link2 className="size-3.5 text-primary" aria-hidden />
            <span className="min-w-0 flex-1 truncate">
              {rotuloRegistroChat(registro.tipo)}: <strong>{registro.rotulo}</strong>
            </span>
            <button type="button" onClick={() => setRegistro(null)} aria-label="Tirar vínculo" className="text-muted hover:text-ink">
              <X className="size-3.5" />
            </button>
          </div>
        )}
        <div className="flex items-end gap-2">
          <Textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                mandar();
              }
            }}
            rows={2}
            maxLength={LIMITE_TEXTO}
            placeholder="Escreva uma mensagem"
            aria-label="Mensagem"
            className="max-h-40 min-h-[44px] flex-1 resize-none"
          />
          <Button type="submit" size="icon" disabled={!texto.trim() || enviar.isPending} aria-label="Enviar">
            {enviar.isPending ? <Loader2 className="animate-spin" /> : <SendHorizontal />}
          </Button>
        </div>
        <div className="mt-1.5 flex items-center gap-3 text-xs text-muted">
          <button type="button" onClick={() => setVincular(true)} className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
            <Link2 className="size-3.5" aria-hidden /> Vincular registro
          </button>
          {!compacto && <span className="hidden sm:inline">Enter envia · Shift+Enter quebra linha</span>}
          {texto.length > LIMITE_TEXTO - 400 && (
            <span className="ml-auto font-mono">
              {texto.length}/{LIMITE_TEXTO}
            </span>
          )}
        </div>
      </form>

      <VincularRegistroDrawer
        aberto={vincular}
        onFechar={() => setVincular(false)}
        aoEscolher={(r) => {
          setRegistro(r);
          setVincular(false);
        }}
      />
      {grupo && (
        <ParticipantesDrawer
          aberto={verParticipantes}
          onFechar={() => setVerParticipantes(false)}
          conversa={conversa}
          aoSair={() => {
            setVerParticipantes(false);
            aoSair();
          }}
        />
      )}
    </section>
  );
}

function ParticipantesDrawer({
  aberto,
  onFechar,
  conversa,
  aoSair,
}: {
  aberto: boolean;
  onFechar: () => void;
  conversa: ConversaChat;
  aoSair: () => void;
}) {
  const qc = useQueryClient();
  const { data: usuarios } = useUsuarios();
  const [novo, setNovo] = useState("");
  const [confirmarSaida, setConfirmarSaida] = useState(false);
  const ids = new Set(conversa.participantes.map((p) => p.id));
  const disponiveis = (usuarios ?? []).filter((u) => !ids.has(u.id));

  const adicionar = useMutation({
    mutationFn: (usuario_id: number) => api.post<unknown>(`/comercial/chat/conversas/${conversa.id}/participantes`, { usuario_id }),
    onSuccess: () => {
      setNovo("");
      notificar("Pessoa adicionada ao grupo");
      void qc.invalidateQueries({ queryKey: chaveConversas });
    },
  });
  const sair = useMutation({
    mutationFn: () => api.post<unknown>(`/comercial/chat/conversas/${conversa.id}/sair`),
    onSuccess: () => {
      setConfirmarSaida(false);
      notificar("Você saiu do grupo");
      void qc.invalidateQueries({ queryKey: chaveConversas });
      void qc.invalidateQueries({ queryKey: chaveNaoLidas });
      aoSair();
    },
  });

  return (
    <Drawer aberto={aberto} onFechar={onFechar} rotulo="CHAT INTERNO / GRUPO" titulo={nomeConversa(conversa)} descricao="Quem participa pode adicionar pessoas.">
      <ul className="rounded-[10px] border border-line">
        {conversa.participantes.map((p) => (
          <li key={p.id} className="flex items-center gap-3 border-b border-line px-3 py-2.5 text-sm last:border-0">
            <UserAvatar nome={p.nome} className="size-7" />
            <span className="truncate">{p.nome}</span>
          </li>
        ))}
      </ul>
      <CampoDrawer rotulo="Adicionar pessoa">
        <div className="flex gap-2">
          <NativeSelect value={novo} onChange={(e) => setNovo(e.target.value)} className="flex-1">
            <option value="">Escolha</option>
            {disponiveis.map((u) => (
              <option key={u.id} value={u.id}>
                {u.nome}
              </option>
            ))}
          </NativeSelect>
          <Button type="button" disabled={!novo || adicionar.isPending} onClick={() => adicionar.mutate(Number(novo))}>
            Adicionar
          </Button>
        </div>
      </CampoDrawer>
      <div className="mt-8 border-t border-line pt-4">
        <Button variant="outline" onClick={() => setConfirmarSaida(true)}>
          Sair do grupo
        </Button>
        <p className="mt-2 text-xs text-muted">As mensagens continuam no grupo; nada é apagado.</p>
      </div>
      <ConfirmDialog
        open={confirmarSaida}
        onOpenChange={setConfirmarSaida}
        titulo="Sair do grupo?"
        descricao="Você deixa de receber as mensagens. Alguém do grupo pode adicionar você de novo."
        confirmar="Sair"
        destrutivo
        carregando={sair.isPending}
        onConfirm={() => sair.mutate()}
      />
    </Drawer>
  );
}
