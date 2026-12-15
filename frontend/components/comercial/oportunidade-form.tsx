"use client";

/**
 * OportunidadeForm — drawer "Nova oportunidade" e "Editar oportunidade".
 *
 * Props:
 *  - `aberto`, `onFechar`
 *  - `oportunidade?: Oportunidade | null`  edição (inclui troca de etapa e funil)
 *  - `funilId?: number | null`             funil pré-selecionado na criação
 *  - `aoSalvar?: (o: Oportunidade) => void`
 *
 * Empresa: seleção única da base compartilhada + "+ Empresa" abre o cadastro completo (Núcleo) e já seleciona a
 * empresa criada. Contato: seleção das pessoas da empresa + "+ Contato" abre o cadastro completo de Pessoa (já com a
 * empresa) e associa à oportunidade. Depois do contato: Previsão de fechamento · Interesse · Valor recorrente ·
 * Frequência · Valor do contrato (+ Valor único, usado no fechamento). Com condições comerciais, os valores e a
 * frequência ficam somente leitura ("calculado das condições comerciais"). Venda ganha não muda valor por aqui.
 * Campos padrões seguem "Campos de dados" e os personalizados aparecem conforme "Exibir na etapa".
 */
import { useMutation } from "@tanstack/react-query";
import { Loader2, Plus } from "lucide-react";
import { useState } from "react";

import { SeletorEmpresa } from "@/components/cadastros/seletor-empresa";
import { CamposPersonalizados } from "@/components/cadastros/campos-personalizados";
import { useCamposPadroes } from "@/components/cadastros/campos-padroes";
import { Dinheiro } from "@/components/flic/dinheiro";
import { CampoDrawer, Drawer, GradeDrawer } from "@/components/flic/drawer";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { NovaEmpresaDrawer } from "@/components/nucleo/nova-empresa-drawer";
import { NovaPessoaDrawer } from "@/components/nucleo/nova-pessoa-drawer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  FREQUENCIAS_OP,
  type Frequencia,
  INTERESSES,
  interesseDe,
  type Oportunidade,
  type OportunidadeEntrada,
  rotuloFrequencia,
} from "@/lib/tipos-comercial";
import type { ValoresCampos } from "@/lib/tipos-nucleo";

import { lerForm, nulo, numeroOuNulo, useInvalidarComercial, useOpcoes, useUsuarios } from "./dados";

export function OportunidadeForm({
  aberto,
  onFechar,
  oportunidade,
  funilId,
  aoSalvar,
}: {
  aberto: boolean;
  onFechar: () => void;
  oportunidade?: Oportunidade | null;
  funilId?: number | null;
  aoSalvar?: (o: Oportunidade) => void;
}) {
  return (
    <Drawer
      aberto={aberto}
      onFechar={onFechar}
      largura="metade"
      titulo={oportunidade ? "Editar oportunidade" : "Nova oportunidade"}
      descricao={oportunidade ? oportunidade.titulo : "Comece com o essencial. Enriqueça no momento certo."}
    >
      {aberto && <Corpo key={oportunidade?.id ?? "nova"} oportunidade={oportunidade} funilId={funilId} onFechar={onFechar} aoSalvar={aoSalvar} />}
    </Drawer>
  );
}

/** Valor da API ("1200.00") → valor do input numérico ("" quando zero/ausente na criação). */
const paraInput = (v: string | null | undefined, criando: boolean) => (v == null || (criando && Number(v) === 0) ? "" : String(Number(v)));

/** Σ da recorrência: equivalente mensal (mesmos fatores do servidor, 2 casas) × vigência. */
const FATOR_MENSAL: Record<string, number> = { diaria: 30, semanal: 52 / 12, mensal: 1, semestral: 1 / 6, anual: 1 / 12 };
const totalRecorrencia = (valor: string, frequencia: string, meses: number) =>
  ((Math.round(Number(valor) * (FATOR_MENSAL[frequencia] ?? 1) * 100) * meses) / 100).toFixed(2);

function Corpo({
  oportunidade: o,
  funilId,
  onFechar,
  aoSalvar,
}: {
  oportunidade?: Oportunidade | null;
  funilId?: number | null;
  onFechar: () => void;
  aoSalvar?: (o: Oportunidade) => void;
}) {
  const { usuario, pode } = useAuth();
  const { data: opcoes } = useOpcoes();
  const { data: usuarios } = useUsuarios();
  const invalidar = useInvalidarComercial();
  const funis = opcoes?.funis ?? [];
  const [funil, setFunil] = useState<string>(String(o?.funil_id ?? funilId ?? funis[0]?.id ?? ""));
  const funilAtual = funis.find((f) => String(f.id) === funil);
  const cp = useCamposPadroes("oportunidade");
  const [campos, setCampos] = useState<ValoresCampos>((o?.campos_custom ?? {}) as ValoresCampos);
  // etapa escolhida no select (null = a do registro, ou a 1ª do funil na criação)
  const [etapaEscolhida, setEtapaEscolhida] = useState<string | null>(null);
  const etapaPadrao = o && o.funil_id === Number(funil) ? (o.etapa_id ?? null) : (funilAtual?.etapas[0]?.id ?? null);
  const etapaAtual = etapaEscolhida != null ? Number(etapaEscolhida) : etapaPadrao;
  const [empresaId, setEmpresaId] = useState<number | null>(o?.empresa_id ?? null);
  const [contatoId, setContatoId] = useState<string>(String(o?.contato_id ?? ""));
  // pessoa recém-cadastrada pelo "+ Contato" (até a lista de opções recarregar)
  const [contatoNovo, setContatoNovo] = useState<{ id: number; nome: string } | null>(null);
  const [frequencia, setFrequencia] = useState<string>(o?.frequencia ?? "mensal");
  const [recorrente, setRecorrente] = useState<string>(String(paraInput(o?.valor_recorrente ?? o?.valor_recorrente_mensal, !o) ?? ""));
  const vigencia = o?.vigencia_meses ?? 12;
  const temRecorrencia = Number(recorrente) > 0;
  const contratoRecorrente = totalRecorrencia(recorrente, frequencia, vigencia);
  const [novaEmpresa, setNovaEmpresa] = useState(false);
  const [novoContato, setNovoContato] = useState(false);
  const ganha = o?.resultado === "ganha";
  const aberta = !o || o.resultado === "aberta";
  const restrito = !!usuario?.somente_meus_registros;
  const calculado = !!o?.tem_itens;
  const valoresTravados = ganha || calculado;

  const pessoas = (opcoes?.pessoas ?? []).filter((p) => empresaId == null || p.empresa_id === empresaId || String(p.id) === contatoId);
  const temContatoNovo = contatoNovo && !pessoas.some((p) => p.id === contatoNovo.id);

  const salvar = useMutation({
    // o contato escolhido já entra na lista de contatos da oportunidade (o servidor associa)
    mutationFn: (corpo: OportunidadeEntrada) =>
      o ? api.patch<Oportunidade>(`/comercial/oportunidades/${o.id}`, corpo) : api.post<Oportunidade>("/comercial/oportunidades", corpo),
    onSuccess: (r) => {
      invalidar();
      notificar(o ? "Dados comerciais atualizados" : "Oportunidade criada no funil selecionado");
      aoSalvar?.(r);
      onFechar();
    },
  });

  function enviar(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = lerForm(e.currentTarget);
    if ((o || cp.obrigatorio("empresa_id")) && cp.visivel("empresa_id") && !empresaId) {
      notificar("Informe a empresa da oportunidade.");
      return;
    }
    // campo padrão invisível não vai no corpo (undefined some no JSON): o valor gravado fica como está
    const se = <T,>(campo: string, v: T): T | undefined => (cp.visivel(campo) ? v : undefined);
    const corpo: OportunidadeEntrada & { campos_custom?: ValoresCampos } = {
      titulo: f.titulo.trim(),
      funil_id: Number(f.funil_id || funil),
      ...(cp.visivel("empresa_id") ? { empresa_id: empresaId } : {}),
      responsavel_id: numeroOuNulo(f.responsavel_id),
      contato_id: se("contato_id", numeroOuNulo(contatoId)),
      previsao_fechamento: se("previsao_fechamento", nulo(f.previsao_fechamento)),
      interesse: nulo(f.interesse),
      origem: se("origem", nulo(f.origem)),
      necessidade: se("necessidade", nulo(f.necessidade)),
      decisor: se("decisor", nulo(f.decisor)),
      orcamento_concorrencia: se("orcamento_concorrencia", nulo(f.orcamento_concorrencia)),
      criterio_sucesso: se("criterio_sucesso", nulo(f.criterio_sucesso)),
    };
    if (JSON.stringify(campos) !== JSON.stringify(o?.campos_custom ?? {})) corpo.campos_custom = campos;
    if (!valoresTravados) {
      // "valor único" saiu da tela: com recorrência o servidor calcula o contrato; sem, o total digitado é o contrato
      corpo.valor_unico = temRecorrencia ? "0" : (nulo(f.valor_contrato) ?? "0");
      corpo.valor_recorrente = nulo(f.valor_recorrente) ?? "0";
      corpo.frequencia = (nulo(f.frequencia) as Frequencia | null) ?? null;
      corpo.valor_contrato = temRecorrencia ? contratoRecorrente : corpo.valor_unico;
    }
    if (o && aberta && f.etapa_id) corpo.etapa_id = Number(f.etapa_id);
    salvar.mutate(corpo);
  }

  const dicaCalculado = ganha ? "Venda ganha: ajuste pela revisão financeira." : calculado ? "Calculado das condições comerciais." : undefined;

  return (
    <>
      <form onSubmit={enviar}>
        <GradeDrawer>
          <CampoDrawer rotulo="Título" obrigatorio className="col-span-full">
            <Input name="titulo" required maxLength={200} defaultValue={o?.titulo ?? ""} placeholder="Ex.: Consultoria de expansão" />
          </CampoDrawer>
          <CampoDrawer rotulo="Funil" obrigatorio>
            <NativeSelect
              name="funil_id"
              value={funil}
              onChange={(e) => {
                setFunil(e.target.value);
                setEtapaEscolhida(null);
              }}
              disabled={!aberta}
              required
            >
              {funis.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.nome}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
          {o && aberta && (
            <CampoDrawer rotulo="Etapa" dica="Ganho e Perdido ficam no detalhe da oportunidade.">
              <NativeSelect name="etapa_id" key={funil} value={String(etapaAtual ?? "")} onChange={(e) => setEtapaEscolhida(e.target.value)}>
                {(funilAtual?.etapas ?? []).map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.nome}
                  </option>
                ))}
              </NativeSelect>
            </CampoDrawer>
          )}
          {cp.visivel("empresa_id") && (
            <CampoDrawer rotulo="Empresa" obrigatorio={!!o || cp.obrigatorio("empresa_id")}>
              <SeletorEmpresa
                valor={empresaId}
                permitirCriar={false}
                placeholder="Selecionar empresa"
                onChange={(id) => {
                  setEmpresaId(id);
                  if (id !== empresaId) setContatoId("");
                }}
              />
              {pode("nucleo.cadastros.editar") && (
                <Button type="button" variant="link" size="sm" className="mt-1 h-auto px-0" onClick={() => setNovaEmpresa(true)}>
                  <Plus /> Empresa
                </Button>
              )}
            </CampoDrawer>
          )}
          <CampoDrawer rotulo="Responsável" obrigatorio>
            <NativeSelect name="responsavel_id" defaultValue={String(o?.responsavel_id ?? usuario?.id ?? "")} disabled={restrito}>
              {(usuarios ?? []).map((u) => (
                <option key={u.id} value={u.id}>
                  {u.nome}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
          {cp.visivel("contato_id") && (
            <CampoDrawer rotulo="Contato" obrigatorio={cp.obrigatorio("contato_id")}>
              <NativeSelect value={contatoId} onChange={(e) => setContatoId(e.target.value)} required={cp.obrigatorio("contato_id")}>
                <option value="">{empresaId == null ? "Escolha a empresa primeiro" : "Não informado"}</option>
                {pessoas.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nome}
                  </option>
                ))}
                {temContatoNovo && <option value={contatoNovo.id}>{contatoNovo.nome}</option>}
              </NativeSelect>
              {pode("nucleo.cadastros.editar") && (
                <Button type="button" variant="link" size="sm" className="mt-1 h-auto px-0" onClick={() => setNovoContato(true)}>
                  <Plus /> Contato
                </Button>
              )}
            </CampoDrawer>
          )}
          {cp.visivel("previsao_fechamento") && (
            <CampoDrawer rotulo="Previsão de fechamento" obrigatorio={cp.obrigatorio("previsao_fechamento")}>
              <Input name="previsao_fechamento" type="date" defaultValue={o?.previsao_fechamento ?? ""} required={cp.obrigatorio("previsao_fechamento")} />
            </CampoDrawer>
          )}
          <CampoDrawer rotulo="Interesse">
            <NativeSelect name="interesse" defaultValue={o ? (interesseDe(o.interesse) ?? "") : "medio"}>
              <option value="">Não informado</option>
              {INTERESSES.map((i) => (
                <option key={i.valor} value={i.valor}>
                  {i.rotulo}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
          {valoresTravados && o ? (
            <>
              <CampoDrawer rotulo="Valor recorrente (R$)" dica={dicaCalculado}>
                <ValorFixo>
                  <Dinheiro valor={o.valor_recorrente ?? o.valor_recorrente_mensal} />
                </ValorFixo>
              </CampoDrawer>
              <CampoDrawer rotulo="Frequência" dica={dicaCalculado}>
                <ValorFixo>{rotuloFrequencia(o.frequencia)}</ValorFixo>
              </CampoDrawer>
              <CampoDrawer rotulo="Valor do contrato (R$)" dica={dicaCalculado}>
                <ValorFixo>
                  <Dinheiro valor={o.valor_contrato ?? "0"} />
                </ValorFixo>
              </CampoDrawer>
            </>
          ) : (
            <>
              <CampoDrawer rotulo="Valor recorrente (R$)" dica="Por período da frequência.">
                <Input name="valor_recorrente" type="number" min={0} step="0.01" value={recorrente} onChange={(e) => setRecorrente(e.target.value)} />
              </CampoDrawer>
              <CampoDrawer rotulo="Frequência">
                <NativeSelect name="frequencia" value={frequencia} onChange={(e) => setFrequencia(e.target.value)}>
                  {FREQUENCIAS_OP.map((x) => (
                    <option key={x.valor} value={x.valor}>
                      {x.rotulo}
                    </option>
                  ))}
                </NativeSelect>
              </CampoDrawer>
              {temRecorrencia ? (
                <CampoDrawer rotulo="Valor do contrato (R$)" dica={`Soma da recorrência em ${vigencia} meses. A vigência muda em Produtos e serviços.`}>
                  <ValorFixo>
                    <Dinheiro valor={contratoRecorrente} />
                  </ValorFixo>
                </CampoDrawer>
              ) : (
                <CampoDrawer rotulo="Valor do contrato (R$)" dica="Sem recorrência, informe o total do contrato.">
                  <Input name="valor_contrato" type="number" min={0} step="0.01" defaultValue={paraInput(o?.valor_contrato, !o)} />
                </CampoDrawer>
              )}
            </>
          )}
          <details className="col-span-full rounded-[8px] border border-line p-3" open={!!(o?.necessidade || o?.decisor)}>
            <summary className="cursor-pointer text-sm font-semibold">Qualificação e estratégia</summary>
            {cp.visivel("origem") && (
              <CampoDrawer rotulo="Origem / canal" obrigatorio={cp.obrigatorio("origem")}>
                <Input name="origem" defaultValue={o?.origem ?? ""} maxLength={100} required={cp.obrigatorio("origem")} />
              </CampoDrawer>
            )}
            {cp.visivel("necessidade") && (
              <CampoDrawer rotulo="Necessidade e impacto" obrigatorio={cp.obrigatorio("necessidade")}>
                <Textarea name="necessidade" defaultValue={o?.necessidade ?? ""} required={cp.obrigatorio("necessidade")} />
              </CampoDrawer>
            )}
            {cp.visivel("decisor") && (
              <CampoDrawer rotulo="Decisor e processo de compra" obrigatorio={cp.obrigatorio("decisor")}>
                <Input name="decisor" defaultValue={o?.decisor ?? ""} maxLength={200} required={cp.obrigatorio("decisor")} />
              </CampoDrawer>
            )}
            {cp.visivel("orcamento_concorrencia") && (
              <CampoDrawer rotulo="Orçamento / concorrente" obrigatorio={cp.obrigatorio("orcamento_concorrencia")}>
                <Input name="orcamento_concorrencia" defaultValue={o?.orcamento_concorrencia ?? ""} required={cp.obrigatorio("orcamento_concorrencia")} />
              </CampoDrawer>
            )}
            {cp.visivel("criterio_sucesso") && (
              <CampoDrawer rotulo="Critério de sucesso" obrigatorio={cp.obrigatorio("criterio_sucesso")}>
                <Input name="criterio_sucesso" defaultValue={o?.criterio_sucesso ?? ""} required={cp.obrigatorio("criterio_sucesso")} />
              </CampoDrawer>
            )}
          </details>
          <div className="col-span-full">
            <CamposPersonalizados
              objeto="oportunidade"
              valores={campos}
              onChange={setCampos}
              etapaId={etapaAtual}
              exibicao={{
                funilId: Number(funil) || null,
                etapaId: etapaAtual,
                ordemDe: (id) => funilAtual?.etapas.find((e) => e.id === id)?.ordem ?? null,
              }}
            />
          </div>
        </GradeDrawer>
        {!o && <p className="mt-4 text-xs text-muted">A oportunidade nasce na primeira etapa do funil. Produtos e serviços entram nas condições comerciais, no detalhe.</p>}
        <div className="mt-5 flex gap-2">
          <Button type="submit" disabled={salvar.isPending || !pode("comercial.oportunidades.editar")}>
            {salvar.isPending && <Loader2 className="animate-spin" />}
            Salvar oportunidade
          </Button>
          <Button type="button" variant="outline" onClick={onFechar}>
            Cancelar
          </Button>
        </div>
      </form>
      <NovaEmpresaDrawer
        aberto={novaEmpresa}
        onFechar={() => setNovaEmpresa(false)}
        onCriada={(e) => {
          invalidar();
          setEmpresaId(e.id);
          setContatoId("");
        }}
      />
      <NovaPessoaDrawer
        aberto={novoContato}
        onFechar={() => setNovoContato(false)}
        empresaId={empresaId}
        onCriada={(p) => {
          invalidar();
          setContatoNovo({ id: p.id, nome: p.nome });
          setContatoId(String(p.id));
        }}
      />
    </>
  );
}

/** Valor somente leitura no lugar do campo (mesma altura do input). */
function ValorFixo({ children }: { children: React.ReactNode }) {
  return <div className="flex h-9 items-center rounded-[8px] border border-line bg-subtle px-3 text-sm">{children}</div>;
}
