"use client";

/**
 * T02 — Criação do fluxo em 4 passos (protótipo v9 `wfEditor`): Aplicação · Regra · Responsáveis · Conferir.
 * Os dados ficam no estado ao avançar e voltar. Em "Geral" cada passo mostra os parâmetros do Comercial e do
 * Financeiro separados; "Playbook de apoio no Comercial" só existe no ramo comercial.
 * Conferir chama `POST /orquestracao/fluxos/conferir` (frase + conflitos, sem salvar); Salvar rascunho grava;
 * Ativar fluxo grava e ativa (o servidor recusa conflito e aponta qual fluxo revisar).
 *
 * Props: `{ inicial: { id: number | null; dados: FluxoIn }; apoio: Apoio; onFechar; onSalvo; onTrocarModelo? }`.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { useState } from "react";

import { CampoDrawer, Drawer, LinhaCampos } from "@/components/flic/drawer";
import { Etiqueta } from "@/components/flic/etiqueta";
import { NativeSelect } from "@/components/flic/form";
import { Passos } from "@/components/flic/passos";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type {
  AplicacaoFluxo,
  ConferenciaFluxo,
  Fluxo,
  FluxoIn,
  FormaDistribuicao,
  ModeloFluxo,
  ModoPlaybook,
  ModuloFluxo,
  OrigemLead,
  RamoFluxo,
  RegraFluxo,
} from "@/lib/tipos-fluxos";

import {
  APLICACOES,
  type Apoio,
  configPadrao,
  MODELOS,
  modulosDe,
  NOMES_SUGERIDOS,
  porRamo,
  playbookTexto,
  prazoTexto,
  quandoFluxo,
  regraTexto,
  responsavelTexto,
  ROTULO_APLICACAO,
  ROTULO_MODELO,
  ROTULO_MODULO,
  nomeEtapa,
  pessoasDoRamo,
  rotuloModelo,
  temPlaybook,
} from "./comum";

const PASSOS = ["Aplicação", "Regra", "Responsáveis", "Conferir"];
const TITULOS_PASSO = ["Onde este fluxo deve funcionar", "Quando o trabalho começa", "Quem assume e qual é a tarefa", "Confira antes de ativar"];

/** Número digitado → number | null (campo vazio vai `null`, nunca ""). */
const num = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));

/** Validação do passo no cliente (o servidor valida de novo). Devolve a primeira mensagem de erro. */
function validarPasso(passo: number, f: FluxoIn): string | null {
  if (passo === 0) {
    if (!f.nome.trim()) return "Informe o nome do fluxo.";
    return null;
  }
  for (const m of modulosDe(f.aplicacao)) {
    const ramo = f.config[m];
    const area = ROTULO_MODULO[m];
    if (!ramo) return `Configure o ramo ${area}.`;
    const r = ramo.regra;
    if (passo === 1) {
      const pctNum = r.desconto_pct == null ? Number.NaN : Number(r.desconto_pct);
      const limNum = r.valor_limite == null ? Number.NaN : Number(r.valor_limite);
      if (f.modelo === "aprovacao" && m === "comercial" && (!Number.isFinite(pctNum) || pctNum < 0 || pctNum > 100))
        return "O percentual de desconto aceita de 0 a 100.";
      if (f.modelo === "aprovacao" && m === "financeiro" && (!Number.isFinite(limNum) || limNum < 0)) return "O limite de valor não pode ser negativo.";
      if (
        m === "financeiro" &&
        (f.modelo === "distribuicao" || f.modelo === "tarefa") &&
        (r.atraso_minimo_dias == null || !Number.isInteger(r.atraso_minimo_dias) || r.atraso_minimo_dias < 1)
      )
        return "O atraso mínimo deve ser um número inteiro positivo.";
      if (f.modelo === "tarefa" && m === "comercial" && (r.funil_id == null || r.etapa_id == null)) return "Escolha o funil e a etapa de entrada.";
    }
    if (passo === 2) {
      if (f.modelo === "distribuicao" && (ramo.participantes ?? []).length === 0)
        return m === "financeiro" ? "Escolha quem recebe as cobranças no Financeiro." : "Escolha quem recebe os leads no Comercial.";
      if ((f.modelo === "revisao" || f.modelo === "aprovacao" || (f.modelo === "tarefa" && m === "financeiro" && ramo.responsavel !== "registro")) && ramo.responsavel_id == null)
        return `Escolha o responsável no ${area}.`;
      if (!ramo.tarefa.trim()) return `Preencha o nome da tarefa no ${area}.`;
      if (!Number.isInteger(ramo.prazo_dias) || ramo.prazo_dias < 0 || ramo.prazo_dias > 30) return "Informe um prazo inteiro de 0 a 30 dias úteis.";
      if (ramo.playbook?.modo === "especifico" && ramo.playbook.playbook_id == null) return "Escolha o roteiro específico.";
    }
  }
  return null;
}

export function AssistenteFluxo({
  inicial,
  apoio,
  onFechar,
  onSalvo,
  onTrocarModelo,
  podeCriar,
}: {
  inicial: { id: number | null; dados: FluxoIn };
  apoio: Apoio;
  /** Aplicações que o perfil pode configurar (o servidor confere de novo). */
  podeCriar?: Record<AplicacaoFluxo, boolean>;
  onFechar: () => void;
  onSalvo: (f: Fluxo) => void;
  onTrocarModelo?: () => void;
}) {
  const [passo, setPasso] = useState(0);
  const [f, setF] = useState<FluxoIn>(inicial.dados);

  const conferencia = useQuery({
    queryKey: ["fluxos", "conferir", inicial.id, f],
    queryFn: () => api.post<ConferenciaFluxo>("/orquestracao/fluxos/conferir", { ...f, fluxo_id: inicial.id }),
    enabled: passo === 3,
    retry: false,
    meta: { silencioso: true },
  });

  const salvar = useMutation({
    mutationFn: async (ativar: boolean) => {
      const salvo = inicial.id == null ? await api.post<Fluxo>("/orquestracao/fluxos", f) : await api.patch<Fluxo>(`/orquestracao/fluxos/${inicial.id}`, f);
      return ativar && salvo.situacao !== "ativo" ? api.post<Fluxo>(`/orquestracao/fluxos/${salvo.id}/ativar`) : salvo;
    },
    onSuccess: (r, ativar) => {
      notificar(ativar ? "Fluxo ativo para as próximas entradas." : "Rascunho salvo. Configure e ative quando desejar.");
      onSalvo(r);
    },
    onError: () => void conferencia.refetch(),
  });

  const ramo = (m: ModuloFluxo): RamoFluxo => f.config[m] ?? configPadrao(f.modelo, f.aplicacao)[m]!;
  const mudarRamo = (m: ModuloFluxo, parcial: Partial<RamoFluxo>) => setF((x) => ({ ...x, config: { ...x.config, [m]: { ...ramo(m), ...parcial } } }));
  const mudarRegra = (m: ModuloFluxo, parcial: Partial<RegraFluxo>) => mudarRamo(m, { regra: { ...ramo(m).regra, ...parcial } });

  /** Troca de modelo/aplicação: mantém os ramos que continuam valendo e atualiza o nome se ainda for o sugerido. */
  const mudarBase = (modelo: ModeloFluxo, aplicacao: AplicacaoFluxo) =>
    setF((x) => {
      const nomeAuto = Object.values(NOMES_SUGERIDOS[x.modelo]).includes(x.nome) || !x.nome.trim();
      const mantem = modelo === x.modelo ? x.config : undefined;
      return { nome: nomeAuto ? NOMES_SUGERIDOS[modelo][aplicacao] : x.nome, modelo, aplicacao, config: configPadrao(modelo, aplicacao, mantem) };
    });

  const avancar = () => {
    const erro = validarPasso(passo, f);
    if (erro) {
      notificar(erro);
      return;
    }
    setPasso((p) => Math.min(3, p + 1));
  };

  const modulos = modulosDe(f.aplicacao);
  const dois = modulos.length > 1;
  const conf = conferencia.data;
  const frase = conf?.frase ?? null;

  return (
    <Drawer
      aberto
      onFechar={onFechar}
      eyebrow="FLUXOS DE TRABALHO"
      rotulo={rotuloModelo(f.modelo, f.aplicacao).toUpperCase()}
      titulo={inicial.id ? "Configurar fluxo de trabalho" : "Novo fluxo de trabalho"}
      rodape={
        <>
          {passo > 0 ? (
            <Button variant="outline" onClick={() => setPasso((p) => p - 1)}>
              Voltar
            </Button>
          ) : onTrocarModelo ? (
            <Button variant="outline" onClick={onTrocarModelo}>
              Trocar modelo
            </Button>
          ) : null}
          <span className="flex-1" />
          {passo < 3 ? (
            <Button onClick={avancar}>Continuar</Button>
          ) : (
            <>
              <Button variant="outline" disabled={salvar.isPending} onClick={() => salvar.mutate(false)}>
                Salvar rascunho
              </Button>
              <Button disabled={salvar.isPending || (conf != null && !conf.pode_ativar)} onClick={() => salvar.mutate(true)}>
                Ativar fluxo
              </Button>
            </>
          )}
        </>
      }
    >
      <Passos passos={PASSOS} atual={passo} className="mt-0" />
      <h3 className="mb-3 text-[17px] font-bold">{TITULOS_PASSO[passo]}</h3>

      {passo === 0 && (
        <>
          <CampoDrawer rotulo="Nome do fluxo" obrigatorio dica="Identifique a finalidade, por exemplo Orientar discovery com playbook.">
            <Input value={f.nome} maxLength={150} onChange={(e) => setF((x) => ({ ...x, nome: e.target.value }))} />
          </CampoDrawer>
          <CampoDrawer rotulo="Modelo" obrigatorio>
            <NativeSelect value={f.modelo} onChange={(e) => mudarBase(e.target.value as ModeloFluxo, f.aplicacao)}>
              {MODELOS.map((m) => (
                <option key={m} value={m}>
                  {ROTULO_MODELO[m]}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
          <CampoDrawer rotulo="Aplicação" obrigatorio>
            <NativeSelect value={f.aplicacao} onChange={(e) => mudarBase(f.modelo, e.target.value as AplicacaoFluxo)}>
              {APLICACOES.map((a) => (
                <option key={a} value={a} disabled={podeCriar ? !podeCriar[a] && a !== f.aplicacao : false}>
                  {ROTULO_APLICACAO[a]}
                  {podeCriar && !podeCriar[a] ? " (sem permissão)" : ""}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
          <div className="mt-5 rounded-[9px] bg-subtle p-4 text-sm">
            <b>{rotuloModelo(f.modelo, f.aplicacao)}</b>
            <p className="mt-1 text-muted">
              Em Geral, o mesmo fluxo atende os dois módulos. As regras e os responsáveis de cada área são definidos nos próximos passos. Uma entrada
              comercial não cria ação financeira só por usar a aplicação Geral.
            </p>
          </div>
        </>
      )}

      {passo === 1 && (
        <>
          {modulos.map((m) => (
            <section key={m} className={dois ? "mt-5 first:mt-0" : undefined}>
              {dois && <h4 className="eyebrow mb-2">{ROTULO_MODULO[m]}</h4>}
              <p className="mb-2 text-sm text-muted">Quando: {quandoFluxo({ ...f, aplicacao: m })}</p>
              <ControlesRegra f={f} m={m} ramo={ramo(m)} apoio={apoio} mudarRegra={mudarRegra} mudarRamo={mudarRamo} />
            </section>
          ))}
          <p className="mt-4 text-xs text-muted">A regra considera somente registros da aplicação escolhida. Limites usam a condição “maior que”.</p>
        </>
      )}

      {passo === 2 && (
        <>
          {modulos.map((m) => (
            <section key={m} className={dois ? "mt-6 first:mt-0" : undefined}>
              {dois && <h4 className="eyebrow mb-2">{ROTULO_MODULO[m]}</h4>}
              <ControlesResponsaveis f={f} m={m} ramo={ramo(m)} apoio={apoio} mudarRamo={mudarRamo} />
            </section>
          ))}
          <p className="mt-4 text-xs text-muted">
            Variáveis permitidas no nome da tarefa: {apoio.variaveis.join(", ")}. O prazo aceita de 0 a 30 dias úteis, contados a partir do evento.
          </p>
        </>
      )}

      {passo === 3 && (
        <>
          <div className="rounded-[9px] border border-accent/40 bg-accent/5 p-4">
            <h3 className="font-bold">{f.nome}</h3>
            <div className="mt-1.5">
              <Etiqueta tom="azul">{ROTULO_APLICACAO[f.aplicacao]}</Etiqueta>
            </div>
            {conferencia.isPending ? (
              <p className="mt-2 text-sm text-muted">Conferindo a regra…</p>
            ) : frase ? (
              dois ? (
                <ul className="mt-2 space-y-1.5 text-sm">
                  {frase.ramos.map((r) => (
                    <li key={r.modulo}>
                      <b>{ROTULO_MODULO[r.modulo]}:</b> {r.resumo}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-sm">{frase.resumo}</p>
              )
            ) : (
              <p className="mt-2 text-sm text-muted">{conf?.erro ? "A regra ainda tem pendências (abaixo). Você pode salvar o rascunho." : "Não foi possível conferir a regra no servidor agora. Você ainda pode salvar o rascunho."}</p>
            )}
          </div>

          <dl className="mt-4 grid grid-cols-[minmax(120px,32%)_1fr] gap-x-4 gap-y-2.5 text-sm">
            <dt className="text-muted">Aplicação</dt>
            <dd>{ROTULO_APLICACAO[f.aplicacao]}</dd>
            <dt className="text-muted">Quando</dt>
            <dd>{frase?.quando ?? quandoFluxo(f)}</dd>
            <dt className="text-muted">Regra</dt>
            <dd>{frase?.regra ?? porRamo(f, (m, r) => regraTexto(f.modelo, m, r, apoio))}</dd>
            <dt className="text-muted">Responsáveis por área</dt>
            <dd>{frase?.responsavel ?? porRamo(f, (_m, r) => responsavelTexto(f.modelo, r, apoio))}</dd>
            <dt className="text-muted">Tarefa</dt>
            <dd>{porRamo(f, (_m, r) => r?.tarefa ?? "—")}</dd>
            <dt className="text-muted">Prazo</dt>
            <dd>{porRamo(f, (_m, r) => prazoTexto(r?.prazo_dias ?? 0))}</dd>
            {modulos.includes("comercial") && temPlaybook(f.modelo, "comercial") && (
              <>
                <dt className="text-muted">Playbook indicado</dt>
                <dd>{frase?.ramos.find((r) => r.modulo === "comercial")?.playbook ?? playbookTexto(f.config.comercial, apoio)}</dd>
              </>
            )}
            {dois && (
              <>
                <dt className="text-muted">Ramo financeiro</dt>
                <dd>Sem playbook: o ramo financeiro mantém suas próprias orientações.</dd>
              </>
            )}
          </dl>

          {conf?.erro && (
            <div className="mt-4 rounded-[9px] border border-amber/40 bg-amber/10 p-3.5 text-sm text-amber-ink">
              <p className="font-semibold">Revise antes de ativar</p>
              <p className="mt-1">{conf.erro}</p>
            </div>
          )}
          {conf && conf.conflitos.length > 0 && (
            <div className="mt-4 rounded-[9px] border border-amber/40 bg-amber/10 p-3.5 text-sm text-amber-ink">
              <p className="flex items-center gap-2 font-semibold">
                <AlertTriangle className="size-4" /> Conflito com outro fluxo ativo
              </p>
              <ul className="mt-1 list-disc pl-5">
                {conf.conflitos.map((c) => (
                  <li key={`${c.fluxo_id ?? c.fluxo_nome}-${c.modulo}`}>
                    <b>{ROTULO_MODULO[c.modulo]}:</b> {c.mensagem}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="mt-4 text-xs text-muted">{frase?.calendario ?? apoio.calendario}.</p>
          <p className="mt-2 text-xs text-muted">
            A ativação vale para as próximas entradas. Solicitações em andamento preservam as regras com que começaram. Nenhuma mensagem externa será
            enviada.
          </p>
        </>
      )}
    </Drawer>
  );
}

function ControlesRegra({
  f,
  m,
  ramo,
  apoio,
  mudarRegra,
  mudarRamo,
}: {
  f: FluxoIn;
  m: ModuloFluxo;
  ramo: RamoFluxo;
  apoio: Apoio;
  mudarRegra: (m: ModuloFluxo, p: Partial<RegraFluxo>) => void;
  mudarRamo: (m: ModuloFluxo, p: Partial<RamoFluxo>) => void;
}) {
  const r = ramo.regra;
  const forma =
    f.modelo === "distribuicao" ? (
      <CampoDrawer rotulo="Como escolher o responsável" dica="Na alternância, a ordem dos participantes também desempata a menor carteira.">
        <NativeSelect value={ramo.forma ?? "alternada"} onChange={(e) => mudarRamo(m, { forma: e.target.value as FormaDistribuicao })}>
          <option value="alternada">Alternada</option>
          <option value="menor_carteira">Menor carteira</option>
        </NativeSelect>
      </CampoDrawer>
    ) : null;

  if (f.modelo === "revisao")
    return (
      <div className="rounded-[9px] bg-subtle p-4 text-sm">
        <b>Revisar quando o e-mail financeiro estiver vazio.</b>
        <p className="mt-1 text-muted">O cadastro poderá voltar ao responsável para correção e nova conferência.</p>
      </div>
    );
  if (m === "financeiro")
    return (
      <>
        {f.modelo === "aprovacao" ? (
          <CampoDrawer rotulo="Exigir aprovação acima deste valor (R$)" obrigatorio>
            <Input
              type="number"
              inputMode="decimal"
              min={0}
              step="0.01"
              className="font-mono"
              value={r.valor_limite ?? ""}
              onChange={(e) => mudarRegra(m, { valor_limite: e.target.value.trim() === "" ? null : e.target.value })}
            />
          </CampoDrawer>
        ) : (
          <CampoDrawer rotulo="Atraso mínimo do título (dias corridos)" obrigatorio dica="Só títulos a receber com saldo positivo.">
            <Input type="number" min={1} max={30} step={1} className="font-mono" value={r.atraso_minimo_dias ?? ""} onChange={(e) => mudarRegra(m, { atraso_minimo_dias: num(e.target.value) })} />
          </CampoDrawer>
        )}
        {forma}
      </>
    );
  if (f.modelo === "aprovacao")
    return (
      <CampoDrawer rotulo="Exigir aprovação acima deste desconto (%)" obrigatorio>
        <Input type="number" min={0} max={100} step="0.01" className="font-mono" value={r.desconto_pct ?? ""} onChange={(e) => mudarRegra(m, { desconto_pct: e.target.value.trim() === "" ? null : e.target.value })} />
      </CampoDrawer>
    );
  if (f.modelo === "distribuicao")
    return (
      <>
        <CampoDrawer rotulo="Origem do lead">
          <NativeSelect value={r.origem ?? "Site"} onChange={(e) => mudarRegra(m, { origem: e.target.value as OrigemLead })}>
            {apoio.origens.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        {forma}
      </>
    );
  const funil = apoio.funis.find((x) => x.id === r.funil_id);
  const especifico = ramo.playbook?.modo === "especifico";
  return (
    <>
      <LinhaCampos>
        <CampoDrawer rotulo="Funil" obrigatorio>
          <NativeSelect
            value={r.funil_id ?? ""}
            disabled={especifico}
            onChange={(e) => mudarRegra(m, { funil_id: e.target.value ? Number(e.target.value) : null, etapa_id: null })}
          >
            <option value="">Escolha</option>
            {apoio.funis.map((x) => (
              <option key={x.id} value={x.id}>
                {x.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
        <CampoDrawer rotulo="Ao entrar nesta etapa" obrigatorio>
          <NativeSelect value={r.etapa_id ?? ""} disabled={!funil || especifico} onChange={(e) => mudarRegra(m, { etapa_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Escolha</option>
            {(funil?.etapas ?? []).map((x) => (
                <option key={x.id} value={x.id}>
                  {x.nome}
                </option>
              ))}
          </NativeSelect>
        </CampoDrawer>
      </LinhaCampos>
      {especifico && <p className="mt-2 text-xs text-muted">Funil e etapa seguem o roteiro específico escolhido em Responsáveis.</p>}
    </>
  );
}

function ControlesResponsaveis({
  f,
  m,
  ramo,
  apoio,
  mudarRamo,
}: {
  f: FluxoIn;
  m: ModuloFluxo;
  ramo: RamoFluxo;
  apoio: Apoio;
  mudarRamo: (m: ModuloFluxo, p: Partial<RamoFluxo>) => void;
}) {
  const area = ROTULO_MODULO[m];
  const playbook = temPlaybook(f.modelo, m);
  const modo: ModoPlaybook = ramo.playbook?.modo ?? "nenhum";
  const ativos = apoio.playbooks.filter((p) => p.ativo || p.id === ramo.playbook?.playbook_id);
  const participantes = ramo.participantes ?? [];
  const pessoas = pessoasDoRamo(apoio, f.modelo, m);

  const escolherPlaybook = (modoNovo: ModoPlaybook, playbookId: number | null) => {
    // um roteiro específico restringe o ramo comercial ao funil e à etapa desse roteiro
    const escolhido = modoNovo === "especifico" ? apoio.playbooks.find((x) => x.id === playbookId) : undefined;
    const p: Partial<RamoFluxo> = {
      playbook: escolhido
        ? { modo: "especifico", playbook_id: escolhido.id, funil_id: escolhido.funil_id, etapa_id: escolhido.etapa_id }
        : { modo: modoNovo, playbook_id: null },
    };
    if (modoNovo === "nenhum") p.exigir_consulta = false;
    if (modoNovo === "especifico" && escolhido && f.modelo === "tarefa") p.regra = { ...ramo.regra, funil_id: escolhido.funil_id, etapa_id: escolhido.etapa_id };
    mudarRamo(m, p);
  };

  return (
    <>
      {f.modelo === "distribuicao" ? (
        <CampoDrawer rotulo={`Quem participa da distribuição no ${area}`} obrigatorio dica="Somente pessoas ativas e com acesso à área recebem. A ordem marcada é a ordem da alternância.">
          <div className="grid gap-2 sm:grid-cols-2">
            {pessoas.map((p) => (
              <label key={p.id} className="flex items-center gap-2.5 text-sm">
                <Checkbox
                  checked={participantes.includes(p.id)}
                  onCheckedChange={(on) => mudarRamo(m, { participantes: on === true ? [...participantes.filter((x) => x !== p.id), p.id] : participantes.filter((x) => x !== p.id) })}
                />
                {p.nome}
              </label>
            ))}
            {pessoas.length === 0 && <p className="text-sm text-muted">Nenhuma pessoa ativa com acesso a esta área.</p>}
          </div>
        </CampoDrawer>
      ) : f.modelo === "tarefa" && m === "comercial" ? (
        <CampoDrawer rotulo={`Responsável no ${area}`}>
          <div className="rounded-[9px] bg-subtle p-3 text-sm">
            <b>Responsável do registro</b>
            <p className="text-xs text-muted">O responsável atual da oportunidade no início da execução.</p>
          </div>
        </CampoDrawer>
      ) : (
        <CampoDrawer rotulo={`Responsável no ${area}`} obrigatorio dica="Pessoa ativa com acesso à área da etapa.">
          <NativeSelect
            value={f.modelo === "tarefa" && ramo.responsavel === "registro" ? "registro" : (ramo.responsavel_id ?? "")}
            onChange={(e) => {
              const v = e.target.value;
              if (v === "registro") mudarRamo(m, { responsavel: "registro", responsavel_id: null });
              else mudarRamo(m, { responsavel_id: v ? Number(v) : null, ...(f.modelo === "tarefa" ? { responsavel: "pessoa" as const } : {}) });
            }}
          >
            <option value="">Escolha</option>
            {f.modelo === "tarefa" && <option value="registro">Responsável do título</option>}
            {pessoas.map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
        </CampoDrawer>
      )}
      <LinhaCampos>
        <CampoDrawer rotulo={`Tarefa no ${area}`} obrigatorio>
          <Input value={ramo.tarefa} maxLength={200} onChange={(e) => mudarRamo(m, { tarefa: e.target.value })} />
        </CampoDrawer>
        <CampoDrawer rotulo="Prazo (dias úteis)" obrigatorio>
          <Input
            type="number"
            min={0}
            max={30}
            step={1}
            className="font-mono"
            value={Number.isNaN(ramo.prazo_dias) ? "" : ramo.prazo_dias}
            onChange={(e) => mudarRamo(m, { prazo_dias: e.target.value.trim() === "" ? Number.NaN : Number(e.target.value) })}
          />
        </CampoDrawer>
      </LinhaCampos>
      {playbook && (
        <>
          <CampoDrawer
            rotulo="Playbook de apoio no Comercial"
            dica={
              modo === "automatico"
                ? "Resolve o roteiro ativo da etapa da oportunidade no momento da atribuição."
                : modo === "especifico"
                  ? "Um roteiro específico restringe o ramo comercial ao funil e à etapa desse roteiro."
                  : undefined
            }
          >
            <NativeSelect
              value={modo === "especifico" ? `p:${ramo.playbook?.playbook_id ?? ""}` : modo}
              onChange={(e) => {
                const v = e.target.value;
                if (v.startsWith("p:")) escolherPlaybook("especifico", Number(v.slice(2)) || null);
                else escolherPlaybook(v as ModoPlaybook, null);
              }}
            >
              <option value="nenhum">Sem playbook</option>
              <option value="automatico">Automático conforme funil e etapa</option>
              {ativos.map((p) => (
                <option key={p.id} value={`p:${p.id}`}>
                  {p.nome}
                  {nomeEtapa(apoio, p.funil_id, p.etapa_id) ? ` · ${nomeEtapa(apoio, p.funil_id, p.etapa_id)}` : ""}
                </option>
              ))}
            </NativeSelect>
          </CampoDrawer>
          {modo !== "nenhum" && (
            <label className="mt-3 flex items-start gap-2.5 text-sm">
              <Checkbox checked={!!ramo.exigir_consulta} onCheckedChange={(on) => mudarRamo(m, { exigir_consulta: on === true })} className="mt-0.5" />
              <span>
                Exigir confirmação de consulta
                <span className="block text-xs text-muted">A tarefa só pode ser concluída depois que a consulta ao roteiro for confirmada.</span>
              </span>
            </label>
          )}
        </>
      )}
      {m === "financeiro" && f.aplicacao === "geral" && <p className="mt-2 text-xs text-muted">O ramo financeiro mantém suas próprias orientações: não recebe o playbook comercial.</p>}
    </>
  );
}
