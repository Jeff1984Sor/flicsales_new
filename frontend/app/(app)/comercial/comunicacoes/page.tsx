"use client";

import { useState } from "react";

import { ChatInterno } from "@/components/chat/chat-interno";
import { ComunicacoesClientes } from "@/components/comercial/comunicacoes-clientes";
import { cn } from "@/lib/utils";

type Aba = "chat" | "clientes";

const ABAS: { id: Aba; rotulo: string }[] = [
  { id: "chat", rotulo: "Chat interno" },
  { id: "clientes", rotulo: "Comunicações com clientes" },
];

export default function ComunicacoesPage() {
  const [aba, setAba] = useState<Aba>("chat");

  const seletor = (
    <div role="tablist" aria-label="Comunicações" className="mb-5 flex flex-wrap gap-2">
      {ABAS.map((a) => (
        <button
          key={a.id}
          role="tab"
          type="button"
          aria-selected={aba === a.id}
          onClick={() => setAba(a.id)}
          className={cn(
            "rounded-[7px] border px-4 py-2 text-sm transition",
            aba === a.id ? "border-primary bg-primary font-semibold text-primary-foreground" : "border-line bg-surface hover:border-primary",
          )}
        >
          {a.rotulo}
        </button>
      ))}
    </div>
  );

  return aba === "chat" ? <ChatInterno abas={seletor} /> : <ComunicacoesClientes abas={seletor} />;
}
