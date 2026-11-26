"use client";

/**
 * Dados do Chat interno (rotas `/comercial/chat/*`).
 *
 *  - `useConversas()`          GET /comercial/chat/conversas (atualiza a cada 5 s, só com a aba visível)
 *  - `useNaoLidas()`           GET /comercial/chat/nao-lidas (a cada 30 s, silencioso — selo da lateral)
 *  - `useMensagens(id)`        mensagens da conversa: carrega as 50 últimas e, a cada 5 s, só as novas (`depois_de`)
 *  - `useCarregarAntigas(id)`  busca a página anterior (`antes_de`) e junta no cache
 *  - `juntarMensagem(qc, id, m)` põe a mensagem recém-enviada no cache
 *  - `diaDe(iso)` / `horaDe(iso)` / `rotuloDia(dia)` agrupamento por dia no fuso de negócio
 */
import { type QueryClient, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useState } from "react";

import { api } from "@/lib/api";
import { data, FUSO, hojeISO } from "@/lib/format";
import type { ConversaChat, EquipeOpcao, MensagemChat, NaoLidasChat } from "@/lib/tipos-chat";

export const LIMITE_PAGINA = 50;
const INTERVALO_MS = 5_000;

export const chaveConversas = ["chat", "conversas"] as const;
export const chaveNaoLidas = ["chat", "nao-lidas"] as const;
export const chaveMensagens = (id: number) => ["chat", "mensagens", id] as const;

export interface EstadoMensagens {
  itens: MensagemChat[];
  /** ainda há mensagens mais antigas no servidor */
  temMais: boolean;
}

/** Junta listas de mensagens sem repetir e em ordem de envio (id crescente). */
export function juntar(a: MensagemChat[], b: MensagemChat[]): MensagemChat[] {
  const porId = new Map<number, MensagemChat>();
  for (const m of a) porId.set(m.id, m);
  for (const m of b) porId.set(m.id, m);
  return [...porId.values()].sort((x, y) => x.id - y.id);
}

export function useConversas() {
  return useQuery({
    queryKey: chaveConversas,
    queryFn: () => api.get<ConversaChat[]>("/comercial/chat/conversas"),
    refetchInterval: INTERVALO_MS,
    refetchIntervalInBackground: false,
  });
}

export function useNaoLidas(ligado: boolean) {
  return useQuery({
    queryKey: chaveNaoLidas,
    queryFn: () => api.get<NaoLidasChat>("/comercial/chat/nao-lidas"),
    enabled: ligado,
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    retry: false,
    meta: { silencioso: true },
  });
}

export function useEquipesOpcoes() {
  return useQuery({
    queryKey: ["equipes", "opcoes"],
    queryFn: () => api.get<EquipeOpcao[]>("/config/equipes/opcoes"),
    staleTime: 5 * 60_000,
    retry: false,
    meta: { silencioso: true },
  });
}

export function useMensagens(conversaId: number) {
  const qc = useQueryClient();
  return useQuery({
    queryKey: chaveMensagens(conversaId),
    queryFn: async (): Promise<EstadoMensagens> => {
      const atual = qc.getQueryData<EstadoMensagens>(chaveMensagens(conversaId));
      const ultima = atual?.itens.at(-1);
      if (!atual || !ultima) {
        const itens = await api.get<MensagemChat[]>(`/comercial/chat/conversas/${conversaId}/mensagens`, { limite: LIMITE_PAGINA });
        return { itens: juntar([], itens), temMais: itens.length >= LIMITE_PAGINA };
      }
      const novas = await api.get<MensagemChat[]>(`/comercial/chat/conversas/${conversaId}/mensagens`, { depois_de: ultima.id });
      if (novas.length === 0) return atual;
      return { ...atual, itens: juntar(atual.itens, novas) };
    },
    refetchInterval: INTERVALO_MS,
    refetchIntervalInBackground: false,
  });
}

export function useCarregarAntigas(conversaId: number) {
  const qc = useQueryClient();
  const [carregando, setCarregando] = useState(false);
  const carregar = useCallback(async () => {
    const atual = qc.getQueryData<EstadoMensagens>(chaveMensagens(conversaId));
    const primeira = atual?.itens[0];
    if (!atual || !primeira) return;
    setCarregando(true);
    try {
      const antigas = await api.get<MensagemChat[]>(`/comercial/chat/conversas/${conversaId}/mensagens`, {
        antes_de: primeira.id,
        limite: LIMITE_PAGINA,
      });
      qc.setQueryData<EstadoMensagens>(chaveMensagens(conversaId), (e) =>
        e ? { itens: juntar(antigas, e.itens), temMais: antigas.length >= LIMITE_PAGINA } : e,
      );
    } finally {
      setCarregando(false);
    }
  }, [qc, conversaId]);
  return { carregar, carregando };
}

export function juntarMensagem(qc: QueryClient, conversaId: number, m: MensagemChat) {
  qc.setQueryData<EstadoMensagens>(chaveMensagens(conversaId), (e) => (e ? { ...e, itens: juntar(e.itens, [m]) } : { itens: [m], temMais: false }));
}

// ------------------------------------------------------------------------------------------ datas e horas
/** Instante da API (UTC, às vezes sem "Z") → Date. */
function instante(v: string): Date {
  if (/T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(v)) return new Date(`${v}Z`);
  return new Date(v);
}

const fmtDia = new Intl.DateTimeFormat("en-CA", { timeZone: FUSO, year: "numeric", month: "2-digit", day: "2-digit" });
const fmtHora = new Intl.DateTimeFormat("pt-BR", { timeZone: FUSO, hour: "2-digit", minute: "2-digit" });

/** Dia (AAAA-MM-DD) do instante no fuso de negócio. */
export const diaDe = (iso: string) => fmtDia.format(instante(iso));
export const horaDe = (iso: string) => fmtHora.format(instante(iso));

/** Dia anterior de uma data-de-dia "AAAA-MM-DD", calculado só com a string (sem fuso). */
function diaAnterior(dia: string) {
  const [a, m, d] = dia.split("-").map(Number);
  const t = Date.UTC(a, m - 1, d) - 86_400_000;
  const x = new Date(t);
  return `${x.getUTCFullYear()}-${String(x.getUTCMonth() + 1).padStart(2, "0")}-${String(x.getUTCDate()).padStart(2, "0")}`;
}

export function rotuloDia(dia: string) {
  const hoje = hojeISO();
  if (dia === hoje) return "Hoje";
  if (dia === diaAnterior(hoje)) return "Ontem";
  return data(dia);
}

/** Na lista de conversas: hora se for hoje, "Ontem" ou a data. */
export function quando(iso: string) {
  const dia = diaDe(iso);
  return dia === hojeISO() ? horaDe(iso) : rotuloDia(dia);
}
