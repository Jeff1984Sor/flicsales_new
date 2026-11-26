"use client";

/**
 * "Vincular registro" do Chat interno (drawer): escolhe o tipo e busca o registro.
 * Oportunidade, empresa e pessoa vêm da busca global (GET /nucleo/busca, que já respeita as permissões);
 * proposta e atividade vêm das listas do Comercial com `q`. O servidor confere de novo ao enviar.
 */
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState } from "react";

import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { NativeSelect } from "@/components/flic/form";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { data } from "@/lib/format";
import { type RegistroEscolhido, TIPOS_REGISTRO_CHAT, type TipoRegistroChat } from "@/lib/tipos-chat";
import type { Atividade, Proposta } from "@/lib/tipos-comercial";
import type { BuscaGlobal, GrupoBusca } from "@/lib/tipos-nucleo";

interface Achado {
  id: number;
  titulo: string;
  subtitulo: string | null;
}

const GRUPO: Partial<Record<TipoRegistroChat, GrupoBusca["tipo"]>> = {
  oportunidade: "oportunidades",
  empresa: "empresas",
  pessoa: "pessoas",
};

async function buscar(tipo: TipoRegistroChat, q: string): Promise<Achado[]> {
  if (tipo === "proposta") {
    const r = await api.get<Proposta[]>("/comercial/propostas", { q });
    return r.slice(0, 10).map((p) => ({ id: p.id, titulo: p.titulo, subtitulo: [p.empresa_nome, `v${p.versao}`].filter(Boolean).join(" · ") }));
  }
  if (tipo === "atividade") {
    const r = await api.get<Atividade[]>("/comercial/atividades", { q });
    return r.slice(0, 10).map((a) => ({ id: a.id, titulo: a.assunto, subtitulo: [a.empresa_nome, data(a.prazo)].filter(Boolean).join(" · ") }));
  }
  const r = await api.get<BuscaGlobal>("/nucleo/busca", { q });
  return (r.grupos.find((g) => g.tipo === GRUPO[tipo])?.itens ?? []).map((i) => ({ id: i.id, titulo: i.titulo, subtitulo: i.subtitulo }));
}

export function VincularRegistroDrawer({
  aberto,
  onFechar,
  aoEscolher,
}: {
  aberto: boolean;
  onFechar: () => void;
  aoEscolher: (r: RegistroEscolhido) => void;
}) {
  return (
    <Drawer aberto={aberto} onFechar={onFechar} rotulo="CHAT INTERNO" titulo="Vincular registro" descricao="A mensagem leva um link para o registro.">
      {aberto && <Conteudo aoEscolher={aoEscolher} />}
    </Drawer>
  );
}

function Conteudo({ aoEscolher }: { aoEscolher: (r: RegistroEscolhido) => void }) {
  const [tipo, setTipo] = useState<TipoRegistroChat>("oportunidade");
  const [q, setQ] = useState("");
  const termo = q.trim();
  const { data: achados, isFetching } = useQuery({
    queryKey: ["chat", "vincular", tipo, termo],
    queryFn: () => buscar(tipo, termo),
    enabled: termo.length >= 2,
    staleTime: 20_000,
  });

  return (
    <>
      <CampoDrawer rotulo="Tipo de registro">
        <NativeSelect value={tipo} onChange={(e) => setTipo(e.target.value as TipoRegistroChat)}>
          {TIPOS_REGISTRO_CHAT.map((t) => (
            <option key={t.valor} value={t.valor}>
              {t.rotulo}
            </option>
          ))}
        </NativeSelect>
      </CampoDrawer>
      <CampoDrawer rotulo="Buscar">
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Digite ao menos 2 letras" className="pl-9" autoFocus aria-label="Buscar registro" />
        </div>
      </CampoDrawer>
      <ul className="mt-3 rounded-[10px] border border-line">
        {termo.length < 2 ? (
          <li className="p-4 text-sm text-muted">Busque pelo nome ou título.</li>
        ) : isFetching && !achados ? (
          <li className="p-4 text-sm text-muted">Buscando…</li>
        ) : (achados ?? []).length === 0 ? (
          <li className="p-4 text-sm text-muted">Nada encontrado.</li>
        ) : (
          (achados ?? []).map((a) => (
            <li key={a.id} className="border-b border-line last:border-0">
              <button
                type="button"
                onClick={() => aoEscolher({ tipo, id: a.id, rotulo: a.titulo })}
                className="w-full px-3 py-2.5 text-left text-sm hover:bg-subtle"
              >
                <span className="block truncate font-medium">{a.titulo}</span>
                {a.subtitulo && <span className="block truncate text-xs text-muted">{a.subtitulo}</span>}
              </button>
            </li>
          ))
        )}
      </ul>
    </>
  );
}
