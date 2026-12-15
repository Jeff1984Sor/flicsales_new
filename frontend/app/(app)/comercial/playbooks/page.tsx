"use client";

/**
 * Comercial › Playbooks (T04) — catálogo de roteiros por funil e etapa, em cards: nome, funil, etapa, situação, versão,
 * objetivo e vínculos de uso. Comandos: Ver roteiro · Configurar playbook · Abrir oportunidade compatível; principal:
 * Novo playbook. Um só roteiro ativo por funil+etapa (conflito apontado antes de salvar).
 */
import { BookOpenCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Anexos } from "@/components/flic/anexos";
import { BarraFiltros } from "@/components/flic/barra-filtros";
import { Drawer } from "@/components/flic/drawer";
import { EmptyState } from "@/components/flic/empty-state";
import { Etiqueta } from "@/components/flic/etiqueta";
import { useAtalhoNovo } from "@/components/flic/eventos";
import { PageHeader } from "@/components/flic/page-header";
import { PlaybookForm, useCatalogoPlaybooks } from "@/components/playbooks/playbook-form";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { notificar } from "@/components/flic/toast";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data } from "@/lib/format";
import type { Oportunidade, Playbook } from "@/lib/tipos-comercial";

const CHIPS = [
  { valor: "todos", rotulo: "Todos" },
  { valor: "ativos", rotulo: "Ativos" },
  { valor: "pausados", rotulo: "Pausados" },
];

const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;

export default function PlaybooksPage() {
  const { pode } = useAuth();
  const editar = pode("comercial.recursos.editar");
  const router = useRouter();
  const [q, setQ] = useState("");
  const [chip, setChip] = useState("todos");
  const [form, setForm] = useState<{ aberto: boolean; p: Playbook | null }>({ aberto: false, p: null });
  const [roteiro, setRoteiro] = useState<Playbook | null>(null);
  useAtalhoNovo(() => editar && setForm({ aberto: true, p: null }));

  const { data: catalogo, isPending } = useCatalogoPlaybooks();
  const termo = q.trim().toLocaleLowerCase("pt-BR");
  const lista = (catalogo ?? []).filter(
    (p) =>
      (chip === "todos" || (chip === "ativos" ? p.ativo : !p.ativo)) &&
      (!termo || `${p.nome} ${p.funil_nome ?? ""} ${p.etapa_nome ?? ""} ${p.objetivo}`.toLocaleLowerCase("pt-BR").includes(termo)),
  );

  // uma oportunidade aberta no funil+etapa do roteiro (a ficha mostra o card "Playbook da etapa")
  const abrirOportunidade = async (p: Playbook) => {
    try {
      const ops = await api.get<Oportunidade[]>("/comercial/oportunidades", { funil_id: p.funil_id });
      const o = ops.find((x) => x.resultado === "aberta" && x.etapa_id === p.etapa_id);
      if (o) router.push(`/comercial/oportunidades?id=${o.id}`);
      else notificar("Nenhuma oportunidade aberta nesta etapa no momento.");
    } catch (e) {
      notificar(e instanceof Error ? e.message : "Não foi possível abrir a oportunidade.");
    }
  };
  const novo = () => setForm({ aberto: true, p: null });

  return (
    <>
      <PageHeader
        titulo="Playbooks"
        descricao="Roteiros que aparecem na oportunidade e orientam as tarefas dos workflows."
        acao={editar ? <Button onClick={novo}>+ Novo playbook</Button> : undefined}
      />
      <BarraFiltros
        busca={{ valor: q, onChange: setQ, placeholder: "Filtrar por nome, funil ou etapa" }}
        chips={{ opcoes: CHIPS, valor: chip, onChange: setChip }}
        exportar={{
          nome: "playbooks",
          linhas: lista,
          colunas: [
            { titulo: "Nome", valor: (p: Playbook) => p.nome },
            { titulo: "Funil", valor: (p: Playbook) => p.funil_nome ?? "" },
            { titulo: "Etapa", valor: (p: Playbook) => p.etapa_nome ?? "" },
            { titulo: "Situação", valor: (p: Playbook) => (p.ativo ? "Ativo" : "Pausado") },
            { titulo: "Versão", valor: (p: Playbook) => String(p.versao) },
            { titulo: "Objetivo", valor: (p: Playbook) => p.objetivo },
            { titulo: "Critérios para avançar", valor: (p: Playbook) => p.criterios.map((c) => c.texto).join(" | ") },
            { titulo: "Próxima ação sugerida", valor: (p: Playbook) => p.proxima_acao ?? "" },
            { titulo: "Responsável pelo conteúdo", valor: (p: Playbook) => p.responsavel_nome ?? "" },
          ],
        }}
      />

      {isPending ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <Skeleton className="h-56 w-full" />
          <Skeleton className="h-56 w-full" />
        </div>
      ) : lista.length === 0 ? (
        <div className="card-surface">
          <EmptyState
            icone={BookOpenCheck}
            titulo={catalogo?.length ? "Nenhum playbook neste filtro." : "Nenhum playbook ainda."}
            descricao="Um roteiro por funil e etapa orienta a oportunidade e as tarefas."
            acao={editar && !catalogo?.length ? <Button onClick={novo}>+ Novo playbook</Button> : undefined}
          />
        </div>
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          {lista.map((p) => (
            <CartaoPlaybook
              key={p.id}
              p={p}
              editar={editar}
              onVer={() => setRoteiro(p)}
              onConfigurar={() => setForm({ aberto: true, p })}
              onAbrirOportunidade={abrirOportunidade}
            />
          ))}
        </div>
      )}

      <VerRoteiro
        p={roteiro}
        editar={editar}
        onFechar={() => setRoteiro(null)}
        onConfigurar={(p) => {
          setRoteiro(null);
          setForm({ aberto: true, p });
        }}
        onAbrirOportunidade={abrirOportunidade}
      />
      <PlaybookForm aberto={form.aberto} playbook={form.p} onFechar={() => setForm({ aberto: false, p: null })} />
    </>
  );
}

function CartaoPlaybook({
  p,
  editar,
  onVer,
  onConfigurar,
  onAbrirOportunidade,
}: {
  p: Playbook;
  editar: boolean;
  onVer: () => void;
  onConfigurar: () => void;
  onAbrirOportunidade: (p: Playbook) => void;
}) {
  const uso = p.uso;
  return (
    <section className="card-surface flex flex-col p-[17px] md:p-6">
      <div className="flex items-center justify-between gap-2">
        <span className="eyebrow">Roteiro comercial</span>
        <Etiqueta tom={p.ativo ? "green" : "neutra"}>{p.ativo ? "Ativo" : "Pausado"}</Etiqueta>
      </div>
      <h2 className="mt-3 text-[17px] font-bold">{p.nome}</h2>
      <p className="mt-1 text-[13px] text-muted">
        {p.funil_nome ?? "Funil não definido"} / {p.etapa_nome ?? "Etapa não definida"} · versão <span className="num">{p.versao}</span>
      </p>
      <p className="mt-3 text-sm leading-relaxed">{p.objetivo}</p>
      <p className="mt-3 text-[13px] text-muted">
        {plural(uso.oportunidades_na_etapa, "oportunidade nesta etapa", "oportunidades nesta etapa")} ·{" "}
        {plural(uso.aplicacoes, "consulta registrada", "consultas registradas")} · {plural(uso.tarefas, "tarefa vinculada", "tarefas vinculadas")}
        {uso.tarefas_pendentes > 0 ? ` (${uso.tarefas_pendentes} pendente${uso.tarefas_pendentes === 1 ? "" : "s"})` : ""}
      </p>
      <p className="mt-2 text-xs text-muted">
        Responsável pelo conteúdo: {p.responsavel_nome ?? "—"}
        {p.versao_autor_nome || p.versao_criada_em
          ? ` · versão ${p.versao} por ${p.versao_autor_nome ?? "—"}${p.versao_criada_em ? ` em ${data(p.versao_criada_em)}` : ""}`
          : ""}
      </p>
      <div className="mt-auto flex flex-wrap gap-2 pt-5">
        <Button variant="outline" size="sm" onClick={onVer}>
          Ver roteiro
        </Button>
        {editar && (
          <Button variant="outline" size="sm" onClick={onConfigurar}>
            Configurar playbook
          </Button>
        )}
        {uso.oportunidades_na_etapa > 0 && (
          <Button size="sm" onClick={() => onAbrirOportunidade(p)}>
            Abrir oportunidade compatível
          </Button>
        )}
      </div>
    </section>
  );
}

function VerRoteiro({
  p,
  editar,
  onFechar,
  onConfigurar,
  onAbrirOportunidade,
}: {
  p: Playbook | null;
  editar: boolean;
  onFechar: () => void;
  onConfigurar: (p: Playbook) => void;
  onAbrirOportunidade: (p: Playbook) => void;
}) {
  const perguntas = p?.perguntas ?? [];
  const criterios = p?.criterios ?? [];
  return (
    <Drawer
      aberto={!!p}
      onFechar={onFechar}
      rotulo={p ? `PLAYBOOK / ${p.ativo ? "ATIVO" : "PAUSADO"}` : undefined}
      titulo={p?.nome}
      descricao={p ? `${p.funil_nome ?? "Funil"} / ${p.etapa_nome ?? "Etapa"} · versão ${p.versao}` : undefined}
    >
      {p && (
        <>
          <h3 className="text-[15px] font-bold">Objetivo</h3>
          <p className="mt-2 text-sm leading-relaxed whitespace-pre-line">{p.objetivo}</p>
          <Bloco titulo="Perguntas e orientações">
            {perguntas.length ? (
              <ul className="list-disc space-y-1 pl-5 text-sm">
                {perguntas.map((i) => (
                  <li key={i.id}>{i.texto}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">Sem perguntas cadastradas.</p>
            )}
          </Bloco>
          <Bloco titulo="Critérios para avançar">
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {criterios.map((i) => (
                <li key={i.id}>{i.texto}</li>
              ))}
            </ul>
          </Bloco>
          <Bloco titulo="Objeções">
            <p className="text-sm leading-relaxed whitespace-pre-line">{p.objecoes || "—"}</p>
          </Bloco>
          <Bloco titulo="Próxima ação padrão">
            <p className="text-sm">{p.proxima_acao || "—"}</p>
          </Bloco>
          <Anexos objeto="playbook" id={p.id} className="mt-6" />
          <p className="mt-5 text-xs text-muted">
            Responsável pelo conteúdo: {p.responsavel_nome ?? "—"}
            {p.versao_autor_nome ? ` · versão ${p.versao} por ${p.versao_autor_nome}` : ""}
            {p.versao_criada_em ? ` em ${data(p.versao_criada_em)}` : ""}
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            {p.uso.oportunidades_na_etapa > 0 && <Button onClick={() => onAbrirOportunidade(p)}>Abrir oportunidade compatível</Button>}
            {editar && (
              <Button variant="outline" onClick={() => onConfigurar(p)}>
                Configurar playbook
              </Button>
            )}
          </div>
        </>
      )}
    </Drawer>
  );
}

function Bloco({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <section className="mt-6 border-t border-line pt-5">
      <h3 className="mb-2 text-[15px] font-bold">{titulo}</h3>
      {children}
    </section>
  );
}
