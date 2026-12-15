"use client";

/**
 * Painéis laterais da Gestão comercial:
 *  - `DecisaoDrawer`   "Definir próxima ação" do negócio (POST /comercial/gestao/oportunidades/{id}/acao)
 *  - `PessoaDrawer`    "Apoiar <pessoa>": resultado do período e negócios previstos
 *  - `CalculoDrawer`   "De onde vem a previsão?"
 *  - `MetasDrawer`     "Metas do mês" (PUT /comercial/gestao/metas; envia só o que mudou)
 * Todos ficam fechados com o registro nulo / `aberto` falso. Salvar recarrega tudo do Comercial
 * (gestão, oportunidades, atividades e metas).
 */
import { useMutation } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import Link from "next/link";

import { useInvalidarComercial } from "@/components/comercial/dados";
import { Dinheiro } from "@/components/flic/dinheiro";
import { CampoDrawer, Drawer, LinhaCampos } from "@/components/flic/drawer";
import { NativeSelect } from "@/components/flic/form";
import { notificar } from "@/components/flic/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { competencia, data } from "@/lib/format";
import type {
  AcaoGestaoEntrada,
  AcaoGestaoResposta,
  GestaoComercial,
  MetasGestaoEntrada,
  NegocioGestao,
  PessoaGestao,
} from "@/lib/tipos-gestao-comercial";

import { Alertas, negociosTexto, NomeNegocio } from "./partes";

const CAIXA = "rounded-[10px] border border-line bg-subtle p-4 text-sm leading-relaxed";

export function DecisaoDrawer({
  negocio: n,
  d,
  onFechar,
  onAbrirNegocio,
}: {
  negocio: NegocioGestao | null;
  d: GestaoComercial;
  onFechar: () => void;
  onAbrirNegocio?: (id: number) => void;
}) {
  const invalidar = useInvalidarComercial();
  const salvar = useMutation({
    mutationFn: ({ id, ...corpo }: AcaoGestaoEntrada & { id: number }) => api.post<AcaoGestaoResposta>(`/comercial/gestao/oportunidades/${id}/acao`, corpo),
    onSuccess: () => {
      void invalidar();
      onFechar();
      notificar("Ação salva. Plano da equipe e alertas atualizados.");
    },
  });

  const enviar = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!n || salvar.isPending) return;
    const f = new FormData(e.currentTarget);
    const assunto = String(f.get("assunto") ?? "").trim();
    if (!assunto) {
      notificar("Informe a próxima ação.");
      return;
    }
    salvar.mutate({
      id: n.id,
      assunto,
      responsavel_id: Number(f.get("responsavel_id")),
      prazo: String(f.get("prazo")),
      orientacao: String(f.get("orientacao") ?? "").trim() || null,
    });
  };

  const sugerido = n?.atividade?.responsavel_id ?? n?.responsavel_id;
  const responsavelInicial = d.responsaveis.some((r) => r.id === sugerido) ? String(sugerido) : "";
  const prazoAtual = n?.atividade?.prazo;
  const prazoInicial = prazoAtual && prazoAtual >= d.hoje ? prazoAtual : "";

  return (
    <Drawer
      aberto={!!n}
      onFechar={onFechar}
      rotulo="DECISÃO SOBRE A NEGOCIAÇÃO"
      titulo={n ? (n.empresa_nome ?? n.titulo) : undefined}
      descricao={
        n && (
          <>
            {n.titulo} · <Dinheiro valor={n.valor} />
            {n.etapa_nome ? ` · ${n.etapa_nome}` : ""}
          </>
        )
      }
      rodape={
        <>
          <Button type="submit" form="f-gestao-acao" disabled={salvar.isPending}>
            {salvar.isPending && <Loader2 className="animate-spin" />}
            Salvar ação
          </Button>
          {n && onAbrirNegocio && (
            <Button variant="outline" onClick={() => onAbrirNegocio(n.id)}>
              Abrir negociação completa
            </Button>
          )}
        </>
      }
    >
      {n && (
        <>
          <div className={CAIXA}>
            <h3 className="font-bold">O que merece atenção</h3>
            {n.alertas.length === 0 ? (
              <p className="mt-1.5">Próxima ação programada. Acompanhe o resultado do contato.</p>
            ) : (
              n.alertas.map((a) => (
                <p key={a.tipo} className="mt-1.5">
                  <strong>{a.rotulo}.</strong> {a.motivo}
                </p>
              ))
            )}
            <p className="mt-1.5 break-words">{n.necessidade || "Revise o contexto com o responsável pela oportunidade."}</p>
          </div>
          <form key={n.id} id="f-gestao-acao" onSubmit={enviar} className="mt-5">
            <CampoDrawer rotulo="Próxima ação" obrigatorio htmlFor="gestao-assunto">
              <Input
                id="gestao-assunto"
                name="assunto"
                required
                maxLength={180}
                defaultValue={n.atividade?.assunto ?? ""}
                placeholder="Ex.: Confirmar reunião com o decisor"
              />
            </CampoDrawer>
            <LinhaCampos>
              <CampoDrawer rotulo="Responsável" obrigatorio htmlFor="gestao-responsavel">
                <NativeSelect id="gestao-responsavel" name="responsavel_id" required defaultValue={responsavelInicial}>
                  <option value="">Selecione</option>
                  {d.responsaveis.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.nome}
                    </option>
                  ))}
                </NativeSelect>
              </CampoDrawer>
              <CampoDrawer
                rotulo="Prazo"
                obrigatorio
                htmlFor="gestao-prazo"
                dica={prazoAtual && !prazoInicial ? `O prazo anterior era ${data(prazoAtual)}. Combine uma nova data.` : undefined}
              >
                <Input id="gestao-prazo" name="prazo" type="date" min={d.hoje} required defaultValue={prazoInicial} />
              </CampoDrawer>
            </LinhaCampos>
            <CampoDrawer rotulo="Orientação do gestor" htmlFor="gestao-orientacao">
              <Textarea
                id="gestao-orientacao"
                name="orientacao"
                rows={4}
                maxLength={5000}
                defaultValue={n.atividade?.objetivo ?? ""}
                placeholder="Qual resultado esperamos desse contato?"
              />
            </CampoDrawer>
            <p className="mt-4 text-xs leading-relaxed text-muted">
              Salva uma atividade vinculada e atualiza o próximo passo da oportunidade. Nenhuma mensagem é enviada; valor e previsão não mudam.
            </p>
          </form>
        </>
      )}
    </Drawer>
  );
}

export function PessoaDrawer({
  pessoa: p,
  d,
  onFechar,
  onDecidir,
  onAbrirNegocio,
}: {
  pessoa: PessoaGestao | null;
  d: GestaoComercial;
  onFechar: () => void;
  onDecidir?: (n: NegocioGestao) => void;
  onAbrirNegocio?: (id: number) => void;
}) {
  const lista = p ? d.negocios.filter((n) => n.responsavel_id === p.responsavel_id) : [];
  return (
    <Drawer
      aberto={!!p}
      onFechar={onFechar}
      rotulo="ACOMPANHAMENTO DA EQUIPE"
      titulo={p ? `Apoiar ${p.nome}` : undefined}
      descricao={
        p && (
          <>
            {negociosTexto(lista.length)} {lista.length === 1 ? "previsto" : "previstos"} no mês · <Dinheiro valor={p.carteira} /> de carteira.
          </>
        )
      }
    >
      {p && (
        <>
          <div className={CAIXA}>
            <h3 className="font-bold">Resultado do período</h3>
            <p className="mt-1.5">
              <Dinheiro valor={p.ganho} /> em vendas ganhas. Conversão:{" "}
              {p.conversao_pct != null ? `${p.conversao_pct}% (${p.ganhas_qtd} de ${p.encerradas_qtd} encerradas)` : "sem amostra de encerramentos"}.
            </p>
            <p className="mt-1.5">Revise as oportunidades abaixo e combine um próximo passo com a pessoa responsável.</p>
          </div>
          {lista.length === 0 ? (
            <p className="mt-5 text-sm text-muted">Nenhum negócio previsto neste mês.</p>
          ) : (
            <div className="mt-2">
              {lista.map((n) => (
                <article key={n.id} className="border-b border-line py-[18px] text-sm last:border-b-0">
                  <h3 className="text-base font-bold break-words">
                    <NomeNegocio nome={n.empresa_nome ?? n.titulo} onAbrir={onAbrirNegocio && (() => onAbrirNegocio(n.id))} />
                  </h3>
                  <p className="my-[7px] text-muted">
                    <Dinheiro valor={n.valor} />
                    {n.etapa_nome ? ` · ${n.etapa_nome}` : ""}
                  </p>
                  {n.alertas.length > 0 ? <Alertas alertas={n.alertas} /> : <p>Próxima ação programada</p>}
                  {onDecidir && (
                    <Button size="sm" variant="outline" className="mt-3" onClick={() => onDecidir(n)}>
                      Combinar ação
                    </Button>
                  )}
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </Drawer>
  );
}

export function CalculoDrawer({
  aberto,
  d,
  onFechar,
  onAbrirNegocio,
}: {
  aberto: boolean;
  d: GestaoComercial;
  onFechar: () => void;
  onAbrirNegocio?: (id: number) => void;
}) {
  return (
    <Drawer
      aberto={aberto}
      onFechar={onFechar}
      rotulo="PREVISÃO COMERCIAL"
      titulo="De onde vem a previsão?"
      descricao={`Negócios com fechamento previsto em ${competencia(d.mes)}.`}
    >
      {d.negocios.length === 0 && <p className="text-sm text-muted">Nenhum negócio aberto com previsão neste mês.</p>}
      {d.negocios.map((n) => (
        <article key={n.id} className="border-b border-line py-4 text-sm first:pt-0">
          <h3 className="text-base font-bold break-words">
            <NomeNegocio nome={n.empresa_nome ?? n.titulo} onAbrir={onAbrirNegocio && (() => onAbrirNegocio(n.id))} />
          </h3>
          <p className="mt-1.5">
            <Dinheiro valor={n.valor} /> × <span className="num">{n.probabilidade}%</span> = <Dinheiro valor={n.ponderado} className="font-bold" />
          </p>
          <p className="mt-1 text-muted">{n.etapa_nome ? `${n.etapa_nome} · ` : ""}probabilidade configurada</p>
        </article>
      ))}
      <dl className={`${CAIXA} mt-5 space-y-1.5`}>
        {[
          { rotulo: "Ganhos do mês", valor: d.ganho },
          { rotulo: "Funil ponderado", valor: d.ponderado },
          { rotulo: "Previsão total", valor: d.previsao },
        ].map((l) => (
          <div key={l.rotulo} className="flex flex-wrap justify-between gap-x-3">
            <dt>{l.rotulo}</dt>
            <dd className="font-bold">
              <Dinheiro valor={l.valor} />
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-xs leading-relaxed text-muted">
        Estimativa por parâmetros do funil. Reagendar uma tarefa não altera o valor previsto. Recebimentos são acompanhados no Financeiro.
      </p>
    </Drawer>
  );
}

export function MetasDrawer({ aberto, d, verMetas, onFechar }: { aberto: boolean; d: GestaoComercial; verMetas: boolean; onFechar: () => void }) {
  const invalidar = useInvalidarComercial();
  const salvar = useMutation({
    mutationFn: (corpo: MetasGestaoEntrada) => api.put<{ atualizadas: number }>("/comercial/gestao/metas", corpo),
    onSuccess: () => {
      void invalidar();
      onFechar();
      notificar("Metas e indicadores atualizados.");
    },
  });

  const enviar = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (salvar.isPending) return;
    const f = new FormData(e.currentTarget);
    const metas = d.metas
      .map((m) => ({ id: m.id, alvo: String(f.get(`meta-${m.id}`) ?? "").trim(), antes: m.alvo }))
      .filter((m) => m.alvo !== "" && Number(m.alvo) !== Number(m.antes))
      .map(({ id, alvo }) => ({ id, alvo }));
    if (metas.length === 0) {
      notificar("Nenhuma meta foi alterada.");
      return;
    }
    salvar.mutate({ metas });
  };

  return (
    <Drawer
      aberto={aberto}
      onFechar={onFechar}
      rotulo="PLANEJAMENTO COMERCIAL"
      titulo="Metas do mês"
      descricao={`Metas de vendas ganhas de ${competencia(d.mes)} e dos filtros selecionados.`}
      rodape={
        <>
          {d.metas.length > 0 && (
            <Button type="submit" form="f-gestao-metas" disabled={salvar.isPending}>
              {salvar.isPending && <Loader2 className="animate-spin" />}
              Atualizar metas
            </Button>
          )}
          {verMetas && (
            <Button variant="outline" render={<Link href="/comercial/metas" />}>
              Cadastrar ou revisar metas
            </Button>
          )}
        </>
      }
    >
      {d.metas.length === 0 ? (
        <p className="text-sm text-muted">Nenhuma meta mensal completa cadastrada para este filtro.</p>
      ) : (
        <form id="f-gestao-metas" onSubmit={enviar}>
          {d.metas.map((m) => (
            <CampoDrawer
              key={m.id}
              rotulo={`${m.responsavel_nome ?? m.nome} · ${m.funil_nome ?? "Todos os funis"} (R$)`}
              obrigatorio
              dica={m.responsavel_nome ? m.nome : undefined}
              htmlFor={`gestao-meta-${m.id}`}
            >
              <Input
                id={`gestao-meta-${m.id}`}
                name={`meta-${m.id}`}
                type="number"
                inputMode="decimal"
                min="0.01"
                step="0.01"
                required
                defaultValue={m.alvo}
                className="num"
              />
            </CampoDrawer>
          ))}
        </form>
      )}
      <p className="mt-5 text-xs leading-relaxed text-muted">
        Estes são os mesmos registros da tela Metas e forecast. Para somar as metas da equipe, cadastre uma meta por pessoa e por funil, sem duplicar o período.
      </p>
    </Drawer>
  );
}
