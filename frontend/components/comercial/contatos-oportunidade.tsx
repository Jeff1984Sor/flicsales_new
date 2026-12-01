"use client";

/**
 * Contatos da oportunidade — seção "Contatos" do drawer da oportunidade e fonte dos participantes das atividades.
 *
 *  - `useContatosOportunidade(id)`  GET /comercial/oportunidades/{id}/contatos (principal primeiro)
 *  - `useAssociarContato(id)`       POST …/{id}/contatos `{pessoa_id?, papel?, nova_pessoa?}` (devolve a lista nova)
 *  - `<ContatosOportunidade>`       lista + associar pessoa da empresa + "+ Contato" (cadastro completo de Pessoa do
 *                                   Núcleo, já com a empresa; ao salvar, associa) + desassociar
 *  - `<NovoContatoForm>`            nome, e-mail, telefone, cargo, papel (cadastra a pessoa na empresa da oportunidade)
 *
 * O contato principal não sai sem trocar; sem principal, o primeiro associado vira o principal (regra do servidor).
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2, UserPlus, X } from "lucide-react";
import { useState } from "react";

import { CampoDrawer, LinhaCampos } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { NovaPessoaDrawer } from "@/components/nucleo/nova-pessoa-drawer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { ContatoOportunidade, ContatoOportunidadeIn } from "@/lib/tipos-comercial";
import { cn } from "@/lib/utils";

import { CHAVE, nulo, useInvalidarComercial, useOpcoes } from "./dados";

export function useContatosOportunidade(id: number | null | undefined) {
  return useQuery({
    queryKey: [CHAVE, "oportunidade", id, "contatos"],
    queryFn: () => api.get<ContatoOportunidade[]>(`/comercial/oportunidades/${id}/contatos`),
    enabled: id != null,
  });
}

/** Associa (ou cadastra e associa) e devolve o contato associado. */
export function useAssociarContato(id: number | null | undefined, aoAssociar?: (c: ContatoOportunidade | undefined) => void) {
  const invalidar = useInvalidarComercial();
  return useMutation({
    mutationFn: async (corpo: ContatoOportunidadeIn) => {
      const r = await api.post<ContatoOportunidade | ContatoOportunidade[]>(`/comercial/oportunidades/${id}/contatos`, corpo);
      return { r, corpo };
    },
    onSuccess: ({ r, corpo }) => {
      invalidar();
      notificar(corpo.nova_pessoa ? "Contato cadastrado e associado" : "Contato associado à oportunidade");
      // o servidor pode devolver o contato ou a lista: acha o associado nos dois casos
      const lista = Array.isArray(r) ? r : [r];
      const achado = corpo.pessoa_id
        ? lista.find((c) => c.pessoa_id === corpo.pessoa_id)
        : lista.find((c) => c.nome.trim().toLocaleLowerCase("pt-BR") === corpo.nova_pessoa?.nome.trim().toLocaleLowerCase("pt-BR"));
      aoAssociar?.(achado);
    },
  });
}

export function ContatosOportunidade({ oportunidadeId, empresaId, editar }: { oportunidadeId: number; empresaId: number | null; editar: boolean }) {
  const { data: contatos, isPending } = useContatosOportunidade(oportunidadeId);
  const { data: opcoes } = useOpcoes();
  const invalidar = useInvalidarComercial();
  const [escolhida, setEscolhida] = useState("");
  const [papel, setPapel] = useState("");
  const [novo, setNovo] = useState(false);
  const associar = useAssociarContato(oportunidadeId, () => {
    setEscolhida("");
    setPapel("");
    setNovo(false);
  });
  const remover = useMutation({
    mutationFn: (pessoaId: number) => api.del(`/comercial/oportunidades/${oportunidadeId}/contatos/${pessoaId}`),
    onSuccess: () => {
      invalidar();
      notificar("Contato desassociado");
    },
  });

  const ja = new Set((contatos ?? []).map((c) => c.pessoa_id));
  const disponiveis = (opcoes?.pessoas ?? []).filter((p) => !ja.has(p.id) && (empresaId == null || p.empresa_id === empresaId));

  return (
    <section className="card-surface p-4" aria-label="Contatos">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-bold">Contatos</h3>
        {editar && !novo && (
          <Button type="button" variant="outline" size="sm" onClick={() => setNovo(true)}>
            <UserPlus /> Contato
          </Button>
        )}
      </div>
      {isPending ? (
        <p className="mt-2 text-sm text-muted">Carregando contatos…</p>
      ) : (contatos ?? []).length === 0 ? (
        <p className="mt-2 text-sm text-muted">Nenhum contato associado ainda.</p>
      ) : (
        <ul className="mt-2 divide-y divide-line text-sm">
          {(contatos ?? []).map((c) => (
            <li key={c.pessoa_id} className="flex items-start gap-2 py-2">
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-1.5 font-medium">
                  {c.nome}
                  {c.opt_out && <Etiqueta tom="amber">Não quer contato</Etiqueta>}
                </p>
                <p className="truncate text-xs text-muted">{[c.cargo, c.papel].filter(Boolean).join(" · ") || "Sem cargo ou papel"}</p>
                {(c.email || c.telefone) && <p className="truncate text-xs text-muted">{[c.email, c.telefone].filter(Boolean).join(" · ")}</p>}
              </div>
              {editar && !c.principal && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Desassociar ${c.nome}`}
                  title="Desassociar"
                  disabled={remover.isPending}
                  onClick={() => remover.mutate(c.pessoa_id)}
                >
                  <X />
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      {editar && !novo && disponiveis.length > 0 && (
        <form
          className="mt-3 flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (escolhida) associar.mutate({ pessoa_id: Number(escolhida), papel: nulo(papel) });
          }}
        >
          <NativeSelect aria-label="Pessoa da empresa" className="min-w-[180px]" value={escolhida} onChange={(e) => setEscolhida(e.target.value)}>
            <option value="">Associar pessoa da empresa…</option>
            {disponiveis.map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
          <Input aria-label="Papel" placeholder="Papel (ex.: decisor)" className="w-40" maxLength={80} value={papel} onChange={(e) => setPapel(e.target.value)} />
          <Button type="submit" variant="outline" size="sm" disabled={!escolhida || associar.isPending}>
            Associar
          </Button>
        </form>
      )}
      <NovaPessoaDrawer aberto={novo} onFechar={() => setNovo(false)} empresaId={empresaId} onCriada={(p) => associar.mutate({ pessoa_id: p.id })} />
    </section>
  );
}

/** Formulário curto de novo contato (vai para a empresa da oportunidade). Sem <form> próprio para poder viver dentro de outro. */
export function NovoContatoForm({
  onSalvar,
  onCancelar,
  pendente,
  className,
}: {
  onSalvar: (corpo: ContatoOportunidadeIn) => void;
  onCancelar: () => void;
  pendente?: boolean;
  className?: string;
}) {
  const [v, setV] = useState({ nome: "", email: "", telefone: "", cargo: "", papel: "" });
  const campo = (k: keyof typeof v) => ({ value: v[k], onChange: (e: React.ChangeEvent<HTMLInputElement>) => setV((x) => ({ ...x, [k]: e.target.value })) });

  function salvar() {
    if (!v.nome.trim()) {
      notificar("Informe o nome do contato.");
      return;
    }
    onSalvar({
      papel: nulo(v.papel),
      nova_pessoa: { nome: v.nome.trim(), email: nulo(v.email), telefone: nulo(v.telefone), cargo: nulo(v.cargo) },
    });
  }

  return (
    <div className={cn("rounded-[8px] border border-line bg-subtle p-3", className)}>
      <p className="text-xs font-bold">Novo contato</p>
      <CampoDrawer rotulo="Nome" obrigatorio>
        <Input {...campo("nome")} maxLength={200} autoFocus />
      </CampoDrawer>
      <LinhaCampos>
        <CampoDrawer rotulo="E-mail">
          <Input type="email" {...campo("email")} maxLength={200} />
        </CampoDrawer>
        <CampoDrawer rotulo="Telefone">
          <Input type="tel" {...campo("telefone")} maxLength={40} />
        </CampoDrawer>
      </LinhaCampos>
      <LinhaCampos>
        <CampoDrawer rotulo="Cargo">
          <Input {...campo("cargo")} maxLength={120} />
        </CampoDrawer>
        <CampoDrawer rotulo="Papel na negociação">
          <Input {...campo("papel")} maxLength={80} placeholder="Ex.: decisor" />
        </CampoDrawer>
      </LinhaCampos>
      <div className="mt-3 flex gap-2">
        <Button type="button" size="sm" onClick={salvar} disabled={pendente}>
          {pendente && <Loader2 className="animate-spin" />}
          Salvar contato
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={onCancelar}>
          Cancelar
        </Button>
      </div>
    </div>
  );
}
