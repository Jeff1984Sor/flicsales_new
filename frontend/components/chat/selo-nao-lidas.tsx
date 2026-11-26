"use client";

/**
 * Selo de mensagens não lidas do Chat interno, no item da lateral (GET /comercial/chat/nao-lidas a cada 30 s,
 * silencioso: se a rota falhar, o selo simplesmente não aparece).
 */
import { useAuth } from "@/lib/auth";

import { useNaoLidas } from "./dados";

export function SeloNaoLidas() {
  const { podeVer } = useAuth();
  const { data } = useNaoLidas(podeVer("comercial.comunicacoes"));
  const total = data?.total ?? 0;
  if (total <= 0) return null;
  return (
    <span
      className="ml-auto grid h-[18px] min-w-[18px] place-items-center rounded-full bg-accent px-1.5 font-mono text-[10px] leading-none font-bold text-ink"
      aria-label={`${total} ${total === 1 ? "mensagem não lida" : "mensagens não lidas"}`}
    >
      {total > 99 ? "99+" : total}
    </span>
  );
}
