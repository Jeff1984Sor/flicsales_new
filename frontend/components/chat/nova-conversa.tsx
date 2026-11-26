"use client";

/**
 * "+ Nova conversa" do Chat interno (drawer): com uma **pessoa** (conversa direta; se já existir, abre a mesma) ou em
 * **grupo** (nome + participantes, ou uma equipe inteira). Usuários de GET /config/usuarios/opcoes e equipes de
 * GET /config/equipes/opcoes.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Search } from "lucide-react";
import { useMemo, useState } from "react";

import { useUsuarios } from "@/components/comercial/dados";
import { UserAvatar } from "@/components/flic/user-avatar";
import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ConversaChat, NovaConversa } from "@/lib/tipos-chat";
import { cn } from "@/lib/utils";

import { chaveConversas, useEquipesOpcoes } from "./dados";

type Modo = "pessoa" | "grupo";

const normal = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();

export function NovaConversaDrawer({ aberto, onFechar, aoCriar }: { aberto: boolean; onFechar: () => void; aoCriar: (c: ConversaChat) => void }) {
  return (
    <Drawer aberto={aberto} onFechar={onFechar} rotulo="CHAT INTERNO" titulo="Nova conversa" descricao="Com uma pessoa ou com um grupo da equipe.">
      {aberto && <Conteudo onFechar={onFechar} aoCriar={aoCriar} />}
    </Drawer>
  );
}

function Conteudo({ onFechar, aoCriar }: { onFechar: () => void; aoCriar: (c: ConversaChat) => void }) {
  const { usuario } = useAuth();
  const qc = useQueryClient();
  const { data: usuarios, isPending } = useUsuarios();
  const { data: equipes } = useEquipesOpcoes();
  const [modo, setModo] = useState<Modo>("pessoa");
  const [q, setQ] = useState("");
  const [nome, setNome] = useState("");
  const [equipeId, setEquipeId] = useState("");
  const [marcados, setMarcados] = useState<Set<number>>(new Set());

  const outros = useMemo(() => (usuarios ?? []).filter((u) => u.id !== usuario?.id), [usuarios, usuario?.id]);
  const filtrados = useMemo(() => {
    const t = normal(q.trim());
    return t ? outros.filter((u) => normal(`${u.nome} ${u.login ?? ""}`).includes(t)) : outros;
  }, [outros, q]);

  const criar = useMutation({
    mutationFn: (corpo: NovaConversa) => api.post<ConversaChat>("/comercial/chat/conversas", corpo),
    onSuccess: (c) => {
      void qc.invalidateQueries({ queryKey: chaveConversas });
      if (c.tipo === "grupo") notificar("Grupo criado");
      aoCriar(c);
      onFechar();
    },
  });

  const alternar = (id: number) =>
    setMarcados((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const criarGrupo = () => {
    if (!nome.trim()) {
      notificar("Dê um nome ao grupo.");
      return;
    }
    if (!equipeId && marcados.size === 0) {
      notificar("Escolha ao menos uma pessoa ou uma equipe.");
      return;
    }
    criar.mutate({ tipo: "grupo", nome: nome.trim(), participantes_ids: [...marcados], equipe_id: equipeId ? Number(equipeId) : null });
  };

  return (
    <>
      <div role="tablist" aria-label="Tipo de conversa" className="mb-5 flex gap-2">
        {(
          [
            ["pessoa", "Com uma pessoa"],
            ["grupo", "Grupo ou equipe"],
          ] as const
        ).map(([id, rotulo]) => (
          <button
            key={id}
            role="tab"
            type="button"
            aria-selected={modo === id}
            onClick={() => setModo(id)}
            className={cn(
              "rounded-[7px] border px-3.5 py-2 text-sm transition",
              modo === id ? "border-primary bg-primary font-semibold text-primary-foreground" : "border-line bg-surface hover:border-primary",
            )}
          >
            {rotulo}
          </button>
        ))}
      </div>

      {modo === "grupo" && (
        <>
          <CampoDrawer rotulo="Nome do grupo" obrigatorio>
            <Input value={nome} onChange={(e) => setNome(e.target.value)} maxLength={120} placeholder="Ex.: Time de vendas Sul" />
          </CampoDrawer>
          <CampoDrawer rotulo="Equipe" dica="Com uma equipe, os membros dela entram no grupo.">
            <NativeSelect value={equipeId} onChange={(e) => setEquipeId(e.target.value)}>
              <option value="">Sem equipe</option>
              {(equipes ?? []).map((e) => (
                <option key={e.id} value={e.id}>
                  {e.nome}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
        </>
      )}

      <CampoDrawer rotulo={modo === "pessoa" ? "Pessoa" : "Participantes"}>
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar pessoa" className="pl-9" aria-label="Buscar pessoa" />
        </div>
      </CampoDrawer>

      <ul className="mt-3 max-h-[50vh] overflow-y-auto rounded-[10px] border border-line">
        {isPending ? (
          <li className="p-4 text-sm text-muted">Carregando…</li>
        ) : filtrados.length === 0 ? (
          <li className="p-4 text-sm text-muted">Ninguém encontrado.</li>
        ) : (
          filtrados.map((u) =>
            modo === "pessoa" ? (
              <li key={u.id} className="border-b border-line last:border-0">
                <button
                  type="button"
                  disabled={criar.isPending}
                  onClick={() => criar.mutate({ tipo: "direta", usuario_id: u.id })}
                  className="flex w-full items-center gap-3 px-3 py-2.5 text-left text-sm hover:bg-subtle"
                >
                  <UserAvatar nome={u.nome} className="size-8" />
                  <span className="min-w-0 flex-1 truncate font-medium">{u.nome}</span>
                  {u.login && <span className="text-xs text-muted">{u.login}</span>}
                </button>
              </li>
            ) : (
              <li key={u.id} className="border-b border-line last:border-0">
                <label className="flex cursor-pointer items-center gap-3 px-3 py-2.5 text-sm hover:bg-subtle">
                  <input type="checkbox" className="size-4 accent-primary" checked={marcados.has(u.id)} onChange={() => alternar(u.id)} />
                  <span className="min-w-0 flex-1 truncate">{u.nome}</span>
                  {u.login && <span className="text-xs text-muted">{u.login}</span>}
                </label>
              </li>
            ),
          )
        )}
      </ul>

      {modo === "grupo" && (
        <div className="mt-5 flex items-center gap-2">
          <Button onClick={criarGrupo} disabled={criar.isPending}>
            {criar.isPending && <Loader2 className="animate-spin" />}
            Criar grupo
          </Button>
          <Button variant="outline" onClick={onFechar}>
            Cancelar
          </Button>
          <span className="ml-auto text-xs text-muted">
            {marcados.size} {marcados.size === 1 ? "pessoa" : "pessoas"}
          </span>
        </div>
      )}
      {modo === "pessoa" && <p className="mt-4 text-xs text-muted">Se a conversa já existir, ela é aberta.</p>}
    </>
  );
}
