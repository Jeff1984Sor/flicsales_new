// O mesmo roteiro acompanha a oportunidade, o workflow e a tarefa correspondente.
const pb = {progress: {}, contexts: {}, versions: {}};
const pbCopy = value => JSON.parse(JSON.stringify(value));
function pbLines(text) { return String(text || '').split(/\n+/).map(s => s.trim()).filter(Boolean); }
function pbQuestions(text) { return String(text || '').split(/\n+|(?<=\?)\s+/).map(s => s.trim()).filter(Boolean); }
function pbActive(p) { return p && p.active !== 'Não' && !p.archived; }
function pbMatches(p, deal) { return pbActive(p) && Number(p.funnel) === Number(deal.funnel) && p.stage === deal.stage; }
function pbForDeal(deal) { return ops.playbooks.find(p => pbMatches(p, deal)); }
function pbSnapshot(p) { return pbCopy({id: p.id, version: p.version || 1, name: p.name, funnel: p.funnel, stage: p.stage, objective: p.objective, questions: p.questions, criteria: p.criteria, objections: p.objections, next: p.next, owner: p.owner}); }
function pbKey(dealId, ref) { return [dealId, ref.funnel, ref.stage, ref.id, ref.version].join('|'); }
function pbContext(dealId, ref) {
  const key = pbKey(dealId, ref);
  pb.contexts[key] ||= {key, dealId, ref: pbCopy(ref)};
  pb.progress[key] ||= {answers: {}, criteria: {}, notes: '', consultedAt: '', consultedBy: '', savedAt: ''};
  return pb.contexts[key];
}
function pbCounts(context) { const data = pb.progress[context.key], total = pbLines(context.ref.criteria).length; return {done: Array.from({length: total}, (_, i) => data.criteria[i]).filter(Boolean).length, total, data}; }
function pbDealForRun(run) {
  if (run.module !== 'Comercial') return null;
  if (run.entityType === 'deal') return wfRunRecord(run);
  if (run.entityType === 'proposal') return deals.find(d => d.id === Number(wfRunRecord(run)?.deal));
  return null;
}
function pbWorkflowSupported(f) { return f.scope !== 'Financeiro' && ['task', 'approval'].includes(f.kind); }
function pbChoiceText(choice) { return choice === 'auto' ? 'Automático conforme funil e etapa' : ops.playbooks.find(p => p.id === Number(choice))?.name || 'Sem roteiro de apoio'; }
function pbAttach(activity, deal, choice, required, run) {
  if (!deal || !choice) return;
  const selected = choice === 'auto' ? pbForDeal(deal) : ops.playbooks.find(p => p.id === Number(choice));
  activity.playbookRequest = {dealId: deal.id, funnel: deal.funnel, stage: deal.stage, choice, required: !!required};
  if (selected && pbMatches(selected, deal)) {
    activity.playbook = {dealId: deal.id, ref: pbSnapshot(selected), required: !!required};
    pbContext(deal.id, activity.playbook.ref);
    if (run) wfLog(run, 'Consultar playbook: ' + selected.name + ' · versão ' + selected.version);
  } else if (run) wfLog(run, 'Playbook aguardando configuração para ' + deal.stage);
}
function pbResolveTask(activity) {
  if (activity.playbook) return activity.playbook;
  const request = activity.playbookRequest;
  if (!request) return null;
  const deal = deals.find(d => d.id === request.dealId);
  if (!deal) return null;
  pbAttach(activity, {...deal, stage: request.stage, funnel: request.funnel}, request.choice, request.required);
  return activity.playbook || null;
}
function pbTaskConsulted(activity) {
  const link = pbResolveTask(activity);
  return !!(link && pb.progress[pbKey(link.dealId, link.ref)]?.consultedAt);
}
function pbRelatedTasks(deal) { return activityRecords.filter(a => Number(a.deal) === deal.id && a.playbookRequest && a.playbookRequest.stage === deal.stage); }
function pbOpportunityCard(deal) {
  const p = pbForDeal(deal), tasks = pbRelatedTasks(deal), linked = tasks.find(a => a.workflowId && a.status !== 'Concluída') || tasks.find(a => a.workflowId) || tasks.find(a => a.status !== 'Concluída') || tasks[0];
  if (!p) return `<section class="pb-op-card"><span class="eyebrow">PLAYBOOK DA ETAPA</span><h3>${dxOpen(deal) ? 'Roteiro ainda não definido' : 'Histórico de orientação'}</h3><p class="dx-hint">${esc(funnels.find(f => f.id === deal.funnel)?.name || 'Funil')} / ${esc(deal.stage)}</p><div class="dx-actions">${dxOpen(deal) ? dxButton('Criar roteiro desta etapa', 'pbNewForDeal', [deal.id]) : ''}${dxButton('Ver consultas anteriores', 'pbHistory', [deal.id])}</div></section>`;
  const context = pbContext(deal.id, pbSnapshot(p)), {done, total, data} = pbCounts(context), run = wf.runs.find(r => r.id === linked?.workflowId);
  return `<section class="pb-op-card"><div class="panelhead"><span class="eyebrow">PLAYBOOK DA ETAPA</span>${dxBadge(data.consultedAt ? 'Consulta confirmada' : 'Consulta pendente', data.consultedAt ? 'good' : '')}</div><h3>${esc(p.name)}</h3><p class="dx-hint">${esc(funnels.find(f => f.id === Number(p.funnel))?.name || '')} / ${esc(p.stage)} · versão ${p.version}</p><p>${esc(p.objective)}</p><p class="pb-progress">${done} de ${total} critérios preenchidos${data.consultedAt ? ' · por ' + esc(data.consultedBy) : ''}</p>${linked ? `<div class="pb-task-origin"><b>${run ? 'Workflow: ' + esc(run.definition.name) : 'Tarefa vinculada'}</b><p>${esc(linked.name)} · ${esc(linked.owner)} · ${opDate(linked.due)} · ${esc(linked.status)}</p></div>` : ''}<div class="dx-actions">${dxButton('Consultar playbook', 'pbOpen', [deal.id], 'primary')}${linked ? dxButton(run ? 'Ver tarefa do workflow' : 'Ver atividade vinculada', 'wfOpenActivity', [linked.id]) : dxButton('Preparar próxima atividade', 'pbPrepareNext', [context.key])}${dxButton('Ver consultas anteriores', 'pbHistory', [deal.id])}</div></section>`;
}
function pbOpportunity(id) {
  opQuery = ''; opFilter = 'Todos'; dxNav('Comercial', 'Oportunidades');
  const deal = deals.find(d => d.id === id); if (!deal) return;
  funnelId = deal.funnel; render(); detail(id);
  history.replaceState(null, '', '#oportunidade-' + id);
}
function pbOpen(dealId, taskId) {
  const deal = deals.find(d => d.id === dealId), activity = taskId ? activityRecords.find(a => a.id === taskId) : null;
  if (!deal) return;
  const link = activity ? pbResolveTask(activity) : null, current = pbForDeal(deal), ref = link?.ref || (!activity && current ? pbSnapshot(current) : null);
  if (!ref) { dxDrawer('Configurar orientação da etapa', `<p>Defina um playbook para ${esc(activity?.playbookRequest?.stage || deal.stage)} neste funil para orientar a tarefa.</p><div class="dx-actions">${dxButton('Abrir oportunidade', 'pbOpportunity', [deal.id])}${dxButton('Abrir catálogo de playbooks', 'dxNav', ['Comercial', 'Playbooks'])}</div>`); return; }
  const context = pbContext(deal.id, ref), {data, done, total} = pbCounts(context), questions = pbQuestions(ref.questions), criteria = pbLines(ref.criteria);
  const owner = activity?.owner || deal.owner, stageChanged = ref.stage !== deal.stage || Number(ref.funnel) !== Number(deal.funnel);
  dxDrawer(ref.name, `<span class="eyebrow">PLAYBOOK / ${esc(ref.stage)} / VERSÃO ${ref.version}</span><p class="muted">${esc(deal.company)} · ${esc(deal.name)} · execução de ${esc(owner)}</p>${stageChanged ? '<div class="dx-note">Este roteiro pertence à etapa da tarefa original. A oportunidade agora está em ' + esc(deal.stage) + '.</div>' : ''}<div class="pb-read-status">${dxBadge(data.consultedAt ? 'Consulta confirmada' : 'Consulta pendente', data.consultedAt ? 'good' : '')}<p>${done} de ${total} critérios preenchidos${data.consultedAt ? ' · ' + esc(data.consultedBy) + ' · ' + esc(data.consultedAt) : ''}</p></div><h3>Objetivo da etapa</h3><p>${esc(ref.objective)}</p><form onsubmit="event.preventDefault();pbSaveProgress('${esc(context.key)}',this,event.submitter?.value==='read',${taskId || 0})"><h3 class="pb-section-title">Perguntas e respostas do negócio</h3>${questions.map((q, i) => `<label for="pb-q-${i}">${esc(q)}</label><textarea id="pb-q-${i}" name="answer_${i}" placeholder="Registre a resposta do cliente">${esc(data.answers[i] || '')}</textarea>`).join('')}<h3 class="pb-section-title">Critérios para avançar</h3>${criteria.map((criterion, i) => `<label class="dx-check"><input type="checkbox" name="criterion_${i}" ${data.criteria[i] ? 'checked' : ''}>${esc(criterion)}</label>`).join('')}${ref.objections ? '<h3 class="pb-section-title">Objeções e orientações</h3><div class="dx-source">' + esc(ref.objections) + '</div>' : ''}<h3 class="pb-section-title">Próximo passo sugerido</h3><p>${esc(ref.next || 'Combine o próximo passo com o cliente.')}</p><label for="pb-notes">Observações desta aplicação</label><textarea id="pb-notes" name="notes">${esc(data.notes)}</textarea><p class="dx-hint">Confirmar a consulta registra a leitura. Os critérios indicam o que já foi executado nesta oportunidade.</p><div class="dx-actions"><button type="submit" value="save">Salvar respostas</button><button type="submit" class="primary" value="read">${data.consultedAt ? 'Atualizar consulta' : 'Confirmar consulta'}</button></div></form><div class="dx-actions">${activity && activity.status !== 'Concluída' && data.consultedAt ? dxButton('Concluir tarefa vinculada', 'pbCompleteTask', [activity.id], 'primary') : ''}${dxButton('Preparar próxima atividade', 'pbPrepareNext', [context.key])}${dxButton('Voltar à oportunidade', 'pbOpportunity', [deal.id])}</div>`);
}
function pbSaveProgress(key, form, confirm, taskId = 0) {
  const context = pb.contexts[key], data = pb.progress[key]; if (!context || !data) return false;
  const values = Object.fromEntries(new FormData(form)), activity = activityRecords.find(a => a.id === taskId), deal = deals.find(d => d.id === context.dealId);
  pbQuestions(context.ref.questions).forEach((_, i) => { data.answers[i] = values['answer_' + i] || ''; });
  pbLines(context.ref.criteria).forEach((_, i) => { data.criteria[i] = !!values['criterion_' + i]; });
  data.notes = values.notes || ''; data.savedAt = wfTime();
  if (confirm && !data.consultedAt) {
    data.consultedAt = data.savedAt; data.consultedBy = activity?.owner || deal.owner;
    const linkedTasks = activity ? [activity] : activityRecords.filter(a => a.playbook && pbKey(a.playbook.dealId, a.playbook.ref) === key);
    [...new Set(linkedTasks.map(a => a.workflowId).filter(Boolean))].forEach(id => { const run = wf.runs.find(r => r.id === id); if (run) wfLog(run, 'Consulta confirmada: ' + context.ref.name + ' · versão ' + context.ref.version, data.consultedBy); });
    dxAudit('Playbook consultado', deal.company + ' / ' + context.ref.name + ' / v' + context.ref.version);
  } else dxAudit('Respostas do playbook atualizadas', deal.company + ' / ' + context.ref.name);
  render(); pbOpen(context.dealId, taskId || undefined); notify(confirm ? 'Consulta registrada. As respostas e os critérios foram salvos.' : 'Respostas e critérios salvos nesta oportunidade.'); return true;
}
function pbOpenTask(id) { const a = activityRecords.find(a => a.id === id); if (a?.playbookRequest) pbOpen(a.playbookRequest.dealId, id); }
function pbCompleteTask(id) { finishActivity(id); const a = activityRecords.find(a => a.id === id); if (a?.status === 'Concluída') { render(); pbOpenTask(id); notify('Tarefa concluída. A consulta permanece no histórico da oportunidade.'); } }
function pbHistory(dealId) {
  const records = Object.values(pb.contexts).filter(c => c.dealId === dealId && (pb.progress[c.key].consultedAt || pb.progress[c.key].savedAt));
  dxDrawer('Consultas de playbooks da oportunidade', `${table(['ROTEIRO', 'ETAPA', 'CONSULTA', 'CRITÉRIOS'], records.map(c => { const {data, done, total} = pbCounts(c); return `<tr><td>${esc(c.ref.name)} · v${c.ref.version}</td><td>${esc(c.ref.stage)}</td><td>${data.consultedAt ? esc(data.consultedBy) + '<p>' + esc(data.consultedAt) + '</p>' : 'Respostas salvas; leitura não confirmada'}</td><td>${done} / ${total}</td></tr>`; }))}${!records.length ? '<p class="dx-empty">As consultas e respostas salvas aparecerão aqui.</p>' : ''}<div class="dx-actions">${dxButton('Voltar à oportunidade', 'pbOpportunity', [dealId])}</div>`);
}
function pbPrepareNext(key) {
  const context = pb.contexts[key], deal = context && deals.find(d => d.id === context.dealId); if (!deal) return;
  dxNav('Comercial', 'Atividades'); activityForm();
  const form = $('#drawer form'), values = {name: context.ref.next || 'Combinar próximo passo com ' + deal.company, type: 'Reunião', owner: deal.owner, company: deal.company, deal: String(deal.id), due: wfDate(1), time: '14:00', end: '14:30', timezone: 'America/Sao_Paulo', objective: context.ref.objective};
  Object.entries(values).forEach(([name, value]) => { if (form.elements[name]) form.elements[name].value = value; });
  form.insertAdjacentHTML('beforeend', `<input type="hidden" name="pbContextKey" value="${esc(key)}"><div class="dx-note">Atividade preparada a partir do playbook ${esc(context.ref.name)} · v${context.ref.version}. Confira responsável, data e horário antes de salvar.</div>`);
}
function pbTaskCard(activity) {
  const link = pbResolveTask(activity), data = link && pb.progress[pbKey(link.dealId, link.ref)];
  return `<section class="pb-task-card"><span class="eyebrow">ROTEIRO DE APOIO À TAREFA</span><h3>${esc(link?.ref.name || 'Playbook da etapa a configurar')}</h3><p>${link ? esc(link.ref.stage) + ' · versão ' + link.ref.version : esc(activity.playbookRequest.stage)}</p><p>${data?.consultedAt ? 'Consulta confirmada por ' + esc(data.consultedBy) : activity.playbookRequest.required ? 'Confirme a consulta antes de concluir esta tarefa.' : 'Consulta disponível para orientar a execução.'}</p>${dxButton('Consultar roteiro da tarefa', 'pbOpenTask', [activity.id], 'primary')}</section>`;
}

// Catálogo com vínculo explícito ao funil e à etapa.
function pbCatalog() {
  return dxWrap('Playbooks', 'Roteiros que aparecem na oportunidade e orientam as tarefas dos workflows.', `<div class="pb-catalog-grid">${ops.playbooks.map(p => { const matches = deals.filter(d => dxOpen(d) && pbMatches(p, d)), flowCount = wf.flows.filter(f => pbWorkflowSupported(f) && (f.kind !== 'task' || f.stage === p.stage) && (f.playbookId === 'auto' || Number(f.playbookId) === p.id)).length; return `<section class="panel"><div class="panelhead"><span class="eyebrow">ROTEIRO COMERCIAL</span>${dxBadge(pbActive(p) ? 'Ativo' : 'Pausado', pbActive(p) ? 'good' : '')}</div><h2>${esc(p.name)}</h2><p class="dx-hint">${esc(funnels.find(f => f.id === Number(p.funnel))?.name || 'Funil não definido')} / ${esc(p.stage || 'Etapa não definida')} · versão ${p.version}</p><p>${esc(p.objective)}</p><p>${matches.length} ${matches.length === 1 ? 'oportunidade nesta etapa' : 'oportunidades nesta etapa'} · ${flowCount} ${flowCount === 1 ? 'fluxo com orientação configurada' : 'fluxos com orientação configurada'}</p><div class="dx-actions">${dxButton('Ver roteiro', 'pbPreview', [p.id])}${dxButton('Configurar playbook', 'entityForm', ['Playbooks', p.id])}${matches[0] ? dxButton('Abrir exemplo na oportunidade', 'pbOpportunity', [matches[0].id], 'primary') : ''}</div></section>`; }).join('')}</div>`, dxButton('Novo playbook', 'entityForm', ['Playbooks'], 'primary'));
}
function pbPreview(id) {
  const p = ops.playbooks.find(p => p.id === id), match = deals.find(d => dxOpen(d) && pbMatches(p, d)); if (!p) return;
  dxDrawer(p.name, `<p class="muted">${esc(funnels.find(f => f.id === Number(p.funnel))?.name || '')} / ${esc(p.stage)} · versão ${p.version}</p><h3>Objetivo</h3><p>${esc(p.objective)}</p><h3 class="pb-section-title">Perguntas e orientações</h3><ul>${pbQuestions(p.questions).map(q => '<li>' + esc(q) + '</li>').join('')}</ul><h3 class="pb-section-title">Critérios para avançar</h3><ul>${pbLines(p.criteria).map(q => '<li>' + esc(q) + '</li>').join('')}</ul><h3 class="pb-section-title">Objeções</h3><p>${esc(p.objections)}</p><h3 class="pb-section-title">Próxima ação padrão</h3><p>${esc(p.next)}</p><div class="dx-actions">${match ? dxButton('Aplicar na oportunidade de exemplo', 'pbOpportunity', [match.id], 'primary') : ''}${dxButton('Configurar playbook', 'entityForm', ['Playbooks', id])}</div>`);
}
function pbForm(id, defaults = {}) {
  const p = ops.playbooks.find(p => p.id === id) || {name: '', funnel: String(funnelId), stage: currentFunnel().stages[0].name, active: 'Sim', ...defaults}, funnel = funnels.find(f => f.id === Number(p.funnel)) || currentFunnel();
  dxDrawer(id ? 'Configurar playbook' : 'Novo playbook', `<form onsubmit="event.preventDefault();saveEntity('Playbooks',${id || 0},this)">${dxField('Nome do playbook', 'name', p.name, 'text', true)}${dxSelect('Funil de aplicação', 'funnel', funnels.map(f => ({value: f.id, label: f.name})), p.funnel, true)}${dxSelect('Etapa de aplicação', 'stage', funnel.stages.map(s => s.name), p.stage, true)}${dxField('Objetivo da etapa', 'objective', p.objective, 'text', true)}${[['questions', 'Perguntas e orientações · uma por linha'], ['criteria', 'Critérios para avançar · um por linha'], ['objections', 'Objeções e orientações de resposta']].map(([name, label]) => `<label for="pb-${name}">${label}</label><textarea id="pb-${name}" name="${name}" ${name === 'criteria' ? 'required' : ''}>${esc(p[name] || '')}</textarea>`).join('')}${dxField('Próxima ação sugerida', 'next', p.next, 'text', true)}${dxField('Responsável pelo conteúdo', 'owner', p.owner || 'Marina', 'text', true)}${dxSelect('Situação', 'active', ['Sim', 'Não'].map(v => ({value: v, label: v === 'Sim' ? 'Ativo' : 'Pausado'})), p.active)}<p class="dx-hint">O roteiro ativo aparece nas oportunidades deste funil e desta etapa. Alterações de conteúdo geram uma nova versão; tarefas anteriores preservam a orientação recebida.</p><button class="primary">Salvar playbook</button></form>`);
  $('#drawer select[name="funnel"]').addEventListener('change', e => { const f = funnels.find(f => f.id === Number(e.target.value)); $('#drawer select[name="stage"]').innerHTML = f.stages.map(s => `<option value="${esc(s.name)}">${esc(s.name)}</option>`).join(''); });
}
function pbNewForDeal(id) { const d = deals.find(d => d.id === id); pbForm(0, {name: 'Roteiro de ' + d.stage, funnel: String(d.funnel), stage: d.stage, owner: d.owner}); }
function pbSaveCatalog(id, form) {
  const v = Object.fromEntries(new FormData(form)), f = funnels.find(f => f.id === Number(v.funnel)), old = ops.playbooks.find(p => p.id === id);
  if (!f || !f.stages.some(s => s.name === v.stage) || !v.name.trim() || !v.criteria.trim()) { notify('Defina nome, funil, etapa e critérios do roteiro.'); return false; }
  if (v.active === 'Sim' && ops.playbooks.some(p => p.id !== id && pbActive(p) && Number(p.funnel) === f.id && p.stage === v.stage)) { notify('Já existe um roteiro ativo nesta etapa. Edite esse roteiro ou escolha outra etapa.'); return false; }
  const fields = ['name', 'funnel', 'stage', 'objective', 'questions', 'criteria', 'objections', 'next', 'owner'], changed = old && fields.some(k => String(old[k] || '') !== String(v[k] || ''));
  if (changed) pb.versions[old.id + ':' + old.version] = pbSnapshot(old);
  const next = {...v, id: old?.id || ++opSeq, version: old ? old.version + (changed ? 1 : 0) : 1};
  if (old) Object.assign(old, next); else ops.playbooks.push(next);
  dxAudit('Playbook salvo', next.name + ' / versão ' + next.version); closeD(); mod = 'Comercial'; page = 'Playbooks'; render(); notify('Playbook disponível para a etapa e para as próximas tarefas.'); return true;
}

// Exemplos de roteiro nas etapas atuais das oportunidades.
ops.playbooks.forEach(p => { p.version ||= 1; p.active ||= 'Sim'; });
const pbDiscovery = ops.playbooks.find(p => p.name === 'Discovery consultivo');
if (pbDiscovery) Object.assign(pbDiscovery, {
  questions: 'Qual problema precisa resolver?\nComo a equipe trabalha hoje?\nQual o impacto no negócio?\nQuem participa da decisão?',
  criteria: 'Necessidade e impacto registrados\nDecisor e processo de compra identificados\nPróximo passo combinado com o cliente',
  objections: 'Se o cliente disser que precisa pensar, confirme qual informação falta para decidir.\nSe faltar orçamento, investigue prioridade e processo de aprovação.',
  next: 'Agendar validação do diagnóstico com o decisor'
});
ops.playbooks.push({id: ++opSeq, name: 'Proposta com escopo confirmado', funnel: '1', stage: 'Proposta', version: 1, active: 'Sim', owner: 'Marina', objective: 'Preparar uma proposta alinhada à necessidade e ao processo de decisão.', questions: 'Quais entregáveis foram combinados?\nQual condição de pagamento precisa ser avaliada?\nQuem aprovará a proposta?', criteria: 'Escopo e entregáveis validados\nValores e condição de pagamento registrados\nReunião de devolutiva combinada', objections: 'Para pedidos de desconto, investigue a condição necessária e encaminhe para a aprovação prevista no workflow.', next: 'Agendar devolutiva da proposta com o decisor'},
  {id: ++opSeq, name: 'Negociação com próximo passo', funnel: '1', stage: 'Negociação', version: 1, active: 'Sim', owner: 'Marina', objective: 'Resolver os pontos pendentes e combinar uma decisão com prazo.', questions: 'O que falta para aprovar o escopo?\nQuem confirma a condição comercial?\nQual é a data de decisão?', criteria: 'Pendências de escopo esclarecidas\nCondição comercial aprovada quando necessário\nPróximo passo com responsável e data registrados', objections: 'Se a decisão for adiada, registre o motivo e combine uma data objetiva de retorno.', next: 'Confirmar decisão e próximos passos com o cliente'});

// Pontos de integração com as telas existentes.
const pbOldDetail = detail;
detail = function(id) { pbOldDetail(id); const deal = deals.find(d => d.id === id); if (!deal) return; const metrics = $('#drawer .dx-main .metrics'); if (metrics) metrics.insertAdjacentHTML('beforebegin', pbOpportunityCard(deal)); };
const pbOldEntityForm = entityForm;
entityForm = function(key, id) { if (key === 'Playbooks') pbForm(id); else pbOldEntityForm(key, id); };
const pbOldSaveEntity = saveEntity;
saveEntity = function(key, id, form) { if (key === 'Playbooks') return pbSaveCatalog(id, form); return pbOldSaveEntity(key, id, form); };
const pbOldActivityForm = activityForm;
activityForm = function(id) { pbOldActivityForm(id); const activity = activityRecords.find(a => a.id === id); if (activity?.playbookRequest) $('#drawer form').insertAdjacentHTML('beforebegin', pbTaskCard(activity)); };
const pbOldSaveActivity = saveActivity;
saveActivity = function(id, form) { const old = activityRecords.find(a => a.id === id); if (old?.playbookRequest && Number(form.elements.deal.value) !== old.playbookRequest.dealId) { notify('Preserve a oportunidade vinculada ao roteiro desta tarefa. Crie outra atividade para um negócio diferente.'); return; } const key = form.elements.pbContextKey?.value, count = activityRecords.length; pbOldSaveActivity(id, form); if (!id && activityRecords.length > count && key && pb.contexts[key]) { const context = pb.contexts[key], activity = activityRecords.at(-1); activity.playbook = {dealId: context.dealId, ref: pbCopy(context.ref), required: false}; activity.playbookRequest = {dealId: context.dealId, funnel: context.ref.funnel, stage: context.ref.stage, choice: String(context.ref.id), required: false}; const deal = deals.find(d => d.id === context.dealId); if (deal && deal.stage === context.ref.stage && Number(deal.funnel) === Number(context.ref.funnel)) { deal.nextAction = activity.name; deal.nextDate = activity.due; } render(); } };
const pbOldFinishActivity = finishActivity;
finishActivity = function(id) { const a = activityRecords.find(a => a.id === id); if (a?.status !== 'Concluída' && a?.playbookRequest?.required && !pbTaskConsulted(a)) { pbOpenTask(id); notify('Confirme a consulta ao playbook indicado antes de concluir esta tarefa.'); return false; } return pbOldFinishActivity(id); };
const pbOldWorkflowTask = wfTask;
wfTask = function(run, name, owner, role) { const activity = pbOldWorkflowTask(run, name, owner, role), deal = pbDealForRun(run); if (deal && run.definition.playbookId) pbAttach(activity, deal, run.definition.playbookId, run.definition.playbookReadRequired, run); return activity; };
const pbOldWorkflowEditor = wfEditor;
wfEditor = function() {
  pbOldWorkflowEditor(); const f = wf.editor; if (!f || !pbWorkflowSupported(f)) return;
  const form = $('#drawer form'), actions = form?.querySelector('.dx-actions'); if (!actions) return;
  if (f.step === 3) actions.insertAdjacentHTML('beforebegin', `<section class="pb-workflow-config"><h3>Orientação para a oportunidade</h3>${dxSelect('Playbook de apoio no Comercial', 'pbPlaybookId', [{value: '', label: 'Sem playbook'}, {value: 'auto', label: 'Automático conforme funil e etapa'}, ...ops.playbooks.filter(p => pbActive(p) && (f.kind !== 'task' || p.stage === f.stage)).map(p => ({value: String(p.id), label: p.name + ' / ' + (funnels.find(x => x.id === Number(p.funnel))?.name || '') + ' / ' + p.stage}))], f.playbookId || '')}<label class="dx-check"><input type="checkbox" name="pbReadRequired" ${f.playbookReadRequired ? 'checked' : ''}>Exigir confirmação de consulta antes de concluir a tarefa</label><p class="dx-hint">Automático utiliza o roteiro ativo da etapa. Ao escolher um roteiro específico, a regra comercial se aplica somente ao funil e à etapa desse roteiro.</p></section>`);
  if (f.step === 4 && f.playbookId) actions.insertAdjacentHTML('beforebegin', `<div class="pb-flow-summary"><b>Playbook no Comercial</b><p>${esc(pbChoiceText(f.playbookId))}</p><p>${f.playbookReadRequired ? 'Confirmação de consulta exigida para concluir a tarefa.' : 'Roteiro disponível para orientar a execução.'}</p></div>`);
};
const pbOldWorkflowNext = wfNext;
wfNext = function(form) { const f = wf.editor; if (f?.step === 3 && pbWorkflowSupported(f) && form.elements.pbPlaybookId) { const values = Object.fromEntries(new FormData(form)); f.playbookId = values.pbPlaybookId; f.playbookReadRequired = !!values.pbPlaybookId && !!values.pbReadRequired; } pbOldWorkflowNext(form); };
const pbOldEligible = wfEligible;
wfEligible = function(f, type, record, origin) { if (!pbOldEligible(f, type, record, origin)) return false; if (wfModule(type, origin) === 'Comercial' && pbWorkflowSupported(f) && f.playbookId && f.playbookId !== 'auto') { const deal = type === 'deal' ? record : type === 'proposal' ? deals.find(d => d.id === Number(record.deal)) : null; return !!deal && pbMatches(ops.playbooks.find(p => p.id === Number(f.playbookId)), deal); } return true; };
const pbOldFlowCard = wfFlowCard;
wfFlowCard = function(f) { const html = pbOldFlowCard(f); return f.playbookId && pbWorkflowSupported(f) ? html.replace('<div class="dx-actions">', `<div class="pb-flow-summary"><b>Consultar playbook no Comercial</b><p>${esc(pbChoiceText(f.playbookId))}${f.playbookReadRequired ? ' · confirmação de consulta exigida' : ''}</p></div><div class="dx-actions">`) : html; };
const pbOldOpenRun = wfOpenRun;
wfOpenRun = function(id) { pbOldOpenRun(id); const run = wf.runs.find(r => r.id === id), activity = run?.taskIds.map(id => activityRecords.find(a => a.id === id)).find(a => a?.playbookRequest); if (activity) { const anchor = $('#drawer .dx-main dl'); if (anchor) anchor.insertAdjacentHTML('beforebegin', pbTaskCard(activity)); } };

// Workflow inicial de discovery: um exemplo completo já aparece na Horizonte.
const pbDiscoveryFlow = {...wfDefinition('task'), id: ++opSeq};
wfApplyScope(pbDiscoveryFlow, 'Comercial');
Object.assign(pbDiscoveryFlow, {name: 'Orientar discovery com playbook', stage: 'Discovery', owner: 'Responsável do registro', days: 1, task: 'Consultar playbook e preparar discovery de {{empresa}}', playbookId: 'auto', playbookReadRequired: true});
wf.flows.push(pbDiscoveryFlow); wfStart(pbDiscoveryFlow.id, 'deal', 3);
const pbNegotiationFlow = wf.flows.find(f => f.kind === 'task' && f.scope === 'Geral');
if (pbNegotiationFlow) pbNegotiationFlow.playbookId = 'auto';

const pbOldGuide = dxGuide;
dxGuide = function() { return pbOldGuide() + dxPanel('Da oportunidade ao playbook e ao workflow', '<p>Abra a Horizonte em Discovery. Consulte o roteiro, salve respostas e critérios, confirme a leitura e confira a tarefa criada para Marina pelo workflow.</p>' + dxButton('Abrir oportunidade da Horizonte', 'pbOpportunity', [3], 'primary')); };
const pbOldRender = render;
render = function() { pbOldRender(); if (page === 'Playbooks') $('#main').innerHTML = `<div class="dx-demo-band"><span><b>DEMONSTRAÇÃO INTERATIVA</b> · Dados fictícios · Alterações até recarregar</span><div class="row">${dxButton('Exemplos de uso', 'dxNav', ['Núcleo', 'Exemplos de uso'])}${dxButton('Restaurar exemplos', 'dxResetConfirm')}</div></div>` + pbCatalog(); };
function pbInitialHash() { const match = location.hash.match(/^#oportunidade-(\d+)$/); if (match && deals.some(d => d.id === Number(match[1]))) pbOpportunity(Number(match[1])); }
window.addEventListener('hashchange', pbInitialHash);
render(); pbInitialHash();
