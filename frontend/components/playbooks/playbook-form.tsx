"use client";

/**
 * PlaybookForm (T04) — drawer "Novo playbook" / "Configurar playbook".
 *
 * Props:
 *  - `aberto`, `onFechar`
 *  - `playbook?: Playbook | null`   edição
 *  - `inicial?: { nome?, funil_id?, etapa_id?, responsavel_id? }`  "Criar roteiro desta etapa" (vindo da oportunidade)
 *  - `aoSalvar?: (p: Playbook) => void`
 *
 * Campos na ordem da especificação: nome, funil, etapa (só as do funil), objetivo, perguntas e orientações (lista com
 * identificação estável), critérios para avançar (≥ 1), objeções, próxima ação sugerida, responsável pelo conteúdo,
 * situação (Ativo/Pausado). Um só roteiro ativo por funil+etapa: o conflito aparece ANTES de salvar (o servidor
 * também recusa). Mudança de conteúdo gera versão nova no servidor; tarefas antigas preservam a versão recebida.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2, Plus, X } from "lucide-react";
import { useState } from "react";

import { CHAVE, useInvalidarComercial, useOpcoes, useUsuarios } from "@/components/comercial/dados";
import { CampoDrawer, Drawer } from "@/components/flic/drawer";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dataHora } from "@/lib/format";
import type { ItemRoteiro, ItemRoteiroEntrada, Playbook, PlaybookEntrada } from "@/lib/tipos-comercial";

import { ROTAS_PLAYBOOK } from "./rotas";

export interface InicialPlaybook {
  nome?: string;
  funil_id?: number | null;
  etapa_id?: number | null;
  responsavel_id?: number | null;
}

/** Item em edição: `id` estável quando já existe; item novo vai sem `id` (o servidor numera). `chave` só para a lista. */
type ItemEdicao = { chave: string; id?: string; texto: string };

let seq = 0;
const novaChave = () => `novo-${++seq}`;
const paraEdicao = (itens: ItemRoteiro[]): ItemEdicao[] => itens.map((i) => ({ chave: i.id, id: i.id, texto: i.texto }));
const paraEntrada = (itens: ItemEdicao[]): ItemRoteiroEntrada[] =>
  itens.map((i) => ({ ...(i.id ? { id: i.id } : {}), texto: i.texto.trim() })).filter((i) => i.texto);

/** Todos os playbooks (ativos e pausados) — catálogo e checagem de conflito. */
export function useCatalogoPlaybooks() {
  return useQuery({
    queryKey: [CHAVE, "playbooks", "todos"],
    queryFn: () => api.get<Playbook[]>(ROTAS_PLAYBOOK.catalogo, { incluir_inativos: true }),
  });
}

export function PlaybookForm({
  aberto,
  onFechar,
  playbook,
  inicial,
  aoSalvar,
}: {
  aberto: boolean;
  onFechar: () => void;
  playbook?: Playbook | null;
  inicial?: InicialPlaybook;
  aoSalvar?: (p: Playbook) => void;
}) {
  return (
    <Drawer aberto={aberto} onFechar={onFechar} rotulo="PLAYBOOK / ROTEIRO COMERCIAL" titulo={playbook ? "Configurar playbook" : "Novo playbook"}>
      {aberto && <Corpo key={playbook?.id ?? "novo"} playbook={playbook ?? null} inicial={inicial} onFechar={onFechar} aoSalvar={aoSalvar} />}
    </Drawer>
  );
}

function ListaEditavel({
  rotulo,
  itens,
  onChange,
  adicionar,
  obrigatorio,
  placeholder,
  disabled,
}: {
  rotulo: string;
  itens: ItemEdicao[];
  onChange: (i: ItemEdicao[]) => void;
  adicionar: string;
  obrigatorio?: boolean;
  placeholder: string;
  disabled?: boolean;
}) {
  return (
    <CampoDrawer rotulo={rotulo} obrigatorio={obrigatorio}>
      <ol className="space-y-2">
        {itens.map((item, idx) => (
          <li key={item.chave} className="flex items-center gap-2">
            <span className="num w-6 shrink-0 text-right text-xs text-muted">{idx + 1}.</span>
            <Input
              aria-label={`${rotulo} ${idx + 1}`}
              value={item.texto}
              placeholder={placeholder}
              maxLength={500}
              disabled={disabled}
              onChange={(e) => onChange(itens.map((x) => (x.chave === item.chave ? { ...x, texto: e.target.value } : x)))}
            />
            {!disabled && (
              <Button type="button" variant="ghost" size="icon-sm" aria-label="Remover item" onClick={() => onChange(itens.filter((x) => x.chave !== item.chave))}>
                <X />
              </Button>
            )}
          </li>
        ))}
      </ol>
      {!disabled && (
        <Button type="button" variant="ghost" size="sm" className="mt-2" onClick={() => onChange([...itens, { chave: novaChave(), texto: "" }])}>
          <Plus /> {adicionar}
        </Button>
      )}
    </CampoDrawer>
  );
}

function Corpo({
  playbook: p,
  inicial,
  onFechar,
  aoSalvar,
}: {
  playbook: Playbook | null;
  inicial?: InicialPlaybook;
  onFechar: () => void;
  aoSalvar?: (p: Playbook) => void;
}) {
  const { pode, usuario } = useAuth();
  const editar = pode("comercial.recursos.editar");
  const { data: opcoes } = useOpcoes();
  const { data: usuarios } = useUsuarios();
  const { data: catalogo } = useCatalogoPlaybooks();
  const invalidar = useInvalidarComercial();
  const funis = opcoes?.funis ?? [];

  const [nome, setNome] = useState(p?.nome ?? inicial?.nome ?? "");
  const [funilId, setFunilId] = useState(String(p?.funil_id ?? inicial?.funil_id ?? ""));
  const [etapaId, setEtapaId] = useState(String(p?.etapa_id ?? inicial?.etapa_id ?? ""));
  const [objetivo, setObjetivo] = useState(p?.objetivo ?? "");
  const [perguntas, setPerguntas] = useState<ItemEdicao[]>(() => paraEdicao(p?.perguntas ?? []));
  const [criterios, setCriterios] = useState<ItemEdicao[]>(() => {
    const c = paraEdicao(p?.criterios ?? []);
    return c.length ? c : [{ chave: novaChave(), texto: "" }];
  });
  const [objecoes, setObjecoes] = useState(p?.objecoes ?? "");
  const [proxima, setProxima] = useState(p?.proxima_acao ?? p?.proxima_acao_padrao ?? "");
  const [responsavel, setResponsavel] = useState(String(p?.responsavel_id ?? inicial?.responsavel_id ?? usuario?.id ?? ""));
  const [ativo, setAtivo] = useState(p ? p.ativo : true);

  const funil = funis.find((f) => String(f.id) === funilId);
  const etapas = funil?.etapas ?? [];
  // um só roteiro ativo por funil+etapa: aponta o conflito antes de salvar
  const conflito =
    ativo && funilId && etapaId
      ? (catalogo ?? []).find((x) => x.id !== p?.id && x.ativo && String(x.funil_id) === funilId && String(x.etapa_id) === etapaId)
      : undefined;

  const salvar = useMutation({
    mutationFn: (corpo: PlaybookEntrada) => (p ? api.patch<Playbook>(ROTAS_PLAYBOOK.playbook(p.id), corpo) : api.post<Playbook>(ROTAS_PLAYBOOK.catalogo, corpo)),
    onSuccess: (r) => {
      invalidar();
      notificar(p && r.versao > p.versao ? `Playbook salvo · versão ${r.versao}` : "Playbook disponível para a etapa e para as próximas tarefas.");
      aoSalvar?.(r);
      onFechar();
    },
  });

  function enviar(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const pergs = paraEntrada(perguntas);
    const crits = paraEntrada(criterios);
    if (!nome.trim() || !funilId || !etapaId || !objetivo.trim() || !proxima.trim() || !responsavel) {
      notificar("Defina nome, funil, etapa, objetivo, próxima ação e responsável pelo conteúdo.");
      return;
    }
    if (crits.length === 0) {
      notificar("Informe pelo menos um critério verificável para avançar.");
      return;
    }
    if (conflito) {
      notificar(`Já existe um roteiro ativo nesta etapa: ${conflito.nome}.`);
      return;
    }
    salvar.mutate({
      nome: nome.trim(),
      funil_id: Number(funilId),
      etapa_id: Number(etapaId),
      objetivo: objetivo.trim(),
      perguntas: pergs,
      criterios: crits,
      objecoes: objecoes.trim() || null,
      proxima_acao: proxima.trim(),
      responsavel_id: Number(responsavel),
      ativo,
    });
  }

  return (
    <form id="form-playbook" onSubmit={enviar}>
      {p && (
        <p className="mb-4 text-xs text-muted">
          Versão <span className="num">{p.versao}</span>
          {p.versao_autor_nome ? ` · ${p.versao_autor_nome}` : ""}
          {p.versao_criada_em ? ` · ${dataHora(p.versao_criada_em)}` : ""}
        </p>
      )}
      <fieldset disabled={!editar}>
        <CampoDrawer rotulo="Nome do playbook" obrigatorio>
          <Input value={nome} onChange={(e) => setNome(e.target.value)} required maxLength={150} />
        </CampoDrawer>
        <CampoDrawer rotulo="Funil de aplicação" obrigatorio>
          <NativeSelect
            value={funilId}
            required
            onChange={(e) => {
              setFunilId(e.target.value);
              setEtapaId("");
            }}
          >
            <option value="">Escolha o funil</option>
            {funis.map((f) => (
              <option key={f.id} value={f.id}>
                {f.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Etapa de aplicação" obrigatorio>
          <NativeSelect value={etapaId} required disabled={!funilId} onChange={(e) => setEtapaId(e.target.value)}>
            <option value="">{funilId ? "Escolha a etapa" : "Escolha o funil primeiro"}</option>
            {etapas.map((e) => (
              <option key={e.id} value={e.id}>
                {e.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Objetivo da etapa" obrigatorio>
          <Textarea value={objetivo} onChange={(e) => setObjetivo(e.target.value)} required placeholder="O que deve ser obtido nessa etapa" />
        </CampoDrawer>
        <ListaEditavel
          rotulo="Perguntas e orientações"
          itens={perguntas}
          onChange={setPerguntas}
          adicionar="Adicionar pergunta"
          placeholder="Ex.: Qual problema precisa resolver?"
          disabled={!editar}
        />
        <ListaEditavel
          rotulo="Critérios para avançar"
          itens={criterios}
          onChange={setCriterios}
          adicionar="Adicionar critério"
          placeholder="Ex.: Decisor e processo de compra identificados"
          obrigatorio
          disabled={!editar}
        />
        <CampoDrawer rotulo="Objeções e orientações de resposta">
          <Textarea value={objecoes} onChange={(e) => setObjecoes(e.target.value)} />
        </CampoDrawer>
        <CampoDrawer rotulo="Próxima ação sugerida" obrigatorio dica="Preenche o rascunho da próxima atividade.">
          <Input value={proxima} onChange={(e) => setProxima(e.target.value)} required maxLength={200} />
        </CampoDrawer>
        <CampoDrawer rotulo="Responsável pelo conteúdo" obrigatorio>
          <NativeSelect value={responsavel} required onChange={(e) => setResponsavel(e.target.value)}>
            <option value="">Escolha quem mantém o roteiro</option>
            {(usuarios ?? []).map((u) => (
              <option key={u.id} value={u.id}>
                {u.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Situação" obrigatorio>
          <NativeSelect value={ativo ? "ativo" : "pausado"} onChange={(e) => setAtivo(e.target.value === "ativo")}>
            <option value="ativo">Ativo</option>
            <option value="pausado">Pausado</option>
          </NativeSelect>
        </CampoDrawer>
      </fieldset>

      {conflito && (
        <div className="mt-4 rounded-[8px] border-l-[3px] border-amber bg-amber/10 px-3 py-2.5 text-sm text-amber-ink" role="alert">
          Já existe um roteiro ativo nesta etapa: <strong>{conflito.nome}</strong>. Pause esse roteiro, escolha outra etapa ou salve este como Pausado.
        </div>
      )}
      <p className="mt-4 text-xs text-muted">
        O roteiro ativo aparece nas oportunidades deste funil e desta etapa. Alterações de conteúdo geram uma nova versão; tarefas anteriores preservam a
        orientação recebida.
      </p>
      {editar && (
        <div className="mt-5 flex flex-wrap gap-2">
          <Button type="submit" disabled={salvar.isPending || !!conflito}>
            {salvar.isPending && <Loader2 className="animate-spin" />}
            Salvar playbook
          </Button>
          <Button type="button" variant="outline" onClick={onFechar}>
            Cancelar
          </Button>
        </div>
      )}
    </form>
  );
}
