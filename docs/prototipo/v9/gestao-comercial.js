// Exemplo de gestão integrado aos registros e às atividades do mockup.
const mgReference = '2026-11-07';
const mgState = { month: '2026-11', owner: '', funnel: '' };
const mgOpen = d => !['Ganha', 'Perdida'].includes(d.stage);
const mgSum = list => list.reduce((sum, d) => sum + Number(d.value || 0), 0);
const mgPct = (value, total) => total ? Math.round(value / total * 100) : 0;
const mgDayDiff = (from, to = mgReference) => Math.floor((Date.parse(to + 'T12:00:00Z') - Date.parse(from + 'T12:00:00Z')) / 86400000);
const mgOwners = () => [...new Set([...deals.map(d => d.owner), ...ops.goals.map(g => g.owner)])].filter(Boolean).sort();
const mgSameMonth = date => String(date || '').slice(0, 7) === mgState.month;
const mgScoped = d => (!mgState.owner || d.owner === mgState.owner) && (!mgState.funnel || Number(d.funnel) === Number(mgState.funnel));

// Mesma posição temporal das demais telas existentes: 07/11/2026.
[
  { id: 1, closeDate: '2026-11-20', stageSince: '2026-10-20', nextAction: 'Confirmar escopo com Aurora', nextDate: '2026-11-09', need: 'Validar os entregáveis antes da aprovação pelo decisor.' },
  { id: 2, closeDate: '2026-11-24', stageSince: '2026-10-30', nextAction: 'Retomar proposta da Vértice', nextDate: '2026-11-05', need: 'A proposta foi enviada e o próximo contato está atrasado.' },
  { id: 3, closeDate: '2026-11-27', stageSince: '2026-11-03', nextAction: 'Preparar discovery da Horizonte', nextDate: '2026-11-09', need: 'Entender o impacto do problema e os critérios de decisão.' },
  { id: 4, closeDate: '2026-11-30', stageSince: '2026-11-05', nextAction: '', nextDate: '', need: 'Definir o primeiro contato e confirmar a necessidade.' }
].forEach(seed => Object.assign(deals.find(d => d.id === seed.id), seed));

deals.push(
  { id: 5, name: 'Diagnóstico de crescimento', company: 'Ponte Estratégia', value: 20000, mrr: 0, stage: 'Ganha', owner: 'Marina', interest: 'Alto', funnel: 1, closedAt: '2026-11-03', closeDate: '2026-11-03', historical: true },
  { id: 6, name: 'Planejamento comercial', company: 'Nexo Consultoria', value: 12000, mrr: 0, stage: 'Ganha', owner: 'Lucas', interest: 'Alto', funnel: 1, closedAt: '2026-11-04', closeDate: '2026-11-04', historical: true },
  { id: 7, name: 'Mapeamento de processos', company: 'Conexão Serviços', value: 8000, mrr: 0, stage: 'Perdida', owner: 'Lucas', interest: 'Médio', funnel: 1, closedAt: '2026-11-05', closeDate: '2026-11-05', lossReason: 'Projeto adiado pelo cliente', historical: true }
);
deals.filter(d => d.historical).forEach(d => { if (!companies.includes(d.company)) companies.push(d.company); });
ops.goals.push(
  { id: ++opSeq, name: 'Novembro · receita única · Marina', owner: 'Marina', start: '2026-11-01', end: '2026-11-30', metric: 'Receita única ganha', target: 50000, funnel: '1' },
  { id: ++opSeq, name: 'Novembro · receita única · Lucas', owner: 'Lucas', start: '2026-11-01', end: '2026-11-30', metric: 'Receita única ganha', target: 30000, funnel: '1' }
);
activityRecords.forEach((a, i) => {
  const d = deals.find(d => d.id === i + 1);
  if (d) Object.assign(a, { deal: String(d.id), company: d.company, due: d.nextDate, management: true });
});
groups.Comercial.forEach(group => { group[1] = group[1].filter(item => item !== 'Gestão comercial'); });
groups.Comercial.find(group => group[0] === 'GESTÃO')[1].unshift('Gestão comercial');
menus.Comercial = groups.Comercial.flatMap(group => group[1]);

function mgGoalRows() {
  const start = mgState.month + '-01';
  const end = mgState.month + '-' + new Date(Number(mgState.month.slice(0, 4)), Number(mgState.month.slice(5)), 0).getDate();
  return ops.goals.filter(g => g.metric === 'Receita única ganha' && g.start === start && g.end === end &&
    (!mgState.owner || g.owner === mgState.owner) && (!mgState.funnel || Number(g.funnel) === Number(mgState.funnel)));
}

function mgFlags(d) {
  const flags = [];
  const pending = activityRecords.filter(a => String(a.deal) === String(d.id) && a.status !== 'Concluída');
  const completed = activityRecords.some(a => a.management && String(a.deal) === String(d.id) && a.status === 'Concluída');
  if (!d.nextAction || !d.nextDate || (completed && !pending.length)) flags.push({ label: 'Sem próxima ação', reason: 'Falta registrar um próximo passo com responsável e prazo.' });
  else if (d.nextDate < mgReference) flags.push({ label: 'Ação atrasada', reason: `Contato previsto para ${opDate(d.nextDate)}; ${mgDayDiff(d.nextDate)} dias de atraso na posição da amostra.` });
  const stage = funnels.find(f => f.id === Number(d.funnel))?.stages.find(s => s.name === d.stage);
  if (d.stageSince && stage?.days > 0 && mgDayDiff(d.stageSince) > stage.days) flags.push({ label: 'Etapa prolongada', reason: `${mgDayDiff(d.stageSince)} dias em ${d.stage}; referência configurada de ${stage.days} dias.` });
  return flags;
}

function mgData() {
  const scoped = deals.filter(mgScoped);
  const open = scoped.filter(mgOpen);
  const monthOpen = open.filter(d => mgSameMonth(d.closeDate));
  const closed = scoped.filter(d => !mgOpen(d) && mgSameMonth(d.closedAt));
  const won = closed.filter(d => d.stage === 'Ganha');
  const target = mgGoalRows().reduce((sum, g) => sum + Number(g.target || 0), 0);
  const achieved = mgSum(won);
  const weighted = monthOpen.reduce((sum, d) => {
    const prob = funnels.find(f => f.id === Number(d.funnel))?.stages.find(s => s.name === d.stage)?.prob || 0;
    return sum + Number(d.value || 0) * prob / 100;
  }, 0);
  const priorities = monthOpen.filter(d => mgFlags(d).length).sort((a, b) => Number(!b.nextAction) - Number(!a.nextAction) || Number(b.value) - Number(a.value));
  return { scoped, open, monthOpen, closed, won, target, achieved, weighted, projected: achieved + weighted,
    gap: Math.max(0, target - achieved), priorities, undated: open.filter(d => !d.closeDate) };
}

function mgFilter(key, value) { mgState[key] = value; render(); }

const mgFormerManagement = management;
management = function(fin) { return fin ? mgFormerManagement(fin) : mgDashboard(); };

function mgDashboard() {
  const s = mgData();
  const monthLabel = new Date(mgState.month + '-15T12:00:00Z').toLocaleDateString('pt-BR', { month: 'long', year: 'numeric', timeZone: 'UTC' });
  const shortfall = Math.max(0, s.target - s.projected);
  const percent = mgPct(s.achieved, s.target);
  return `<div class="mg-view">
    <div class="crumb">Comercial / Gestão comercial</div>
    <div class="banner">EXEMPLO INTERATIVO · Dados fictícios · Posição em 07/11/2026 · Alterações válidas nesta sessão</div>
    <div class="pagehead"><div><span class="eyebrow">VISÃO DO GESTOR</span><h1>Gestão comercial</h1><p class="muted">Entenda o resultado. Priorize os negócios. Apoie sua equipe.</p></div><div class="row">${btn('✧ Analisar com IA', 'mgAnalysis()')}${btn('Editar metas', 'mgGoalForm()', 'primary')}</div></div>
    <div class="panel mg-filters">
      <label for="mg-month">Mês de fechamento<input id="mg-month" type="month" value="${esc(mgState.month)}" min="2020-01" max="2100-12" onchange="if(this.value)mgFilter('month',this.value)"></label>
      <label for="mg-owner">Responsável<select id="mg-owner" onchange="mgFilter('owner',this.value)"><option value="">Toda a equipe</option>${mgOwners().map(o => `<option value="${esc(o)}" ${o === mgState.owner ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select></label>
      <label for="mg-funnel">Funil<select id="mg-funnel" onchange="mgFilter('funnel',this.value)"><option value="">Todos os funis</option>${funnels.map(f => `<option value="${f.id}" ${String(f.id) === mgState.funnel ? 'selected' : ''}>${esc(f.name)}</option>`).join('')}</select></label>
      <p class="muted">Receita única em BRL.<br>Mensalidades ficam separadas.</p>
    </div>
    <div class="metrics">
      ${metric('Meta do mês', s.target ? money(s.target) : 'Não definida', monthLabel)}
      ${metric('Vendas ganhas', money(s.achieved), `${s.won.length} ${s.won.length === 1 ? 'venda' : 'vendas'} · ${s.target ? percent + '% da meta' : 'Cadastre uma meta'}`)}
      ${metric('Falta para a meta', s.target ? money(s.gap) : '—', 'Meta menos vendas já ganhas')}
      ${metric('Previsão de fechamento', money(s.projected), 'Ganhos + funil ponderado do mês')}
    </div>
    <div class="insight"><div><span class="eyebrow">LEITURA PARA DECIDIR</span><p><strong>${!s.target ? 'Defina uma meta para acompanhar o resultado.' : shortfall ? `A previsão ainda deixa ${money(shortfall)} para buscar.` : 'A previsão cobre a meta; acompanhe os próximos passos.'}</strong></p><p class="muted">${s.monthOpen.length} negócios previstos para o mês somam ${money(mgSum(s.monthOpen))}. ${s.priorities.length} ${s.priorities.length === 1 ? 'precisa' : 'precisam'} de atenção do gestor.${s.undated.length ? ` Outros ${s.undated.length} estão sem previsão e não entram no forecast.` : ''}</p></div>${btn('Entender a previsão', 'mgCalculation()')}</div>
    <div class="mg-columns">
      <section class="panel"><div class="panelhead"><h2>Como estamos diante da meta?</h2><span class="mg-status ${s.target && !s.gap ? 'good' : ''}">${s.target ? percent + '% realizado' : 'Sem meta'}</span></div>
        <div class="mg-kpi-line"><strong>${money(s.achieved)}</strong><span class="muted">de ${s.target ? money(s.target) : 'meta a definir'}</span></div>
        <div class="mg-progress" role="img" aria-label="${percent}% da meta realizado; previsão adicional de ${money(s.weighted)}"><span class="won" style="width:${Math.min(100, percent)}%"></span><span class="forecast" style="width:${Math.max(0, Math.min(100 - Math.min(100, percent), mgPct(s.weighted, s.target)))}%"></span></div>
        <div class="mg-key"><span>Vendas ganhas</span><span>Previsão adicional</span></div><p class="muted" style="margin-top:18px">${s.target ? `${money(s.weighted)} de previsão adicional; ${money(shortfall)} ainda sem cobertura ponderada.` : 'Edite as metas para comparar o realizado com o objetivo.'}</p>
      </section>
      <section class="panel mg-guide"><span class="eyebrow">EXPERIMENTE UMA DECISÃO</span><h2>Transforme um alerta em ação.</h2><p>Abra uma negociação abaixo, defina o próximo contato e salve. A atividade aparece no plano da equipe e o alerta de atraso é atualizado.</p><p>Um prazo novo organiza a execução; o negócio continua em aberto até a venda ser concluída.</p></section>
    </div>
    <section class="panel"><div class="panelhead"><h2>Quem precisa de apoio?</h2><span class="muted">Equipe · ${esc(monthLabel)}</span></div>${mgTeam(s)}</section>
    <div class="mg-columns">
      <section class="panel"><div class="panelhead"><h2>Negócios que pedem decisão</h2><span class="mg-status">${s.priorities.length} em atenção</span></div>
        ${s.priorities.map(d => `<article class="mg-priority"><div class="mg-priority-head"><h3>${esc(d.company)}</h3><span class="mg-status">${mgFlags(d).map(f => f.label).join(' · ')}</span></div><p class="muted">${esc(d.owner)} · ${esc(d.stage)} · ${money(d.value)}</p><p>${esc(mgFlags(d)[0].reason)}</p>${btn('Definir próxima ação', `mgDecision(${d.id})`)}</article>`).join('') || '<p class="mg-empty">Nenhum alerta para os negócios deste mês e destes filtros.</p>'}
      </section>
      <section class="panel"><h2>Onde está o valor do funil?</h2><p class="muted">Negócios com fechamento previsto neste mês.</p>${mgFunnel(s)}<p class="muted mg-method">Valor aberto é potencial de venda. O forecast aplica a probabilidade configurada em cada etapa.</p></section>
    </div>
    <section class="panel"><div class="panelhead"><h2>Plano de ação da equipe</h2>${btn('Ver todas as atividades', "go('Atividades')")}</div>${mgPlan(s)}</section>
    <section class="panel mg-method"><details><summary>Como os indicadores são calculados</summary><p>Ganhos: soma dos valores únicos das oportunidades com data de ganho no mês. Meta: soma das metas de receita única com o mesmo mês completo, responsável e funil. Previsão: ganhos do mês + valor aberto previsto no mês × probabilidade da etapa. Conversão: ganhas ÷ encerradas no período. Mensalidades e recebimentos não são somados a estes indicadores.</p><p>A amostra usa a posição de 07/11/2026. Outros meses podem não ter registros. Histórico de vendas fictícias não gera recebíveis automaticamente.</p></details><details><summary>Consultar o catálogo de fluxos e campos</summary>${commercialSpecs.map(([title, text]) => `<h3 style="margin-top:18px">${title}</h3><p>${text}</p>`).join('')}</details></section>
  </div>`;
}

function mgTeam(s) {
  const owners = [...new Set([...s.scoped.map(d => d.owner), ...mgGoalRows().map(g => g.owner)])].filter(Boolean);
  return table(['PESSOA', 'GANHO / META', 'ATINGIMENTO', 'CARTEIRA DO MÊS', 'ATENÇÃO', 'GESTÃO'], owners.map(owner => {
    const won = mgSum(s.won.filter(d => d.owner === owner));
    const goal = mgGoalRows().filter(g => g.owner === owner).reduce((sum, g) => sum + Number(g.target), 0);
    const priority = s.priorities.filter(d => d.owner === owner).length;
    return `<tr><td><div class="mg-person"><i>${esc(owner.charAt(0))}</i><strong>${esc(owner)}</strong></div></td><td>${money(won)}<p class="muted">Meta: ${goal ? money(goal) : 'não definida'}</p></td><td>${goal ? mgPct(won, goal) + '%' : '—'}<div class="mg-person-progress"><span style="width:${Math.min(100, mgPct(won, goal))}%"></span></div></td><td>${money(mgSum(s.monthOpen.filter(d => d.owner === owner)))}</td><td><span class="mg-status ${priority ? '' : 'good'}">${priority ? priority + (priority === 1 ? ' negócio' : ' negócios') : 'Em dia'}</span></td><td>${btn('Apoiar', `mgOwnerDetail('${esc(owner).replaceAll('&#39;', '&#92;&#39;')}')`)}</td></tr>`;
  })) + (!owners.length ? '<p class="mg-empty">Nenhum responsável neste filtro.</p>' : '');
}

function mgFunnel(s) {
  const stages = [...new Set(funnels.filter(f => !mgState.funnel || f.id === Number(mgState.funnel)).flatMap(f => f.stages.map(stage => stage.name)))];
  const total = mgSum(s.monthOpen);
  return stages.map(stage => {
    const list = s.monthOpen.filter(d => d.stage === stage);
    return `<div class="mg-stage"><div class="mg-kpi-line"><span>${esc(stage)} · ${list.length}</span><b>${money(mgSum(list))}</b></div><div class="mg-progress"><span style="width:${mgPct(mgSum(list), total)}%"></span></div></div>`;
  }).join('');
}

function mgPlan(s) {
  const records = activityRecords.filter(a => a.management && s.monthOpen.some(d => String(d.id) === String(a.deal)));
  return table(['ATIVIDADE / NEGÓCIO', 'RESPONSÁVEL', 'PRAZO', 'SITUAÇÃO', 'AÇÃO'], records.map(a => `<tr><td><strong>${esc(a.name)}</strong><p class="muted">${esc(a.company)}</p></td><td>${esc(a.owner)}</td><td>${opDate(a.due)}</td><td><span class="mg-status ${a.status === 'Concluída' || a.due >= mgReference ? 'good' : ''}">${a.status === 'Concluída' ? 'Concluída' : a.due < mgReference ? 'Atrasada' : 'Programada'}</span></td><td>${a.status === 'Concluída' ? btn('Próximo passo', `mgDecision(${Number(a.deal)})`) : btn('Revisar ação', `mgDecision(${Number(a.deal)})`)}</td></tr>`)) + (!records.length ? '<p class="mg-empty">Defina uma próxima ação em um negócio para montar o plano.</p>' : '');
}

function mgDrawer(html) { drawer(`<div class="mg-drawer">${html}</div>`); }

function mgDecision(id) {
  const d = deals.find(d => d.id === id);
  const flags = mgFlags(d);
  mgDrawer(`<span class="eyebrow">DECISÃO SOBRE A NEGOCIAÇÃO</span><h2>${esc(d.company)}</h2><p class="muted">${esc(d.name)} · ${money(d.value)} · ${esc(d.stage)}</p><div class="answer"><h3>O que merece atenção</h3>${flags.map(f => `<p><strong>${f.label}.</strong> ${esc(f.reason)}</p>`).join('') || '<p>Próxima ação programada. Acompanhe o resultado do contato.</p>'}<p>${esc(d.need || 'Revise o contexto com o responsável pela oportunidade.')}</p></div>
    <form onsubmit="event.preventDefault();mgSaveAction(${id},this)"><label for="mg-action">Próxima ação *</label><input id="mg-action" name="action" required maxlength="180" value="${esc(d.nextAction || '')}" placeholder="Ex.: Confirmar reunião com o decisor"><label for="mg-assignee">Responsável *</label><input id="mg-assignee" name="owner" required value="${esc(d.owner)}"><label for="mg-due">Prazo *</label><input id="mg-due" name="due" type="date" min="${mgReference}" value="${d.nextDate && d.nextDate >= mgReference ? d.nextDate : '2026-11-09'}" required><label for="mg-note">Orientação do gestor</label><textarea id="mg-note" name="note" placeholder="Qual resultado esperamos desse contato?">${esc(d.managementNote || '')}</textarea><p class="muted">Salva uma atividade vinculada e atualiza o próximo passo da oportunidade.</p><button class="primary">Salvar ação e atualizar gestão</button></form><div class="row">${btn('Editar negociação completa', `editDeal(${id})`)}</div>`);
}

function mgSaveAction(id, form) {
  const data = Object.fromEntries(new FormData(form));
  const d = deals.find(d => d.id === id);
  if (!data.action.trim() || !data.owner.trim() || data.due < mgReference) { notify('Informe ação, responsável e um prazo a partir de 07/11/2026'); return; }
  const old = activityRecords.find(a => String(a.deal) === String(id) && a.status !== 'Concluída');
  const action = { name: data.action.trim(), owner: data.owner.trim(), due: data.due, objective: data.note.trim(), company: d.company, deal: String(id), management: true };
  if (old) {
    const taskIndex = tasks.indexOf(old.name);
    if (taskIndex >= 0) tasks[taskIndex] = action.name;
    Object.assign(old, action);
  } else { activityRecords.push({ ...action, id: ++opSeq, type: 'Tarefa', status: 'Pendente' }); tasks.push(action.name); }
  Object.assign(d, { nextAction: action.name, nextDate: action.due, managementNote: action.objective });
  audit('Próxima ação definida pelo gestor', d.company + ' / ' + action.name);
  closeD(); render(); notify('Ação salva. Plano da equipe e alertas atualizados.');
}

function mgOwnerDetail(owner) {
  const s = mgData();
  const list = s.monthOpen.filter(d => d.owner === owner);
  const closed = s.closed.filter(d => d.owner === owner);
  const won = closed.filter(d => d.stage === 'Ganha');
  mgDrawer(`<span class="eyebrow">ACOMPANHAMENTO DA EQUIPE</span><h2>Apoiar ${esc(owner)}</h2><p>${list.length} negócios previstos no mês · ${money(mgSum(list))} de carteira.</p><div class="answer"><h3>Resultado do período</h3><p>${money(mgSum(won))} em vendas ganhas. Conversão: ${closed.length ? mgPct(won.length, closed.length) + '% (' + won.length + ' de ' + closed.length + ' encerradas)' : 'sem amostra de encerramentos'}.</p><p>Revise as oportunidades abaixo e combine um próximo passo com a pessoa responsável.</p></div>${list.map(d => `<div class="mg-priority"><h3>${esc(d.company)}</h3><p>${money(d.value)} · ${esc(d.stage)}</p><p>${mgFlags(d).map(f => esc(f.label)).join(' · ') || 'Próxima ação programada'}</p>${btn('Combinar ação', `mgDecision(${d.id})`)}</div>`).join('') || '<p>Nenhum negócio previsto neste mês.</p>'}`);
}

function mgCalculation() {
  const s = mgData();
  mgDrawer(`<span class="eyebrow">PREVISÃO COMERCIAL</span><h2>De onde vem a previsão?</h2><p>Negócios com fechamento previsto em ${esc(mgState.month.split('-').reverse().join('/'))}.</p>${s.monthOpen.map(d => { const prob = funnels.find(f => f.id === Number(d.funnel))?.stages.find(st => st.name === d.stage)?.prob || 0; return `<div class="mg-priority"><h3>${esc(d.company)}</h3><p>${money(d.value)} × ${prob}% = <strong>${money(d.value * prob / 100)}</strong></p><p class="muted">${esc(d.stage)} · probabilidade configurada</p></div>`; }).join('')}<div class="answer"><p>Ganhos do mês: <strong>${money(s.achieved)}</strong></p><p>Funil ponderado: <strong>${money(s.weighted)}</strong></p><p>Previsão total: <strong>${money(s.projected)}</strong></p></div><p class="muted">Estimativa por parâmetros do funil. Reagendar uma tarefa não altera o valor previsto. Recebimentos são acompanhados no Financeiro.</p>`);
}

function mgGoalForm() {
  const goals = mgGoalRows();
  mgDrawer(`<span class="eyebrow">PLANEJAMENTO COMERCIAL</span><h2>Metas de receita única</h2><p>Metas do mês e dos filtros selecionados.</p>${goals.length ? `<form onsubmit="event.preventDefault();mgSaveGoals(this)">${goals.map(g => `<label for="mg-goal-${g.id}">${esc(g.owner)} · ${esc(funnels.find(f => f.id === Number(g.funnel))?.name || 'Todos os funis')} (R$)</label><input id="mg-goal-${g.id}" name="goal-${g.id}" type="number" min="0" step="0.01" value="${Number(g.target)}" required>`).join('')}<button class="primary">Atualizar metas</button></form>` : '<p class="muted">Nenhuma meta mensal completa cadastrada para este filtro.</p>'}<div class="row">${btn('Cadastrar ou revisar metas', "closeD();go('Metas e forecast')")}</div><p class="muted">Estes são os mesmos registros da tela Metas e forecast. Para somar as metas da equipe, cadastre uma meta por pessoa e por funil, sem duplicar o período.</p>`);
}

function mgSaveGoals(form) {
  const data = new FormData(form);
  for (const g of mgGoalRows()) {
    const target = Number(data.get('goal-' + g.id));
    if (!Number.isFinite(target) || target < 0) { notify('Informe metas com valores válidos'); return; }
  }
  mgGoalRows().forEach(g => { g.target = Number(data.get('goal-' + g.id)); });
  audit('Metas comerciais atualizadas', mgState.month); closeD(); render(); notify('Metas e indicadores atualizados.');
}

function mgAnalysis() {
  const s = mgData();
  mgDrawer(`<span class="eyebrow">ASSISTENTE DA GESTÃO COMERCIAL</span><h2>O que fazer agora?</h2><div class="answer"><h3>Resultado e direção</h3><p>${s.target ? `${mgPct(s.achieved, s.target)}% da meta realizado. Faltam ${money(s.gap)} em novas vendas ganhas.` : 'Defina a meta para acompanhar o resultado.'} A previsão ponderada é ${money(s.projected)}.</p><h3>Prioridades sugeridas</h3>${s.priorities.map(d => `<p><strong>${esc(d.company)} · ${esc(d.owner)}.</strong> ${esc(mgFlags(d)[0].reason)}<br>${btn('Planejar ação', `mgDecision(${d.id})`)}</p>`).join('') || '<p>As oportunidades do mês estão sem alertas de execução. Revise as previsões com a equipe.</p>'}</div><p class="source">Leitura demonstrativa calculada por regras sobre os registros desta sessão. No produto, o assistente de IA usará o contexto e as fontes autorizadas.</p>`);
}

// Datas efetivas de encerramento permitem apurar novas vendas da sessão.
const mgFormerConfirmWin = confirmWin;
confirmWin = function(id, form) {
  const d = deals.find(d => d.id === id);
  const wasWon = d?.stage === 'Ganha';
  mgFormerConfirmWin(id, form);
  if (d?.stage === 'Ganha' && !wasWon) d.closedAt = mgReference;
};
const mgFormerSaveFullDeal = saveFullDeal;
saveFullDeal = function(id, form) {
  const d = deals.find(d => d.id === id);
  const previousStage = d.stage;
  mgFormerSaveFullDeal(id, form);
  if (previousStage !== d.stage) {
    d.stageSince = mgReference;
    d.closedAt = ['Ganha', 'Perdida'].includes(d.stage) ? (d.closedAt || mgReference) : '';
  }
};
const mgFormerMoveDeal = moveDeal;
moveDeal = function(id, stage) {
  const d = deals.find(d => d.id === id);
  const previousStage = d.stage;
  mgFormerMoveDeal(id, stage);
  if (d.stage !== previousStage) d.stageSince = mgReference;
};
const mgFormerGo = go;
go = function(destination) {
  const url = new URL(location.href);
  if (destination === 'Gestão comercial' && mod === 'Comercial') url.hash = 'gestao-comercial';
  else if (url.hash === '#gestao-comercial') url.hash = '';
  history.replaceState(null, '', url);
  mgFormerGo(destination);
};
if (location.hash === '#gestao-comercial') { mod = 'Comercial'; page = 'Gestão comercial'; }
render();
