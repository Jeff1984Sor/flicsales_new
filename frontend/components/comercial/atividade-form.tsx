"use client";

/**
 * AtividadeForm — drawer "Nova atividade" / "Editar atividade" (protótipo `activityForm`), largura "metade".
 *
 * Props:
 *  - `aberto`, `onFechar`
 *  - `atividade?: Atividade | null`      edição
 *  - `inicial?: Partial<AtividadeEntrada>` valores sugeridos (ex.: tarefa sugerida pela análise, origem "ia")
 *  - `titulo?: string`                     título do drawer (padrão "Nova atividade")
 *  - `aoSalvar?: (a: Atividade) => void`
 *  - `aviso?: ReactNode`                   nota acima dos botões (ex.: atividade preparada a partir do playbook)
 *  - `cabecalho?: ReactNode`               bloco acima do formulário (ex.: "Roteiro de apoio à tarefa")
 *
 * Atividade preparada pelo playbook: `inicial` traz `playbook_aplicacao_id`/`playbook_versao_id` (e a revisão da
 * oportunidade); nada é salvo até o clique em "Salvar atividade". Tarefa com roteiro ou fluxo não troca de
 * oportunidade (o roteiro e as evidências pertencem ao negócio original).
 *
 * Regras: Reunião exige início e fim no mesmo dia (o horário final só aparece em Reunião; nos outros tipos vai null).
 * Fuso: lista dos fusos do Brasil (GET /comercial/atividades/fusos; sem a rota, a lista local).
 * Participantes: com oportunidade, escolha entre os contatos dela (+ Novo contato cadastra e associa); sem
 * oportunidade, texto livre. Atividade agenda trabalho; não envia mensagens nem convites.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useState } from "react";

import { Anexos } from "@/components/flic/anexos";
import { CampoDrawer, Drawer, GradeDrawer, LinhaCampos } from "@/components/flic/drawer";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { hojeISO } from "@/lib/format";
import { type Atividade, type AtividadeEntrada, FUSOS_BRASIL, type FusoOpcao, TIPOS_ATIVIDADE, type TipoAtividade } from "@/lib/tipos-comercial";

import { NovoContatoForm, useAssociarContato, useContatosOportunidade } from "./contatos-oportunidade";
import { CHAVE, hora, lerForm, nulo, numeroOuNulo, useInvalidarComercial, useOpcoes, useUsuarios } from "./dados";

export function AtividadeForm({
  aberto,
  onFechar,
  atividade,
  inicial,
  titulo,
  aoSalvar,
  aviso,
  cabecalho,
}: {
  aberto: boolean;
  onFechar: () => void;
  atividade?: Atividade | null;
  inicial?: Partial<AtividadeEntrada>;
  titulo?: string;
  aoSalvar?: (a: Atividade) => void;
  aviso?: React.ReactNode;
  cabecalho?: React.ReactNode;
}) {
  return (
    <Drawer aberto={aberto} onFechar={onFechar} largura="metade" titulo={titulo ?? (atividade ? "Editar atividade" : "Nova atividade")}>
      {aberto && (
        <>
          {cabecalho}
          <Corpo key={atividade?.id ?? "nova"} atividade={atividade} inicial={inicial} onFechar={onFechar} aoSalvar={aoSalvar} aviso={aviso} />
          <Anexos objeto="atividade" id={atividade?.id} className="mt-6" />
        </>
      )}
    </Drawer>
  );
}

/** A rota pode devolver `[{valor, rotulo}]`, `[{id, nome}]` ou pares `[valor, rotulo]`; normaliza para FusoOpcao. */
type FusoApi = FusoOpcao | { id: string; nome: string } | [string, string];
function normalizarFusos(lista: FusoApi[]): FusoOpcao[] {
  return lista.map((f) => (Array.isArray(f) ? { valor: f[0], rotulo: f[1] } : "valor" in f ? f : { valor: f.id, rotulo: f.nome }));
}

function useFusos() {
  return useQuery({
    queryKey: [CHAVE, "atividades", "fusos"],
    queryFn: async () => normalizarFusos(await api.get<FusoApi[]>("/comercial/atividades/fusos")),
    staleTime: 60 * 60_000,
    meta: { silencioso: true },
  });
}

function Corpo({
  atividade,
  inicial,
  onFechar,
  aoSalvar,
  aviso,
}: {
  atividade?: Atividade | null;
  inicial?: Partial<AtividadeEntrada>;
  onFechar: () => void;
  aoSalvar?: (a: Atividade) => void;
  aviso?: React.ReactNode;
}) {
  const { usuario } = useAuth();
  const { data: opcoes } = useOpcoes();
  const { data: usuarios } = useUsuarios();
  const { data: fusosApi } = useFusos();
  const invalidar = useInvalidarComercial();
  const base: Partial<AtividadeEntrada> = atividade ?? inicial ?? {};
  const [tipo, setTipo] = useState<TipoAtividade>(base.tipo ?? "tarefa");
  const [oportunidadeId, setOportunidadeId] = useState<string>(String(base.oportunidade_id ?? ""));
  const [marcados, setMarcados] = useState<Set<number>>(() => new Set(base.participantes_ids ?? []));
  const [novoContato, setNovoContato] = useState(false);
  const opId = oportunidadeId ? Number(oportunidadeId) : null;
  const { data: contatos, isPending: carregandoContatos } = useContatosOportunidade(opId);
  const associar = useAssociarContato(opId, (c) => {
    setNovoContato(false);
    if (c) setMarcados((m) => new Set(m).add(c.pessoa_id));
  });

  const fusoAtual = base.fuso ?? "America/Sao_Paulo";
  const fusos = fusosApi && fusosApi.length > 0 ? fusosApi : FUSOS_BRASIL;
  // atividade antiga com fuso fora da lista continua válida até alguém trocar
  const fusosComAtual = fusos.some((f) => f.valor === fusoAtual) ? fusos : [...fusos, { valor: fusoAtual, rotulo: `${fusoAtual} (atual)` }];
  const reuniao = tipo === "reuniao";
  // tarefa com roteiro ou fluxo (ou preparada pelo roteiro) não troca de oportunidade
  const vinculada = !!(atividade?.playbook_versao_id || atividade?.playbook_aplicacao_id || atividade?.fluxo_execucao_id || (!atividade && inicial?.playbook_aplicacao_id));

  const salvar = useMutation({
    mutationFn: (corpo: AtividadeEntrada) =>
      atividade ? api.patch<Atividade>(`/comercial/atividades/${atividade.id}`, corpo) : api.post<Atividade>("/comercial/atividades", corpo),
    onSuccess: (a) => {
      invalidar();
      notificar(atividade ? "Atividade atualizada" : inicial?.playbook_aplicacao_id ? "Atividade salva e vinculada ao roteiro" : "Atividade registrada");
      if (a.aviso) notificar(a.aviso);
      aoSalvar?.(a);
      onFechar();
    },
  });

  function enviar(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = lerForm(e.currentTarget);
    if (reuniao && (!f.hora_inicio || !f.hora_fim || f.hora_fim <= f.hora_inicio)) {
      notificar("Reunião exige início e fim válido no mesmo dia");
      return;
    }
    // com oportunidade: participantes são contatos dela (o servidor monta o texto); sem: texto livre
    const validos = new Set((contatos ?? []).map((c) => c.pessoa_id));
    const ids = opId ? [...marcados].filter((id) => validos.has(id)) : [];
    salvar.mutate({
      assunto: f.assunto.trim(),
      tipo: f.tipo as TipoAtividade,
      responsavel_id: numeroOuNulo(f.responsavel_id),
      oportunidade_id: opId,
      empresa_id: numeroOuNulo(f.empresa_id),
      prazo: f.prazo,
      hora_inicio: nulo(f.hora_inicio),
      hora_fim: reuniao ? nulo(f.hora_fim) : null,
      fuso: nulo(f.fuso),
      participantes_ids: ids,
      // tirou todos os contatos marcados antes: limpa o texto montado a partir deles
      ...(opId ? (ids.length === 0 && (base.participantes_ids ?? []).length > 0 ? { participantes: null } : {}) : { participantes: nulo(f.participantes) }),
      canal: nulo(f.canal),
      objetivo: nulo(f.objetivo),
      resultado: nulo(f.resultado),
      ...(atividade ? {} : { origem: inicial?.origem ?? "manual" }),
      // preparada pelo roteiro: referência ao playbook de origem (+ revisão da oportunidade p/ a próxima ação)
      ...(!atividade && inicial?.playbook_aplicacao_id
        ? {
            playbook_aplicacao_id: inicial.playbook_aplicacao_id,
            playbook_versao_id: inicial.playbook_versao_id ?? null,
            oportunidade_carimbo: inicial.oportunidade_carimbo ?? null,
          }
        : {}),
    });
  }

  const alternar = (id: number) =>
    setMarcados((m) => {
      const n = new Set(m);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  return (
    <form id="form-atividade" onSubmit={enviar}>
      <GradeDrawer>
        <CampoDrawer rotulo="Assunto" obrigatorio className="col-span-full">
          <Input name="assunto" required defaultValue={base.assunto ?? ""} maxLength={200} />
        </CampoDrawer>
        <CampoDrawer rotulo="Tipo" obrigatorio>
          <NativeSelect name="tipo" value={tipo} onChange={(e) => setTipo(e.target.value as TipoAtividade)}>
            {TIPOS_ATIVIDADE.map((t) => (
              <option key={t.valor} value={t.valor}>
                {t.rotulo}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Responsável" obrigatorio>
          <NativeSelect name="responsavel_id" defaultValue={String(base.responsavel_id ?? usuario?.id ?? "")}>
            {(usuarios ?? []).map((u) => (
              <option key={u.id} value={u.id}>
                {u.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Empresa">
          <NativeSelect name="empresa_id" defaultValue={String(base.empresa_id ?? "")}>
            <option value="">Da oportunidade / sem empresa</option>
            {(opcoes?.empresas ?? []).map((e) => (
              <option key={e.id} value={e.id}>
                {e.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer
          rotulo="Oportunidade"
          dica={vinculada ? "Preserve a oportunidade vinculada ao roteiro desta tarefa. Crie outra atividade para um negócio diferente." : undefined}
        >
          <NativeSelect
            name="oportunidade_id"
            value={oportunidadeId}
            disabled={vinculada}
            onChange={(e) => {
              setOportunidadeId(e.target.value);
              setMarcados(new Set());
              setNovoContato(false);
            }}
          >
            <option value="">Sem oportunidade</option>
            {(opcoes?.oportunidades ?? [])
              .filter((o) => o.resultado === "aberta" || o.id === base.oportunidade_id)
              .map((o) => (
                <option key={o.id} value={o.id}>
                  {o.nome}
                </option>
              ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Prazo / data" obrigatorio>
          <Input name="prazo" type="date" required defaultValue={base.prazo ?? hojeISO()} />
        </CampoDrawer>
        <CampoDrawer rotulo="Fuso">
          <NativeSelect name="fuso" defaultValue={fusoAtual}>
            {fusosComAtual.map((z) => (
              <option key={z.valor} value={z.valor}>
                {z.rotulo}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <LinhaCampos className="col-span-full">
          <CampoDrawer rotulo="Horário" obrigatorio={reuniao}>
            <Input name="hora_inicio" type="time" defaultValue={hora(base.hora_inicio)} required={reuniao} />
          </CampoDrawer>
          {reuniao && (
            <CampoDrawer rotulo="Horário final" obrigatorio>
              <Input name="hora_fim" type="time" defaultValue={hora(base.hora_fim)} required />
            </CampoDrawer>
          )}
        </LinhaCampos>

        {opId ? (
          <div className="col-span-full">
            <div className="mb-[7px] flex items-center justify-between gap-2">
              <span className="text-xs">Participantes / destinatário</span>
              {!novoContato && (
                <Button type="button" variant="ghost" size="sm" onClick={() => setNovoContato(true)}>
                  + Novo contato
                </Button>
              )}
            </div>
            {carregandoContatos ? (
              <p className="text-sm text-muted">Carregando contatos da oportunidade…</p>
            ) : (contatos ?? []).length === 0 ? (
              <p className="text-sm text-muted">A oportunidade ainda não tem contatos. Cadastre um em “+ Novo contato”.</p>
            ) : (
              <ul className="grid gap-1.5 sm:grid-cols-2" aria-label="Contatos da oportunidade">
                {(contatos ?? []).map((c) => (
                  <li key={c.pessoa_id}>
                    <label className="flex cursor-pointer items-start gap-2 rounded-[7px] border border-line p-2 text-sm hover:border-primary">
                      <input type="checkbox" className="mt-0.5 accent-primary" checked={marcados.has(c.pessoa_id)} onChange={() => alternar(c.pessoa_id)} />
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{c.nome}</span>
                        <span className="block truncate text-xs text-muted">{c.email ?? c.telefone ?? c.cargo ?? "Sem e-mail"}</span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
            {!!base.participantes && (base.participantes_ids ?? []).length === 0 && (
              <p className="mt-2 text-xs text-muted">Registrado antes como texto: {base.participantes}</p>
            )}
            {novoContato && (
              <NovoContatoForm className="mt-3" pendente={associar.isPending} onCancelar={() => setNovoContato(false)} onSalvar={(corpo) => associar.mutate(corpo)} />
            )}
          </div>
        ) : (
          <CampoDrawer
            rotulo="Participantes / destinatário"
            className="col-span-full"
            dica="Sem oportunidade, escreva os participantes. Com oportunidade, escolha entre os contatos dela."
          >
            <Input name="participantes" defaultValue={base.participantes ?? ""} />
          </CampoDrawer>
        )}

        <CampoDrawer rotulo="Link / telefone / endereço" className="col-span-full">
          <Input name="canal" defaultValue={base.canal ?? ""} />
        </CampoDrawer>
        <CampoDrawer rotulo="Objetivo / roteiro">
          <Textarea name="objetivo" defaultValue={base.objetivo ?? ""} />
        </CampoDrawer>
        <CampoDrawer rotulo="Resultado / observações">
          <Textarea name="resultado" defaultValue={base.resultado ?? ""} />
        </CampoDrawer>
      </GradeDrawer>
      {aviso && <div className="mt-4 rounded-[8px] border-l-[3px] border-accent bg-accent/10 px-3 py-2.5 text-sm">{aviso}</div>}
      <p className="mt-4 text-xs text-muted">Atividade agenda trabalho. Não envia mensagens ou convites.</p>
      <div className="mt-5 flex gap-2">
        <Button type="submit" disabled={salvar.isPending}>
          {salvar.isPending && <Loader2 className="animate-spin" />}
          Salvar atividade
        </Button>
        <Button type="button" variant="outline" onClick={onFechar}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
