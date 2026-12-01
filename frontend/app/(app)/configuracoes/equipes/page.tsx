"use client";

/**
 * Configurações › Equipes — lista + drawer (nome, descrição, gestor da equipe, membros com busca e caixa de seleção, ativa).
 * Backend: GET /config/equipes?incluir_inativas=true · POST /config/equipes · PATCH /config/equipes/{id}.
 * Nada se exclui: equipe sai de uso ao ser inativada. O gestor entra como membro (regra do servidor) e vê atividades, oportunidades, metas e desempenho dos membros.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, UsersRound } from "lucide-react";
import { useState } from "react";

import { useUsuarios } from "@/components/comercial/dados";
import { BarraFiltros } from "@/components/flic/barra-filtros";
import { DataTable, SearchInput, type Coluna } from "@/components/flic/data-table";
import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { useAtalhoNovo } from "@/components/flic/eventos";
import { NativeSelect, SwitchRow } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Equipe, EquipeIn } from "@/lib/tipos-equipes";

const CHAVE_EQUIPES = ["equipes"];

export default function EquipesPage() {
  const { pode } = useAuth();
  const editar = pode("configuracoes.editar");
  const [q, setQ] = useState("");
  const [estado, setEstado] = useState("ativas");
  const [form, setForm] = useState<{ aberto: boolean; equipe: Equipe | null }>({ aberto: false, equipe: null });
  useAtalhoNovo(() => editar && setForm({ aberto: true, equipe: null }));

  const { data, isPending } = useQuery({
    queryKey: [...CHAVE_EQUIPES, "lista"],
    queryFn: () => api.get<Equipe[]>("/config/equipes", { incluir_inativas: true }),
  });

  const termo = q.trim().toLocaleLowerCase("pt-BR");
  const lista = (data ?? []).filter(
    (e) =>
      (estado === "todas" || (estado === "ativas" ? e.ativo : !e.ativo)) &&
      (!termo || `${e.nome} ${e.lider_nome ?? ""} ${e.membros.map((m) => m.nome).join(" ")}`.toLocaleLowerCase("pt-BR").includes(termo)),
  );

  const colunas: Coluna<Equipe>[] = [
    {
      id: "nome",
      titulo: "Equipe",
      celula: (e) => (
        <>
          <strong>{e.nome}</strong>
          <p className="line-clamp-1 text-muted">{e.descricao ?? "Sem descrição"}</p>
        </>
      ),
    },
    { id: "lider", titulo: "Gestor da equipe", celula: (e) => e.lider_nome ?? "—" },
    {
      id: "membros",
      titulo: "Membros",
      celula: (e) => (
        <>
          <span className="num">{e.total_membros}</span>
          <p className="line-clamp-1 text-xs text-muted">{e.membros.map((m) => m.nome).join(", ") || "Sem membros"}</p>
        </>
      ),
    },
    { id: "status", titulo: "Status", celula: (e) => <Etiqueta tom={e.ativo ? "green" : "amber"}>{e.ativo ? "Ativa" : "Inativa"}</Etiqueta> },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Equipes</h2>
          <p className="text-sm text-muted">Grupos de pessoas para metas, chat interno e filtros. Nada se exclui: inative quando sair de uso.</p>
        </div>
        {editar && <Button onClick={() => setForm({ aberto: true, equipe: null })}>+ Nova equipe</Button>}
      </div>
      <BarraFiltros
        busca={{ valor: q, onChange: setQ, placeholder: "Equipe, gestor ou membro" }}
        chips={{
          opcoes: [
            { valor: "ativas", rotulo: "Ativas" },
            { valor: "inativas", rotulo: "Inativas" },
            { valor: "todas", rotulo: "Todas" },
          ],
          valor: estado,
          onChange: setEstado,
        }}
        exportar={{
          nome: "equipes",
          linhas: lista,
          colunas: [
            { titulo: "Equipe", valor: (e: Equipe) => e.nome },
            { titulo: "Descrição", valor: (e: Equipe) => e.descricao ?? "" },
            { titulo: "Gestor da equipe", valor: (e: Equipe) => e.lider_nome ?? "" },
            { titulo: "Membros", valor: (e: Equipe) => e.membros.map((m) => m.nome).join(", ") },
            { titulo: "Status", valor: (e: Equipe) => (e.ativo ? "Ativa" : "Inativa") },
          ],
        }}
      />
      <DataTable
        colunas={colunas}
        linhas={isPending ? undefined : lista}
        chave={(e) => e.id}
        onLinha={(e) => setForm({ aberto: true, equipe: e })}
        carregando={isPending}
        vazio={{ icone: UsersRound, titulo: "Nenhuma equipe ainda.", descricao: editar ? "Use “Nova equipe” para começar." : undefined }}
      />
      <Drawer
        aberto={form.aberto}
        onFechar={() => setForm({ aberto: false, equipe: null })}
        rotulo="CONFIGURAÇÕES / EQUIPE"
        titulo={form.equipe ? form.equipe.nome : "Nova equipe"}
        descricao={form.equipe ? `${form.equipe.total_membros} membro(s)` : "Nome, gestor e quem faz parte."}
      >
        {form.aberto && <FormEquipe key={form.equipe?.id ?? "nova"} equipe={form.equipe} editar={editar} onFechar={() => setForm({ aberto: false, equipe: null })} />}
      </Drawer>
    </div>
  );
}

function FormEquipe({ equipe, editar, onFechar }: { equipe: Equipe | null; editar: boolean; onFechar: () => void }) {
  const qc = useQueryClient();
  const { data: usuarios } = useUsuarios();
  const [nome, setNome] = useState(equipe?.nome ?? "");
  const [descricao, setDescricao] = useState(equipe?.descricao ?? "");
  const [lider, setLider] = useState(String(equipe?.lider_id ?? ""));
  const [ativo, setAtivo] = useState(equipe?.ativo ?? true);
  const [membros, setMembros] = useState<Set<number>>(() => new Set(equipe?.membros.map((m) => m.id) ?? []));
  const [busca, setBusca] = useState("");

  // membros atuais que não estão nas opções (ex.: desativados depois) continuam visíveis
  const opcoes = [
    ...(usuarios ?? []).map((u) => ({ id: u.id, nome: u.nome, detalhe: u.login })),
    ...(equipe?.membros ?? []).filter((m) => !(usuarios ?? []).some((u) => u.id === m.id)).map((m) => ({ id: m.id, nome: m.nome, detalhe: m.email })),
  ];
  const termo = busca.trim().toLocaleLowerCase("pt-BR");
  const visiveis = opcoes.filter((u) => !termo || `${u.nome} ${u.detalhe ?? ""}`.toLocaleLowerCase("pt-BR").includes(termo));
  const liderId = lider ? Number(lider) : null;

  const salvar = useMutation({
    mutationFn: (corpo: EquipeIn) => (equipe ? api.patch<Equipe>(`/config/equipes/${equipe.id}`, corpo) : api.post<Equipe>("/config/equipes", corpo)),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: CHAVE_EQUIPES });
      void qc.invalidateQueries({ queryKey: ["usuarios"] });
      notificar(equipe ? "Equipe atualizada" : "Equipe criada");
      onFechar();
    },
  });

  function alternar(id: number) {
    setMembros((m) => {
      const n = new Set(m);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }

  function enviar(e: React.FormEvent) {
    e.preventDefault();
    if (!editar) return onFechar();
    if (!nome.trim()) {
      notificar("Informe o nome da equipe.");
      return;
    }
    const ids = new Set(membros);
    if (liderId) ids.add(liderId);
    salvar.mutate({
      nome: nome.trim(),
      descricao: descricao.trim() || null,
      lider_id: liderId,
      ativo,
      membros_ids: [...ids],
    });
  }

  return (
    <form onSubmit={enviar}>
      <fieldset disabled={!editar} className="min-w-0">
        <CampoDrawer rotulo="Nome" obrigatorio>
          <Input value={nome} onChange={(e) => setNome(e.target.value)} required maxLength={120} placeholder="Ex.: Inside sales" />
        </CampoDrawer>
        <CampoDrawer rotulo="Descrição">
          <Textarea value={descricao} onChange={(e) => setDescricao(e.target.value)} maxLength={1000} rows={3} />
        </CampoDrawer>
        <CampoDrawer rotulo="Gestor da equipe" dica="O gestor vê atividades, oportunidades, metas e desempenho dos membros, mesmo com perfil restrito. Ele entra como membro da equipe.">
          <NativeSelect value={lider} onChange={(e) => setLider(e.target.value)}>
            <option value="">Sem gestor</option>
            {opcoes.map((u) => (
              <option key={u.id} value={u.id}>
                {u.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <div className="mt-[17px]">
          <div className="mb-[7px] flex items-center justify-between gap-2 text-xs">
            <span>Membros</span>
            <span className="num text-muted">{new Set([...membros, ...(liderId ? [liderId] : [])]).size} selecionado(s)</span>
          </div>
          <SearchInput value={busca} onChange={setBusca} placeholder="Buscar pessoa" />
          <ul className="mt-2 max-h-[320px] divide-y divide-line overflow-y-auto rounded-[8px] border border-line" aria-label="Pessoas">
            {visiveis.map((u) => {
              const ehLider = u.id === liderId;
              return (
                <li key={u.id}>
                  <label className="flex cursor-pointer items-center gap-2.5 px-3 py-2 text-sm hover:bg-subtle">
                    <input type="checkbox" className="accent-primary" checked={ehLider || membros.has(u.id)} disabled={ehLider} onChange={() => alternar(u.id)} />
                    <span className="min-w-0 flex-1 truncate">{u.nome}</span>
                    {ehLider && <Etiqueta tom="azul">Gestor</Etiqueta>}
                    {u.detalhe && <span className="truncate text-xs text-muted">{u.detalhe}</span>}
                  </label>
                </li>
              );
            })}
            {visiveis.length === 0 && <li className="px-3 py-3 text-sm text-muted">Ninguém com esse nome.</li>}
          </ul>
        </div>
        <div className="mt-[17px]">
          <SwitchRow titulo="Equipe ativa" descricao="Inativa sai das opções de metas, chat e filtros. O histórico é mantido.">
            <Switch checked={ativo} onCheckedChange={setAtivo} />
          </SwitchRow>
        </div>
      </fieldset>
      <div className="mt-5 flex gap-2">
        {editar && (
          <Button type="submit" disabled={salvar.isPending}>
            {salvar.isPending && <Loader2 className="animate-spin" />}
            Salvar equipe
          </Button>
        )}
        <Button type="button" variant="outline" onClick={onFechar}>
          {editar ? "Cancelar" : "Fechar"}
        </Button>
      </div>
    </form>
  );
}
