// Workflows da demonstração: decisões humanas, distribuição e tarefas vinculadas.
// As entradas de exemplo representam eventos locais; nenhum serviço externo é chamado.
const wf = {
  tab: 'Meus fluxos', filter: 'Todas', editor: null, clock: 0, flows: [], runs: [],
  leads: [
    {id: 20001, name: 'Beatriz Rocha', company: 'Brisa Consultoria', email: 'beatriz@brisa.example', phone: '(11) 0000-4101', source: 'Site', need: 'Organizar propostas e próximos contatos da equipe.', received: false, owner: ''},
    {id: 20002, name: 'Diego Lima', company: 'Conecta Serviços', email: 'diego@conecta.example', phone: '(11) 0000-4102', source: 'Site', need: 'Acompanhar negociações e recebimentos no mesmo lugar.', received: false, owner: ''},
    {id: 20003, name: 'Lara Mendes', company: 'Órbita Tecnologia', email: 'lara@orbita.example', phone: '(11) 0000-4103', source: 'Site', need: 'Distribuir novos contatos e acompanhar os retornos.', received: false, owner: ''}
  ]
};
const wfModels = {
  review: {label: 'Revisão de cadastro', area: 'Geral', name: 'Revisar cadastros incompletos', event: 'company.saved', trigger: 'Cadastro de empresa salvo', description: 'Encaminhar um cadastro sem e-mail financeiro para conferência.', owner: 'Francine', days: 1, task: 'Revisar cadastro de {{empresa}}'},
  approval: {label: 'Aprovação de proposta', area: 'Comercial', name: 'Aprovar descontos acima de 5%', event: 'proposal.submitted', trigger: 'Proposta encaminhada para aprovação', description: 'Pedir aprovação de uma condição comercial antes de prosseguir.', owner: 'Marina', days: 1, threshold: 5, task: 'Aprovar desconto da proposta de {{empresa}}'},
  distribution: {label: 'Distribuição de leads', area: 'Comercial', name: 'Distribuir leads do site', event: 'lead.received', trigger: 'Novo lead recebido', description: 'Escolher o responsável e criar a tarefa de primeiro contato.', members: ['Marina', 'Lucas'], method: 'Alternada', source: 'Site', days: 1, task: 'Fazer primeiro contato com {{contato}} · {{empresa}}'},
  task: {label: 'Tarefa com responsável automático', area: 'Geral', name: 'Próximas ações no Comercial e Financeiro', event: 'deal.stage', trigger: 'Oportunidade entrou em uma etapa', description: 'Criar uma tarefa quando o registro exigir o próximo passo.', owner: 'Responsável do registro', stage: 'Negociação', days: 2, task: 'Confirmar próximos passos com {{empresa}}'}
};
const wfClone = value => JSON.parse(JSON.stringify(value));
function wfPeople(area) {
  return dx.users.filter(u => u.status === 'Ativo' && (u.role === 'Administradora' || (area === 'Geral' ? ['Comercial', 'Financeiro'].every(m => u.modules.includes(m)) : u.modules.includes(area)))).map(u => u.name.split(' ')[0]);
}
function wfPersonActive(name, area) { return wfPeople(area).includes(name); }
function wfDate(days) {
  const date = new Date(DX_DAY + 'T12:00:00Z');
  let left = Number(days);
  while (left > 0) { date.setUTCDate(date.getUTCDate() + 1); if (![0, 6].includes(date.getUTCDay())) left--; }
  return date.toISOString().slice(0, 10);
}
function wfTime() {
  const date = new Date(DX_DAY + 'T09:00:00Z'); date.setUTCMinutes(date.getUTCMinutes() + wf.clock++);
  return opDate(date.toISOString().slice(0, 10)) + ' · ' + date.toISOString().slice(11, 16);
}
function wfDefinition(kind) { return {...wfClone(wfModels[kind]), kind, scope: wfModels[kind].area, version: 1, cursor: 0, financeCursor: 0, financeOwner: kind === 'approval' ? 'Francine' : 'Paula', financeMembers: ['Paula'], financeTask: kind === 'distribution' ? 'Contatar {{empresa}} sobre o título vencido' : kind === 'approval' ? 'Aprovar pagamento de {{empresa}}' : kind === 'review' ? 'Revisar cadastro de {{empresa}}' : 'Revisar cobrança de {{empresa}}', amountThreshold: 3000, overdueDays: 1, status: 'Ativo'}; }
function wfModule(type, origin) { return origin && ['Comercial', 'Financeiro', 'Geral'].includes(origin) ? origin : ['payable', 'receivable'].includes(type) ? 'Financeiro' : 'Comercial'; }
function wfApplies(f, module) { return f.scope === 'Geral' || f.scope === module; }
function wfEvent(f, module) { return f.kind === 'review' ? 'company.saved' : f.kind === 'approval' ? module === 'Financeiro' ? 'payable.submitted' : 'proposal.submitted' : f.kind === 'distribution' ? module === 'Financeiro' ? 'receivable.overdue' : 'lead.received' : module === 'Financeiro' ? 'receivable.overdue' : 'deal.stage'; }
function wfTrigger(f) { if (f.kind === 'review') return 'Cadastro de empresa salvo'; const com = wfModels[f.kind].trigger, fin = f.kind === 'approval' ? 'Pagamento encaminhado para aprovação' : 'Título a receber vencido'; return f.scope === 'Geral' ? com + ' ou ' + fin.toLowerCase() : f.scope === 'Financeiro' ? fin : com; }
function wfRule(f, module) {
  if (!module && f.scope === 'Geral' && f.kind !== 'review') return 'Comercial: ' + wfRule(f, 'Comercial') + ' · Financeiro: ' + wfRule(f, 'Financeiro');
  module ||= f.scope;
  if (module === 'Financeiro' && f.kind === 'approval') return 'Pagamento maior que ' + money(f.amountThreshold);
  if (module === 'Financeiro' && ['task', 'distribution'].includes(f.kind)) return 'Saldo em aberto e atraso de pelo menos ' + f.overdueDays + (f.overdueDays === 1 ? ' dia' : ' dias');
  if (f.kind === 'approval') return 'Desconto maior que ' + f.threshold + '%';
  if (f.kind === 'review') return 'E-mail financeiro não preenchido';
  if (f.kind === 'distribution') return f.source === 'Todas' ? 'Todas as origens' : 'Origem: ' + f.source;
  return 'Etapa: ' + f.stage;
}
function wfOwner(f, module) { if (!module && f.scope === 'Geral' && f.kind !== 'review') return 'Comercial: ' + wfOwner(f, 'Comercial') + ' · Financeiro: ' + wfOwner(f, 'Financeiro'); module ||= f.scope; return f.kind === 'distribution' ? (module === 'Financeiro' ? f.financeMembers : f.members).join(' e ') + ' · ' + f.method.toLowerCase() : module === 'Financeiro' && f.scope === 'Geral' ? f.financeOwner : f.owner; }
function wfDays(n) { return n === 0 ? 'no mesmo dia' : 'em até ' + n + (n === 1 ? ' dia útil' : ' dias úteis'); }
function wfSummary(f, module) {
  if (!module && f.scope === 'Geral' && f.kind !== 'review') return 'Comercial: ' + wfSummary(f, 'Comercial') + ' Financeiro: ' + wfSummary(f, 'Financeiro');
  module ||= f.scope;
  if (module === 'Financeiro' && f.kind === 'approval') return `Pagamentos acima de ${money(f.amountThreshold)} aguardam a decisão de ${wfOwner(f, module)} ${wfDays(f.days)}. Após a aprovação, criar a tarefa de programação do pagamento para o responsável financeiro.`;
  if (module === 'Financeiro' && f.kind === 'distribution') return `Distribuir a cobrança dos títulos vencidos entre ${f.financeMembers.join(' e ')}, por ${f.method === 'Alternada' ? 'alternância' : 'menor carteira'}, e criar a tarefa ${wfDays(f.days)}.`;
  if (module === 'Financeiro' && f.kind === 'task') return `Ao identificar um título com saldo e atraso mínimo de ${f.overdueDays} ${f.overdueDays === 1 ? 'dia' : 'dias'}, criar uma tarefa para ${wfOwner(f, module)} ${wfDays(f.days)}.`;
  if (f.kind === 'approval') return `Quando uma proposta for encaminhada com desconto maior que ${f.threshold}%, ${f.owner} recebe a aprovação ${wfDays(f.days)}. Se aprovar, o vendedor recebe a tarefa de enviar a proposta. Se solicitar ajustes, a proposta retorna ao vendedor.`;
  if (f.kind === 'review') return `Ao salvar uma empresa sem e-mail financeiro, ${f.owner} recebe a revisão ${wfDays(f.days)}. Um cadastro incompleto pode voltar ao responsável para correção e nova conferência.`;
  if (f.kind === 'distribution') return `Ao receber um lead ${f.source === 'Todas' ? 'de qualquer origem' : 'de origem ' + f.source}, distribuir entre ${f.members.join(' e ')} por ${f.method === 'Alternada' ? 'alternância' : 'menor carteira'} e criar a tarefa de primeiro contato ${wfDays(f.days)}.`;
  return `Quando uma oportunidade entrar em ${f.stage}, criar a tarefa “${f.task}” para ${f.owner === 'Responsável do registro' ? 'o responsável do registro' : f.owner} ${wfDays(f.days)}.`;
}
function wfRecord(type, id) {
  if (type === 'proposal') return ops.proposals.find(p => p.id === id);
  if (type === 'company') return Object.values(companyData).find(c => c.id === id);
  if (type === 'deal') return deals.find(d => d.id === id);
  if (type === 'payable') return ops.payables.find(b => b.wfId === id);
  if (type === 'receivable') return bills.find(b => b.wfId === id);
  return wf.leads.find(l => l.id === id);
}
function wfRunRecord(run) {
  const record = wfRecord(run.entityType, run.entityId) || (run.entityType === 'company' ? Object.values(companyData).find(c => c.aliases?.includes(run.snapshot.name)) : null);
  if (record && run.entityType === 'lead') { const contact = ops.contacts.find(c => c.id === record.contactId); if (contact) record.company = contact.company; }
  return record;
}
function wfCompany(type, record) { return type === 'company' ? record.name : record.company; }
function wfSignature(record, type = 'proposal') { return type === 'payable' ? JSON.stringify([record.original ?? record.value, record.value, record.date, record.account, record.status, record.notes, record.document, record.category, record.center]) : JSON.stringify([record.version, record.total, record.discount, record.condition, record.valid]); }
function wfLog(run, message, actor = 'FlicSales · automático') {
  run.history.push({at: wfTime(), message, actor});
  dxAudit('Fluxo de trabalho · ' + message, run.definition.name + ' / #' + run.id);
}
function wfEligible(f, type, record, origin) {
  if (!record) return false;
  const module = wfModule(type, origin); if (!wfApplies(f, module)) return false;
  if (module === 'Financeiro' && f.kind === 'approval') return type === 'payable' && record.value > f.amountThreshold && !['Aprovado', 'Reprovado'].includes(record.approval) && !['Cancelado', 'Rascunho'].includes(record.status);
  if (module === 'Financeiro' && ['task', 'distribution'].includes(f.kind)) return type === 'receivable' && record.value > 0 && !['Cancelado', 'Rascunho'].includes(record.status) && Math.floor((new Date(DX_DAY + 'T12:00:00Z') - new Date(isoDate(record.date) + 'T12:00:00Z')) / 86400000) >= f.overdueDays && (f.kind !== 'distribution' || !record.collectionWorkflowId);
  if (f.kind === 'approval') return type === 'proposal' && record.status === 'Em aprovação' && Number(record.discount) > Number(f.threshold);
  if (f.kind === 'review') return type === 'company' && !record.email;
  if (f.kind === 'distribution') return type === 'lead' && record.received && !record.owner && (f.source === 'Todas' || f.source === record.source);
  return type === 'deal' && dxOpen(record) && record.stage === f.stage;
}
function wfTask(run, name, owner, role = 'action') {
  const record = wfRunRecord(run), company = wfCompany(run.entityType, record);
  const activity = {id: ++opSeq, name, owner, company, module: run.module, type: 'Tarefa', due: wfDate(run.definition.days), status: 'Pendente', workflowId: run.id, workflowRole: role, objective: 'Fluxo: ' + run.definition.name};
  if (run.entityType === 'deal') activity.deal = String(record.id);
  if (run.entityType === 'proposal') activity.deal = String(record.deal);
  activityRecords.push(activity); tasks.push(name); run.taskIds.push(activity.id);
  wfLog(run, 'Tarefa atribuída a ' + owner + ': ' + name);
  return activity;
}
function wfTaskText(f, type, record, module) {
  return (module === 'Financeiro' ? f.financeTask : f.task).replaceAll('{{empresa}}', wfCompany(type, record)).replaceAll('{{contato}}', record.name || 'contato');
}
function wfCloseTask(id, result) {
  const a = activityRecords.find(a => a.id === id);
  if (!a || a.status === 'Concluída') return;
  a.status = 'Concluída'; a.result = result;
  const i = tasks.indexOf(a.name); if (i >= 0) tasks.splice(i, 1);
}
function wfPickOwner(f, module = 'Comercial') {
  const members = (module === 'Financeiro' ? f.financeMembers : f.members).filter(name => wfPersonActive(name, module));
  if (!members.length) return '';
  if (f.method === 'Menor carteira') {
    const size = name => module === 'Financeiro' ? ops.collections.filter(c => c.owner === name && c.status !== 'Resolvida').length : deals.filter(d => dxOpen(d) && d.owner === name).length + wf.leads.filter(l => l.owner === name && l.status !== 'Contato realizado').length;
    return members.slice().sort((a, b) => size(a) - size(b))[0];
  }
  return members[(module === 'Financeiro' ? f.financeCursor || 0 : f.cursor || 0) % members.length];
}
function wfStart(flowId, type, id, origin) {
  const f = wf.flows.find(f => f.id === flowId), record = wfRecord(type, id);
  if (!record) { notify('O registro de entrada não está mais disponível.'); return null; }
  if (!f || f.status !== 'Ativo') { notify('Ative o fluxo para processar uma nova entrada.'); return null; }
  const previous = wf.runs.find(r => r.flowId === flowId && r.entityType === type && r.entityId === id && !['Exceção', 'Dados alterados'].includes(r.status) && (type !== 'payable' || r.signature === wfSignature(record, type)));
  if (previous) return previous;
  const running = wf.runs.find(r => r.entityType === type && r.entityId === id && r.definition.kind === f.kind && wfDecisionPending(r)); if (running) return running;
  if (!wfEligible(f, type, record, origin)) { notify('A entrada não atende à regra ou ao módulo do fluxo.'); return null; }
  const module = wfModule(type, origin);
  const run = {id: ++opSeq, flowId, module, entityType: type, entityId: id, definition: wfClone(f), snapshot: wfClone(record), signature: ['proposal', 'payable'].includes(type) ? wfSignature(record, type) : '', history: [], taskIds: [], status: ''};
  wf.runs.unshift(run); wfLog(run, 'Entrada recebida: ' + wfCompany(type, record));
  wfLog(run, 'Regra atendida em ' + module + ': ' + wfRule(f, module));
  if (f.kind === 'distribution') {
    const owner = wfPickOwner(f, module);
    if (!owner) { run.status = 'Exceção'; wfLog(run, 'Nenhum responsável ativo disponível'); return run; }
    if (type === 'receivable') {
      record.owner = owner; record.collectionWorkflowId = run.id; f.financeCursor = (f.financeCursor || 0) + 1;
      const collection = {id: ++opSeq, name: 'Cobrança · ' + opTitle(record), title: String(bills.indexOf(record)), owner, channel: 'Ligação', status: 'Em acompanhamento', next: wfDate(f.days), notes: 'Distribuída automaticamente pelo fluxo ' + f.name, workflowId: run.id};
      ops.collections.push(collection); run.collectionId = collection.id; run.assignedOwner = owner; run.status = 'Distribuído';
      wfLog(run, 'Cobrança atribuída a ' + owner); wfTask(run, wfTaskText(f, type, record, module), owner); return run;
    }
    record.owner = owner; record.status = 'Distribuído'; record.runId = run.id;
    const contact = ops.contacts.find(c => c.id === record.contactId); if (contact) contact.owner = owner;
    const company = companyData[record.company]; if (record.createdCompany && company) company.owner = owner;
    f.cursor = (f.cursor || 0) + 1; run.assignedOwner = owner; run.status = 'Distribuído';
    wfLog(run, 'Lead atribuído a ' + owner + ' por ' + (f.method === 'Alternada' ? 'alternância' : 'menor carteira'));
    wfTask(run, wfTaskText(f, type, record, module), owner);
  } else {
    const configuredOwner = f.scope === 'Geral' && module === 'Financeiro' && f.kind !== 'review' ? f.financeOwner : f.owner;
    const owner = configuredOwner === 'Responsável do registro' ? record.owner : configuredOwner;
    if (!wfPersonActive(owner, module)) { run.status = 'Exceção'; wfLog(run, 'Responsável sem acesso ativo à área: ' + (owner || 'não informado')); return run; }
    run.assignedOwner = owner;
    if (f.kind === 'approval' || f.kind === 'review') {
      run.status = f.kind === 'approval' ? 'Aguardando aprovação' : 'Aguardando revisão';
      run.currentTaskId = wfTask(run, wfTaskText(f, type, record, module), owner, 'decision').id;
      wfLog(run, 'Aguardando decisão de ' + owner);
    } else {
      run.status = 'Tarefa criada'; const activity = wfTask(run, wfTaskText(f, type, record, module), owner);
      if (type === 'deal') { record.nextAction = activity.name; record.nextDate = activity.due; }
    }
  }
  return run;
}
function wfDispatch(event, type, id, origin) {
  const record = wfRecord(type, id), handled = [];
  const module = wfModule(type, origin);
  for (const f of wf.flows.filter(f => wfApplies(f, module) && wfEvent(f, module) === event && f.status === 'Ativo')) {
    if (wfEligible(f, type, record, module)) { const run = wfStart(f.id, type, id, module); if (run) handled.push(run); }
  }
  return handled;
}
function wfReceiveLead(id, values) {
  let lead = wf.leads.find(l => l.id === id);
  if (lead?.received) { wfDispatch('lead.received', 'lead', lead.id); return lead; }
  if (!lead) { lead = {id: ++opSeq, owner: '', received: false}; wf.leads.push(lead); }
  Object.assign(lead, values || {});
  lead.received = true; lead.status = 'Sem responsável'; lead.receivedAt = wfTime();
  lead.createdCompany = !companies.includes(lead.company);
  const company = dxCompany(lead.company);
  if (lead.createdCompany) Object.assign(company, {owner: '', source: lead.source, roles: 'Prospect'});
  const contact = {id: ++opSeq, name: lead.name, company: lead.company, email: lead.email, phone: lead.phone, owner: '', role: 'Lead', channel: 'E-mail', notes: lead.need};
  ops.contacts.push(contact); lead.contactId = contact.id;
  dxAudit('Lead recebido no exemplo', lead.name + ' / ' + lead.company + ' / ' + lead.source);
  const runs = wfDispatch('lead.received', 'lead', lead.id);
  if (!runs.length) lead.lastResult = 'Nenhum fluxo ativo para esta origem. O lead aguarda distribuição.';
  return lead;
}
function wfReceiveExample(id) {
  const lead = wfReceiveLead(id); wf.tab = 'Entradas de leads'; render();
  const run = wf.runs.find(r => r.id === lead.runId);
  if (run) wfOpenRun(run.id); else wfLeadDetail(lead.id);
}
function wfDecision(id, decision, note = '', email = '') {
  const run = wf.runs.find(r => r.id === id), record = run && wfRunRecord(run);
  if (!run || !record || !['Aguardando aprovação', 'Aguardando revisão'].includes(run.status)) return false;
  if (!['approve', 'adjust', 'reject'].includes(decision) || (decision !== 'approve' && !note.trim())) { notify('Registre o motivo para devolver ou reprovar.'); return false; }
  if (run.entityType === 'proposal') {
    const latest = Math.max(...ops.proposals.filter(p => p.deal === record.deal).map(p => Number(p.version)));
    if (wfSignature(record) !== run.signature || Number(record.version) < latest) {
      run.status = 'Dados alterados'; wfCloseTask(run.currentTaskId, 'A proposta foi alterada. Revisar a versão atual.'); wfLog(run, 'Decisão interrompida: confira a versão atual da proposta'); notify('A proposta mudou. Encaminhe a versão atual para uma nova aprovação.'); return false;
    }
  }
  if (run.entityType === 'payable' && wfSignature(record, 'payable') !== run.signature) { run.status = 'Dados alterados'; wfCloseTask(run.currentTaskId, 'Título alterado. Revisar os novos dados.'); wfLog(run, 'Decisão interrompida: os dados do pagamento mudaram'); notify('O pagamento mudou. Encaminhe o título atualizado para aprovação.'); return false; }
  if (run.entityType === 'company' && decision === 'approve') {
    const value = email.trim() || record.email;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value || '')) { notify('Preencha um e-mail financeiro válido antes de concluir a revisão.'); return false; }
    record.email = value; record.reviewStatus = 'Revisado';
  }
  wfCloseTask(run.currentTaskId, note || 'Decisão registrada no fluxo.');
  wfLog(run, (decision === 'approve' ? 'Aprovado' : decision === 'adjust' ? 'Ajustes solicitados' : 'Reprovado') + (note ? ': ' + note : ''), run.assignedOwner);
  if (run.entityType === 'proposal') {
    record.status = decision === 'approve' ? 'Aprovada internamente' : decision === 'adjust' ? 'Revisão solicitada' : 'Reprovada internamente';
    run.status = decision === 'approve' ? 'Aprovado' : decision === 'adjust' ? 'Ajustes solicitados' : 'Reprovado';
    if (decision !== 'reject') wfTask(run, (decision === 'approve' ? 'Enviar proposta aprovada para ' : 'Revisar proposta de ') + record.company, record.owner || 'Lucas');
  } else if (run.entityType === 'payable') {
    record.approval = decision === 'approve' ? 'Aprovado' : decision === 'adjust' ? 'Em revisão' : 'Reprovado';
    run.status = decision === 'approve' ? 'Aprovado' : decision === 'adjust' ? 'Ajustes solicitados' : 'Reprovado';
    if (decision !== 'reject') wfTask(run, (decision === 'approve' ? 'Programar pagamento · ' : 'Revisar lançamento · ') + opTitle(record) + ' · ' + record.company, record.owner || 'Paula');
  } else if (decision === 'approve') run.status = 'Concluído';
  else if (decision === 'adjust') {
    run.status = 'Em ajustes';
    run.correctionTaskId = wfTask(run, 'Completar e-mail financeiro de ' + record.name, record.owner || 'Francine', 'correction').id;
  } else { run.status = 'Reprovado'; record.reviewStatus = 'Reprovado'; }
  return true;
}
function wfDecisionForm(id, form) {
  const v = Object.fromEntries(new FormData(form));
  if (wfDecision(id, v.decision, v.note, v.email || '')) { render(); wfOpenRun(id); notify('Decisão registrada e próximas tarefas atualizadas.'); }
}
function wfResubmit(id, form) {
  const run = wf.runs.find(r => r.id === id), record = run && wfRunRecord(run);
  if (!run || run.status !== 'Em ajustes' || !record) return;
  const value = form.elements.email.value.trim();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) { notify('Informe um e-mail válido para reenviar.'); return; }
  record.email = value; wfCloseTask(run.correctionTaskId, 'Cadastro corrigido e reenviado.');
  run.status = 'Aguardando revisão'; wfLog(run, 'Cadastro corrigido e reenviado', record.owner || 'Responsável do cadastro');
  run.currentTaskId = wfTask(run, 'Conferir correção do cadastro de ' + record.name, run.assignedOwner, 'decision').id;
  render(); wfOpenRun(id);
}
function wfDecisionPending(run) { return ['Aguardando aprovação', 'Aguardando revisão', 'Em ajustes'].includes(run.status); }
function wfTone(status) { return ['Aprovado', 'Concluído', 'Distribuído', 'Contato realizado'].includes(status) ? 'good' : ['Exceção', 'Dados alterados', 'Reprovado', 'Em ajustes'].includes(status) ? 'warn' : ''; }
function wfTimeline(run) { return `<ol class="wf-timeline">${run.history.map(h => `<li><span>${esc(h.at)} · ${esc(h.actor)}</span><p>${esc(h.message)}</p></li>`).join('')}</ol>`; }
function wfOpenRun(id) {
  const run = wf.runs.find(r => r.id === id), record = run && wfRunRecord(run);
  if (!run || !record) { notify('O registro foi alterado. Confira o cadastro principal.'); return; }
  let data = '', decision = '';
  if (run.entityType === 'proposal') {
    data = `<dl class="dx-detail-list"><dt>Proposta</dt><dd>${esc(record.name)} · versão ${record.version}</dd><dt>Preço sem desconto</dt><dd>${money(record.quantity * record.unitPrice)}</dd><dt>Desconto</dt><dd>${record.discount}% · ${money(record.quantity * record.unitPrice - record.total)}</dd><dt>Total</dt><dd><b>${money(record.total)}</b></dd><dt>Pagamento</dt><dd>${esc(record.condition)}</dd><dt>Solicitante</dt><dd>${esc(record.owner)}</dd></dl><p class="dx-note">Regra: ${esc(wfRule(run.definition))}. A aprovação interna permite prosseguir com a proposta.</p>`;
  } else if (run.entityType === 'company') data = `<dl class="dx-detail-list"><dt>Empresa</dt><dd>${esc(record.name)}</dd><dt>Responsável</dt><dd>${esc(record.owner || 'Não informado')}</dd><dt>E-mail financeiro</dt><dd>${esc(record.email || 'Não preenchido')}</dd></dl>`;
  else if (['payable', 'receivable'].includes(run.entityType)) data = `<dl class="dx-detail-list"><dt>Fornecedor / cliente</dt><dd>${esc(record.company)}</dd><dt>Descrição</dt><dd>${esc(opTitle(record))}</dd><dt>Saldo do título</dt><dd><b>${money(record.value)}</b></dd><dt>Vencimento</dt><dd>${opDate(record.date)}</dd><dt>Responsável</dt><dd>${esc(record.owner || 'Paula')}</dd></dl><div class="dx-note">${run.entityType === 'payable' ? 'A aprovação libera a programação do pagamento. O saldo e o caixa só mudam após uma baixa gerencial.' : 'A tarefa organiza o acompanhamento da cobrança. O título continua com o mesmo saldo.'}</div>`;
  else if (run.entityType === 'lead') data = `<dl class="dx-detail-list"><dt>Contato</dt><dd>${esc(record.name)}</dd><dt>Empresa</dt><dd>${esc(record.company)}</dd><dt>Origem</dt><dd>${esc(record.source)}</dd><dt>Necessidade</dt><dd>${esc(record.need)}</dd><dt>Responsável</dt><dd><b>${esc(record.owner)}</b></dd></dl><div class="dx-result">O responsável foi preenchido no contato e na tarefa de primeiro atendimento.</div>`;
  else data = `<dl class="dx-detail-list"><dt>Oportunidade</dt><dd>${esc(record.name)}</dd><dt>Empresa</dt><dd>${esc(record.company)}</dd><dt>Etapa</dt><dd>${esc(record.stage)}</dd><dt>Responsável</dt><dd>${esc(record.owner)}</dd><dt>Próxima ação</dt><dd>${esc(record.nextAction)}</dd></dl>`;
  if (['Aguardando aprovação', 'Aguardando revisão'].includes(run.status)) {
    decision = `<section class="wf-decision"><h3>Decisão de ${esc(run.assignedOwner)}</h3><form onsubmit="event.preventDefault();wfDecisionForm(${id},this)">${run.entityType === 'company' ? dxField('E-mail financeiro conferido', 'email', record.email, 'email') : ''}${dxSelect('Decisão', 'decision', [{value: 'approve', label: run.entityType === 'company' ? 'Concluir revisão' : run.entityType === 'payable' ? 'Aprovar pagamento' : 'Aprovar proposta'}, {value: 'adjust', label: 'Solicitar ajustes'}, ...(['proposal', 'payable'].includes(run.entityType) ? [{value: 'reject', label: 'Reprovar solicitação'}] : [])], 'approve')}${dxField('Parecer / motivo', 'note')}<p class="dx-hint">Para solicitar ajustes ou reprovar, informe o motivo.</p><button class="primary">Registrar decisão do exemplo</button></form></section>`;
  } else if (run.status === 'Em ajustes') decision = `<section class="wf-decision"><h3>Correção de ${esc(record.owner || 'Responsável do cadastro')}</h3><form onsubmit="event.preventDefault();wfResubmit(${id},this)">${dxField('E-mail financeiro corrigido', 'email', record.email, 'email', true)}<button class="primary">Reenviar para revisão</button></form></section>`;
  else if (run.status === 'Ajustes solicitados' && run.entityType === 'proposal') decision = `<div class="dx-note">A versão revisada permanece preservada. Crie uma nova versão e encaminhe novamente para aprovação.</div>${dxButton('Criar nova versão da proposta', 'wfNewProposalVersion', [record.id])}`;
  const links = dxButton(run.entityType === 'proposal' ? 'Abrir proposta' : run.entityType === 'company' ? 'Abrir cadastro' : run.entityType === 'lead' ? 'Abrir contato' : ['payable','receivable'].includes(run.entityType) ? 'Abrir título financeiro' : 'Abrir oportunidade', 'wfOpenSource', [id]);
  dxDrawer('Acompanhamento do fluxo', `<span class="eyebrow">${esc(run.definition.label)} · ${esc(run.module)} · SOLICITAÇÃO #${id}</span><h3 style="margin-top:16px">${esc(run.definition.name)}</h3>${dxBadge(run.status, wfTone(run.status))}${data}${decision}<h3 style="margin-top:25px">Tarefas geradas</h3>${run.taskIds.map(id => activityRecords.find(a => a.id === id)).filter(Boolean).map(a => `<div class="wf-task"><div><b>${esc(a.name)}</b><p>${esc(a.owner)} · ${opDate(a.due)} · ${esc(a.status)}</p></div>${dxButton('Abrir tarefa', 'wfOpenActivity', [a.id])}</div>`).join('')}<div class="dx-actions">${links}${dxButton('Ver atividades do módulo', 'wfActivities', [run.module])}</div><h3 style="margin-top:25px">Histórico desta execução</h3>${wfTimeline(run)}<p class="dx-hint">Regras da versão ${run.definition.version} do fluxo. Dados e decisões são desta demonstração.</p>`);
}
function wfOpenSource(id) {
  const run = wf.runs.find(r => r.id === id), record = wfRunRecord(run);
  if (run.entityType === 'proposal') { dxNav('Comercial','Propostas'); proposalPreview(record.id); }
  else if (run.entityType === 'lead') { dxNav('Comercial','Pessoas e contatos'); entityForm('Pessoas e contatos',record.contactId); }
  else if (run.entityType === 'company') { dxNav(run.module === 'Financeiro' ? 'Financeiro' : 'Comercial','Empresas e clientes'); companyDetail(record.name); }
  else if (run.entityType === 'deal') { dxNav('Comercial','Oportunidades'); detail(record.id); }
  else { const out = run.entityType === 'payable'; dxNav('Financeiro',out ? 'A pagar' : 'A receber'); titleDetail(out ? 'out' : 'in',(out ? ops.payables : bills).indexOf(record)); }
}
function wfOpenActivity(id) { const a = activityRecords.find(a => a.id === id); wfActivities(a?.module); activityForm(id); }
function wfNewProposalVersion(id) { dxNav('Comercial','Propostas'); dxNewProposalVersion(id); }
function wfActivities(module = 'Comercial') { opFilter = 'Todos'; opQuery = ''; dxNav(module === 'Geral' ? 'Comercial' : module, 'Atividades'); }
function wfSetTab(tab) { wf.tab = tab; render(); }
function wfFlowCard(f) {
  const pending = wf.runs.filter(r => r.flowId === f.id && wfDecisionPending(r)).length;
  return `<section class="panel wf-card"><div class="panelhead"><span class="eyebrow">${esc(f.label)}</span>${dxBadge(f.status, f.status === 'Ativo' ? 'good' : '')}</div><h2>${esc(f.name)}</h2><p>${dxBadge(f.scope === 'Geral' ? 'Geral · Comercial e Financeiro' : f.scope)}</p><p class="muted">${esc(f.description)}</p><div class="wf-chain"><div><small>QUANDO</small><b>${esc(wfTrigger(f))}</b></div><div><small>REGRA</small><b>${esc(wfRule(f))}</b></div><div><small>RESPONSÁVEL</small><b>${esc(wfOwner(f))}</b></div></div><p>${esc(wfSummary(f))}</p><p class="dx-hint">${pending} ${pending === 1 ? 'pendência' : 'pendências'} · versão ${f.version}</p><div class="dx-actions">${dxButton('Ver exemplo', 'wfExample', [f.id], 'primary')}${dxButton('Configurar', 'wfEdit', [f.id])}${dxButton(f.status === 'Ativo' ? 'Pausar' : 'Ativar', 'wfToggle', [f.id])}</div></section>`;
}
function wfPage() {
  const pending = wf.runs.filter(wfDecisionPending), created = activityRecords.filter(a => a.workflowId);
  let body = '';
  if (wf.tab === 'Meus fluxos') body = `<div class="wf-filter">${dxSelect('Filtrar pela aplicação', 'workflowScope', ['Todas', 'Comercial', 'Financeiro', 'Geral'], wf.filter)}</div><div class="wf-grid">${wf.flows.filter(f => wf.filter === 'Todas' || f.scope === wf.filter).map(wfFlowCard).join('') || '<p class="dx-empty">Crie o primeiro fluxo para esta aplicação.</p>'}</div>`;
  if (wf.tab === 'Pendências') body = dxPanel('Trabalho aguardando uma pessoa', pending.length ? table(['SOLICITAÇÃO', 'REGISTRO', 'RESPONSÁVEL DA ETAPA', 'SITUAÇÃO', 'AÇÃO'], pending.map(r => `<tr><td>${esc(r.definition.name)}<p class="dx-hint">${esc(r.module)} · #${r.id}</p></td><td>${esc(wfCompany(r.entityType, wfRunRecord(r) || r.snapshot))}</td><td>${esc(r.status === 'Em ajustes' ? wfRunRecord(r)?.owner : r.assignedOwner)}</td><td>${dxBadge(r.status, wfTone(r.status))}</td><td>${dxButton('Abrir solicitação', 'wfOpenRun', [r.id])}</td></tr>`)) : '<p class="dx-empty">As revisões e aprovações foram tratadas.</p>');
  if (wf.tab === 'Entradas de leads') body = dxPanel('Leads recebidos pelo site', `<p class="muted">Os três contatos abaixo representam formulários recebidos no site. Processar a entrada aciona os fluxos ativos automaticamente.</p>${table(['CONTATO / EMPRESA', 'ORIGEM', 'RESPONSÁVEL', 'SITUAÇÃO', 'AÇÃO'], wf.leads.map(l => `<tr><td><b>${esc(l.name)}</b><p>${esc(l.company)}</p></td><td>${esc(l.source)}</td><td>${esc(l.owner || 'A definir automaticamente')}</td><td>${dxBadge(l.status || 'Entrada para testar', wfTone(l.status))}</td><td>${l.owner ? dxButton('Ver distribuição', 'wfOpenRun', [l.runId]) : dxButton(l.received ? 'Tentar distribuição' : 'Processar entrada de exemplo', 'wfReceiveExample', [l.id])}</td></tr>`))}<div class="dx-actions">${dxButton('Simular novo lead', 'wfLeadForm', [], 'primary')}${dxButton('Ver pessoas e contatos', 'dxNav', ['Comercial', 'Pessoas e contatos'])}</div>`);
  if (wf.tab === 'Histórico') body = dxPanel('Execuções e resultados', wf.runs.length ? table(['EXECUÇÃO', 'REGISTRO', 'RESPONSÁVEL', 'RESULTADO', 'AÇÃO'], wf.runs.map(r => `<tr><td>${esc(r.definition.name)}<p>#${r.id} · versão ${r.definition.version}</p></td><td>${esc(wfCompany(r.entityType, wfRunRecord(r) || r.snapshot))}</td><td>${esc(r.assignedOwner || 'Não atribuído')}</td><td>${dxBadge(r.status, wfTone(r.status))}<p class="dx-hint">${esc(r.module)}</p></td><td>${dxButton('Ver histórico', 'wfOpenRun', [r.id])}</td></tr>`)) : '<p>Nenhuma entrada processada.</p>');
  return dxWrap('Fluxos de Trabalho', 'Crie fluxos para o Comercial, para o Financeiro ou gerais, aplicáveis aos dois módulos.', `<div class="wf-intro"><div><span class="eyebrow">CRIAÇÃO GUIADA</span><p>Escolha onde aplicar, selecione um modelo e indique quem assume. Um fluxo geral organiza ações nos dois módulos, com responsáveis próprios em cada área.</p></div>${dxButton('Conhecer os modelos', 'wfNew')}</div><div class="metrics">${metric('Fluxos ativos', wf.flows.filter(f => f.status === 'Ativo').length, 'Regras para novas entradas')}${metric('Pendências humanas', pending.length, 'Revisões, aprovações e correções')}${metric('Registros distribuídos', wf.leads.filter(l => l.owner).length + ops.collections.filter(c => c.workflowId).length, 'Leads e cobranças atribuídos')}${metric('Tarefas geradas', created.length, 'Disponíveis nas atividades de cada módulo')}</div><div class="dx-tabs">${['Meus fluxos', 'Pendências', 'Entradas de leads', 'Histórico'].map(t => dxButton(t, 'wfSetTab', [t], wf.tab === t ? 'active' : '')).join('')}</div>${body}`, dxButton('Novo fluxo', 'wfNew', [], 'primary'));
}
function wfNew() {
  dxDrawer('Criar fluxo de trabalho', `<p>Comece com um modelo. Os passos e responsáveis podem ser ajustados antes de ativar.</p><div class="wf-models">${Object.entries(wfModels).map(([kind, m]) => `<button type="button" class="wf-model" onclick="wfChoose('${kind}')"><span class="eyebrow">${esc(m.area)}</span><b>${esc(m.label)}</b><span>${esc(m.description)}</span><em>Usar modelo</em></button>`).join('')}</div>`);
}
function wfChoose(kind) { wf.editor = {...wfDefinition(kind), id: 0, step: 1}; wfEditor(); }
function wfEdit(id) { const f = wf.flows.find(f => f.id === id); wf.editor = {...wfClone(f), step: 1}; wfEditor(); }
function wfScopeNames(kind) {
  return kind === 'approval' ? {Comercial: 'Aprovar descontos acima de 5%', Financeiro: 'Aprovar pagamentos acima de R$ 3.000', Geral: 'Aprovar propostas e pagamentos'} : kind === 'distribution' ? {Comercial: 'Distribuir leads do site', Financeiro: 'Distribuir cobranças vencidas', Geral: 'Distribuir leads e cobranças'} : kind === 'task' ? {Comercial: 'Próximo passo na negociação', Financeiro: 'Próximo passo na cobrança', Geral: 'Próximas ações no Comercial e Financeiro'} : {Comercial: 'Revisar cadastros comerciais', Financeiro: 'Revisar cadastros financeiros', Geral: 'Revisar cadastros incompletos'};
}
function wfApplyScope(f, scope) {
  const autoName = Object.values(wfScopeNames(f.kind)).includes(f.name) || f.name === wfModels[f.kind].name;
  f.scope = scope; f.area = scope;
  if (autoName) f.name = wfScopeNames(f.kind)[scope];
  if (scope === 'Financeiro' && f.owner !== 'Responsável do registro' && !wfPersonActive(f.owner, 'Financeiro')) f.owner = f.financeOwner;
  if (scope === 'Geral' && f.kind === 'review') f.owner = 'Francine';
  f.label = f.kind === 'distribution' ? scope === 'Financeiro' ? 'Distribuição de cobranças' : scope === 'Geral' ? 'Distribuição automática' : 'Distribuição de leads' : f.kind === 'approval' ? scope === 'Financeiro' ? 'Aprovação de pagamento' : scope === 'Geral' ? 'Aprovação de propostas e pagamentos' : 'Aprovação de proposta' : wfModels[f.kind].label;
  f.description = f.kind === 'approval' ? scope === 'Financeiro' ? 'Conferir o pagamento antes de encaminhar a programação financeira.' : scope === 'Geral' ? 'Organizar aprovações de propostas e pagamentos com responsáveis por área.' : wfModels.approval.description : f.kind === 'distribution' ? scope === 'Financeiro' ? 'Distribuir cobranças pendentes e criar as tarefas de acompanhamento.' : scope === 'Geral' ? 'Distribuir leads e cobranças entre os responsáveis de cada módulo.' : wfModels.distribution.description : wfModels[f.kind].description;
}
function wfRuleControls(f, module) {
  if (f.kind === 'review') return '<div class="dx-note"><b>Revisar quando o e-mail financeiro estiver vazio.</b><p>O cadastro poderá voltar ao responsável para correção e nova conferência.</p></div>';
  if (module === 'Financeiro') return f.kind === 'approval' ? dxField('Exigir aprovação acima deste valor (R$)', 'amountThreshold', f.amountThreshold, 'number', true) : dxField('Atraso mínimo do título (dias corridos)', 'overdueDays', f.overdueDays, 'number', true);
  if (f.kind === 'approval') return dxField('Exigir aprovação acima deste desconto (%)', 'threshold', f.threshold, 'number', true);
  if (f.kind === 'distribution') return dxSelect('Origem do lead', 'source', ['Site', 'Evento', 'Indicação', 'Todas'], f.source);
  return dxSelect('Ao entrar nesta etapa', 'stage', [...new Set(funnels.flatMap(f => f.stages.map(s => s.name)))], f.stage);
}
function wfOwnerControls(f, module) {
  if (f.kind === 'distribution') return `<label>Quem participa da distribuição no ${module}</label>${wfPeople(module).map(name => `<label class="dx-check"><input type="checkbox" name="${module === 'Financeiro' ? 'financeMember' : 'member'}" value="${esc(name)}" ${(module === 'Financeiro' ? f.financeMembers : f.members).includes(name) ? 'checked' : ''}>${esc(name)}</label>`).join('')}`;
  const key = module === 'Financeiro' && f.scope === 'Geral' && f.kind !== 'review' ? 'financeOwner' : 'owner';
  return dxSelect(module === 'Geral' ? 'Responsável com acesso aos dois módulos' : 'Responsável no ' + module, key, [...(f.kind === 'task' ? ['Responsável do registro'] : []), ...wfPeople(module)], f[key], true);
}
function wfEditor() {
  const f = wf.editor; if (!f) return;
  const modules = f.scope === 'Geral' && f.kind !== 'review' ? ['Comercial', 'Financeiro'] : [f.scope];
  let fields = '';
  if (f.step === 1) fields = `${dxField('Nome do fluxo', 'name', f.name, 'text', true)}${dxSelect('Aplicação', 'scope', [{value:'Comercial',label:'Comercial'}, {value:'Financeiro',label:'Financeiro'}, {value:'Geral',label:'Geral · Comercial e Financeiro'}], f.scope, true)}<div class="dx-note"><b>${esc(f.label)}</b><p>Em Geral, o mesmo fluxo atende os dois módulos. As regras e os responsáveis de cada área são definidos nos próximos passos.</p></div>`;
  if (f.step === 2) fields = modules.map(module => `${modules.length > 1 ? '<h3 style="margin-top:24px">'+module+'</h3>' : ''}${wfRuleControls(f, module)}`).join('') + (f.kind === 'distribution' ? dxSelect('Como escolher o responsável', 'method', ['Alternada', 'Menor carteira'], f.method) : '') + '<p class="dx-hint">A regra considera somente registros da aplicação escolhida. Limites usam a condição “maior que”.</p>';
  if (f.step === 3) fields = modules.map(module => `${modules.length > 1 ? '<h3 style="margin-top:24px">'+module+'</h3>' : ''}${wfOwnerControls(f,module)}${dxField(module === 'Geral' ? 'Nome da tarefa criada' : 'Tarefa no '+module, module === 'Financeiro' ? 'financeTask' : 'task', module === 'Financeiro' ? f.financeTask : f.task, 'text', true)}`).join('') + dxField('Prazo (dias úteis)', 'days', f.days, 'number', true) + '<p class="dx-hint">Use {{empresa}} no nome da tarefa e {{contato}} para um lead. O prazo aceita de 0 a 30 dias úteis.</p>';
  if (f.step === 4) fields = `<div class="dx-result"><h3>${esc(f.name)}</h3><p>${dxBadge(f.scope === 'Geral' ? 'Geral · Comercial e Financeiro' : f.scope)}</p><p>${esc(wfSummary(f))}</p></div><dl class="dx-detail-list"><dt>Aplicação</dt><dd>${esc(f.scope)}</dd><dt>Quando</dt><dd>${esc(wfTrigger(f))}</dd><dt>Regra</dt><dd>${esc(wfRule(f))}</dd><dt>Responsável</dt><dd>${esc(wfOwner(f))}</dd></dl><p class="dx-hint">A ativação vale para as próximas entradas. Solicitações em andamento preservam as regras com que começaram. Nenhuma mensagem externa será enviada.</p>`;
  dxDrawer(f.id ? 'Configurar fluxo de trabalho' : 'Novo fluxo de trabalho', `<ol class="wf-wizard-steps">${['Aplicação', 'Regra', 'Responsáveis', 'Conferir'].map((label, i) => `<li class="${f.step === i + 1 ? 'current' : f.step > i + 1 ? 'done' : ''}">${label}</li>`).join('')}</ol><h3>${['', 'Onde este fluxo deve funcionar', 'Quando o trabalho começa', 'Quem assume e qual é a tarefa', 'Confira antes de ativar'][f.step]}</h3><form onsubmit="event.preventDefault();wfNext(this)">${fields}<div class="dx-actions">${f.step > 1 ? dxButton('Voltar', 'wfBack') : dxButton('Trocar modelo', 'wfNew')}${f.step < 4 ? '<button class="primary">Continuar</button>' : `${dxButton('Salvar rascunho', 'wfSave', ['Rascunho'])}${dxButton('Ativar fluxo', 'wfSave', ['Ativo'], 'primary')}`}</div></form>`);
  $('#drawer').querySelectorAll('input[type="number"]').forEach(input => { input.min = input.name === 'overdueDays' ? '1' : '0'; input.max = input.name === 'threshold' ? '100' : input.name === 'amountThreshold' ? '100000000' : '30'; input.step = ['threshold', 'amountThreshold'].includes(input.name) ? '0.01' : '1'; });
}
function wfNext(form) {
  const f = wf.editor, data = new FormData(form), v = Object.fromEntries(data);
  if (f.step === 1) { if (!v.name.trim() || !['Comercial','Financeiro','Geral'].includes(v.scope)) return; f.name = v.name.trim(); wfApplyScope(f, v.scope); }
  if (f.step === 2) {
    for (const key of ['threshold', 'amountThreshold', 'overdueDays']) if (v[key] !== undefined) {
      const n = Number(v[key]); if (!Number.isFinite(n) || n < (key === 'overdueDays' ? 1 : 0) || (key === 'threshold' && n > 100) || (key === 'overdueDays' && (!Number.isInteger(n) || n > 30))) { notify('Confira os limites numéricos da regra.'); return; } f[key] = n;
    }
    for (const key of ['source','method','stage']) if (v[key] !== undefined) f[key] = v[key];
  }
  if (f.step === 3) {
    const modules = f.scope === 'Geral' && f.kind !== 'review' ? ['Comercial','Financeiro'] : [f.scope];
    if (f.kind === 'distribution') {
      if (modules.includes('Comercial')) { f.members = data.getAll('member'); if (!f.members.length) { notify('Escolha quem recebe os leads no Comercial.'); return; } }
      if (modules.includes('Financeiro')) { f.financeMembers = data.getAll('financeMember'); if (!f.financeMembers.length) { notify('Escolha quem recebe as cobranças no Financeiro.'); return; } }
    }
    for (const key of ['owner','financeOwner','task','financeTask']) if (v[key] !== undefined) { if (!v[key].trim()) { notify('Preencha o responsável e o nome da tarefa.'); return; } f[key] = v[key].trim(); }
    if (!Number.isInteger(Number(v.days)) || Number(v.days) < 0 || Number(v.days) > 30) { notify('Informe um prazo inteiro de 0 a 30 dias úteis.'); return; } f.days = Number(v.days);
  }
  f.step++; wfEditor();
}
function wfBack() { wf.editor.step--; wfEditor(); }
function wfConflict(f) {
  const modules = f.scope === 'Geral' ? ['Comercial','Financeiro'] : [f.scope];
  return wf.flows.find(old => old.id !== f.id && old.status === 'Ativo' && old.kind === f.kind && modules.some(module => wfApplies(old,module) && (module === 'Financeiro' || f.kind === 'review' || f.kind === 'approval' || (f.kind === 'distribution' ? old.source === f.source || old.source === 'Todas' || f.source === 'Todas' : old.stage === f.stage))));
}
function wfSave(status) {
  const edit = wf.editor; if (!edit || edit.step !== 4) return;
  const conflict = status === 'Ativo' && wfConflict(edit);
  if (conflict) { notify('Pause “' + conflict.name + '” antes de ativar outra regra para a mesma entrada. Você pode salvar um rascunho.'); return; }
  const existing = wf.flows.find(f => f.id === edit.id), data = wfClone(edit); delete data.step;
  data.status = status; data.version = existing ? existing.version + 1 : 1;
  if (existing) Object.assign(existing, data); else { data.id = ++opSeq; wf.flows.push(data); }
  dxAudit('Fluxo de trabalho salvo', data.name + ' / versão ' + data.version + ' / ' + status);
  wf.editor = null; wf.tab = 'Meus fluxos'; closeD(); render(); notify(status === 'Ativo' ? 'Fluxo ativo para as próximas entradas do exemplo.' : 'Rascunho salvo. Configure e ative quando desejar.');
}
function wfToggle(id) {
  const f = wf.flows.find(f => f.id === id); if (!f) return;
  if (f.status !== 'Ativo') { const conflict = wfConflict(f); if (conflict) { notify('Já existe um fluxo ativo para essa entrada: ' + conflict.name); return; } }
  f.status = f.status === 'Ativo' ? 'Pausado' : 'Ativo'; dxAudit('Fluxo ' + f.status.toLowerCase(), f.name); render();
  notify(f.status === 'Pausado' ? 'Novas entradas não iniciarão este fluxo. As solicitações em andamento continuam disponíveis.' : 'Fluxo ativo para novas entradas.');
}
function wfExample(id) {
  const f = wf.flows.find(f => f.id === id);
  if (f.scope === 'Geral' && f.kind !== 'review') {
    dxDrawer('Exemplos nos dois módulos', `<h3>${esc(f.name)}</h3><p>O mesmo fluxo aplica as regras e os responsáveis definidos para cada área.</p><div class="dx-actions">${dxButton('Testar no Comercial','wfExampleModule',[id,'Comercial'],'primary')}${dxButton('Testar no Financeiro','wfExampleModule',[id,'Financeiro'],'primary')}</div>`); return;
  }
  wfExampleModule(id, f.scope === 'Geral' ? 'Comercial' : f.scope);
}
function wfExampleModule(id, module) {
  const f = wf.flows.find(f => f.id === id), existing = wf.runs.find(r => r.flowId === id && (r.module === module || f.kind === 'review'));
  if (existing) { wfOpenRun(existing.id); return; }
  if (f.kind === 'distribution' && module === 'Comercial') { wf.tab = 'Entradas de leads'; closeD(); render(); return; }
  const type = f.kind === 'review' ? 'company' : module === 'Financeiro' ? f.kind === 'approval' ? 'payable' : 'receivable' : f.kind === 'approval' ? 'proposal' : 'deal';
  const records = type === 'proposal' ? ops.proposals : type === 'company' ? Object.values(companyData) : type === 'payable' ? ops.payables : type === 'receivable' ? bills : deals;
  const record = records.find(r => wfEligible(f, type, r, module));
  dxDrawer('Testar fluxo com um registro', `<h3>${esc(f.name)}</h3><p>${dxBadge(module)}</p><p>${esc(wfSummary(f,module))}</p>${record ? `<div class="dx-result"><h3>Entrada que atende à regra</h3><p>${esc(wfCompany(type, record))} · ${esc(record.name || record.desc || '')}</p><p>${esc(wfRule(f,module))}</p></div>${dxButton('Processar entrada de exemplo', 'wfStartAndOpen', [f.id, type, record.wfId || record.id, module], 'primary')}` : '<p class="dx-warn">Nenhum registro atende à regra neste momento. Altere o cadastro ou a etapa correspondente para experimentar.</p>'}<p class="dx-hint">O botão representa a chegada do evento indicado no fluxo. As tarefas são criadas nas atividades do módulo correspondente.</p>`);
}
function wfStartAndOpen(flowId, type, id, module) { const run = wfStart(flowId, type, id, module); if (run) { render(); wfOpenRun(run.id); } }
function wfLeadForm() {
  dxDrawer('Simular recebimento de lead', `<p>Preencha os dados que chegariam pelo formulário do site. O responsável será escolhido pelo fluxo ativo.</p><form onsubmit="event.preventDefault();wfSaveLead(this)">${dxField('Nome do contato', 'name', '', 'text', true)}${dxField('Empresa', 'company', '', 'text', true)}${dxField('E-mail do contato', 'email', '', 'email', true)}${dxField('Telefone', 'phone')}${dxSelect('Origem', 'source', ['Site', 'Evento', 'Indicação'], 'Site')}${dxField('O que precisa resolver', 'need', '', 'text', true)}<div class="dx-actions"><button class="primary">Receber lead e acionar os fluxos</button></div></form>`);
}
function wfSaveLead(form) { const v = Object.fromEntries(new FormData(form)); const lead = wfReceiveLead(0, v); wf.tab = 'Entradas de leads'; render(); if (lead.runId) wfOpenRun(lead.runId); else wfLeadDetail(lead.id); }
function wfLeadDetail(id) {
  const lead = wf.leads.find(l => l.id === id);
  dxDrawer('Entrada do lead', `<h3>${esc(lead.name)} · ${esc(lead.company)}</h3><p>Origem: ${esc(lead.source)}</p><p>${esc(lead.need)}</p><div class="dx-warn">${esc(lead.lastResult || 'O lead está aguardando um responsável ativo na regra de distribuição.')}</div><div class="dx-actions">${dxButton('Tentar distribuição', 'wfReceiveExample', [id])}${dxButton('Ver fluxos', 'wfGo')}</div>`);
}
function wfGo() { wf.tab = 'Meus fluxos'; dxNav('Núcleo', 'Fluxos de Trabalho'); }

// Configurações iniciais: Comercial, Financeiro e Geral têm exemplos próprios.
for (const b of [...bills, ...ops.payables]) { b.wfId ??= ++opSeq; b.owner ||= 'Paula'; }
for (const kind of Object.keys(wfModels)) wf.flows.push({...wfDefinition(kind), id: ++opSeq});
const wfFinancialApproval = {...wfDefinition('approval'), id: ++opSeq};
wfApplyScope(wfFinancialApproval, 'Financeiro'); wfFinancialApproval.owner = 'Francine';
wf.flows.push(wfFinancialApproval);
wfStart(wf.flows.find(f => f.kind === 'approval').id, 'proposal', ops.proposals.find(p => p.status === 'Em aprovação').id);
wfStart(wf.flows.find(f => f.kind === 'review').id, 'company', companyData['Vértice Serviços'].id);
wfStart(wfFinancialApproval.id, 'payable', ops.payables.find(b => b.value === 4200).wfId);

// Eventos dos formulários existentes acionam os fluxos, sem botão adicional de execução.
const wfOldSaveEntity = saveEntity;
saveEntity = function(key, id, form) {
  wfOldSaveEntity(key, id, form);
  if (key === 'Propostas' && !$('#drawer').classList.contains('open')) { const p = id ? ops.proposals.find(p => p.id === id) : ops.proposals.at(-1); if (p) wfDispatch('proposal.submitted', 'proposal', p.id); render(); }
};
const wfOldSaveCompany = saveCompanyOps;
saveCompanyOps = function(form) { wfOldSaveCompany(form); if (!$('#drawer').classList.contains('open')) { const c = companyData[form.elements.name.value]; if (c) wfDispatch('company.saved', 'company', c.id, mod === 'Núcleo' ? 'Geral' : mod); render(); } };
const wfOldUpdateCompany = updateCompanyOps;
updateCompanyOps = function(old, form) { wfOldUpdateCompany(old, form); if (!$('#drawer').classList.contains('open')) { const c = companyData[form.elements.name.value.trim()]; wf.leads.filter(l => l.company === old).forEach(l => l.company = c?.name || l.company); if (c) wfDispatch('company.saved', 'company', c.id, mod === 'Núcleo' ? 'Geral' : mod); render(); } };
const wfOldMoveDeal = moveDeal;
moveDeal = function(id, stage) { const before = deals.find(d => d.id === id)?.stage; wfOldMoveDeal(id, stage); if (deals.find(d => d.id === id)?.stage !== before) { wfDispatch('deal.stage', 'deal', id); render(); detail(id); } };
const wfOldSaveDeal = saveFullDeal;
saveFullDeal = function(id, form) { const before = deals.find(d => d.id === id)?.stage; wfOldSaveDeal(id, form); if (!$('#drawer').classList.contains('open') && deals.find(d => d.id === id)?.stage !== before) { wfDispatch('deal.stage', 'deal', id); render(); } };
const wfOldFinishActivity = finishActivity;
finishActivity = function(id) {
  const a = activityRecords.find(a => a.id === id), run = wf.runs.find(r => r.id === a?.workflowId);
  if (run && ['decision', 'correction'].includes(a.workflowRole) && wfDecisionPending(run)) { wfOpenRun(run.id); notify('Registre a decisão ou a correção na etapa do fluxo.'); return; }
  wfOldFinishActivity(id);
  if (run && ['Tarefa criada', 'Distribuído'].includes(run.status)) { run.status = 'Concluído'; wfLog(run, 'Tarefa concluída', a.owner); const lead = wf.leads.find(l => l.runId === run.id); if (lead) lead.status = 'Contato realizado'; render(); }
};
const wfOldSaveActivity = saveActivity;
saveActivity = function(id, form) {
  const a = activityRecords.find(a => a.id === id), run = wf.runs.find(r => r.id === a?.workflowId), owner = form.elements.owner.value;
  if (run && wfDecisionPending(run) && ['decision', 'correction'].includes(a.workflowRole)) {
    if (!wfPersonActive(owner, run.module)) { notify('Escolha uma pessoa com acesso ativo à área desta etapa.'); return; }
    if (a.workflowRole === 'correction' && owner !== a.owner) { notify('Mantenha a tarefa de correção com o responsável do cadastro.'); return; }
  }
  if (a && ['Comercial','Financeiro'].includes(a.module)) mod = a.module;
  wfOldSaveActivity(id, form);
  if (!$('#drawer').classList.contains('open')) { const saved = id ? activityRecords.find(a => a.id === id) : activityRecords.at(-1); if (saved) saved.module ||= mod === 'Financeiro' ? 'Financeiro' : 'Comercial'; }
  if (run && a.workflowRole === 'decision' && !$('#drawer').classList.contains('open') && run.assignedOwner !== owner) { run.assignedOwner = owner; wfLog(run, 'Responsável da etapa alterado para ' + owner, 'Francine · demonstração'); render(); }
};

// Aprovações financeiras ficam ligadas ao título, sem registrar pagamento ou caixa.
function wfRequestPayable(index) {
  const b = ops.payables[index]; b.wfId ??= ++opSeq;
  const existing = wf.runs.find(r => r.entityType === 'payable' && r.entityId === b.wfId && wfDecisionPending(r));
  if (existing) { wfOpenRun(existing.id); return existing; }
  const runs = wfDispatch('payable.submitted', 'payable', b.wfId);
  if (runs.length) { render(); wfOpenRun(runs[0].id); return runs[0]; }
  return null;
}
const wfOldApprovePayable = approvePayable;
approvePayable = function(index) { if (!wfRequestPayable(index)) wfOldApprovePayable(index); };
const wfOldSaveTitle = saveTitle;
saveTitle = function(dir, index, form) {
  wfOldSaveTitle(dir, index, form); if ($('#drawer').classList.contains('open')) return;
  const b = index >= 0 ? (dir === 'in' ? bills : ops.payables)[index] : (dir === 'in' ? bills : ops.payables).at(-1);
  if (!b) return; b.wfId ??= ++opSeq; b.owner ||= 'Paula';
  if (dir === 'out') {
    const applicable = wf.flows.some(f => f.kind === 'approval' && f.status === 'Ativo' && wfApplies(f, 'Financeiro') && b.value > f.amountThreshold);
    const approved = wf.runs.some(r => r.entityType === 'payable' && r.entityId === b.wfId && r.status === 'Aprovado' && r.signature === wfSignature(b, 'payable'));
    if (applicable && !approved) { b.approval = 'Pendente'; wfDispatch('payable.submitted', 'payable', b.wfId); }
  } else wfDispatch('receivable.overdue', 'receivable', b.wfId);
  render();
};
const wfOldTitleDetail = titleDetail;
titleDetail = function(dir, index) {
  wfOldTitleDetail(dir, index);
  const b = (dir === 'in' ? bills : ops.payables)[index], type = dir === 'in' ? 'receivable' : 'payable', run = wf.runs.find(r => r.entityType === type && r.entityId === b.wfId);
  if (run) $('#drawer').insertAdjacentHTML('beforeend', `<div class="wf-linked"><h3>Fluxo de trabalho</h3><p>${esc(run.definition.name)} · ${esc(run.status)}</p>${dxButton('Acompanhar fluxo', 'wfOpenRun', [run.id])}</div>`);
};
const wfOldSettlementForm = settlementForm;
settlementForm = function(dir, index) { const b = ops.payables[index]; const pending = dir === 'out' && wf.runs.find(r => r.entityType === 'payable' && r.entityId === b.wfId && wfDecisionPending(r)); if (pending) { wfOpenRun(pending.id); notify('Conclua a aprovação antes de programar o pagamento.'); return; } wfOldSettlementForm(dir, index); };

// As tarefas aparecem no módulo de origem; cadastros gerais podem atender ambos.
if (!groups.Financeiro[0][1].includes('Atividades')) groups.Financeiro[0][1].splice(1, 0, 'Atividades');
menus.Financeiro = groups.Financeiro.flatMap(g => g[1]);
const wfOldProposalPreview = proposalPreview;
proposalPreview = function(id) {
  wfOldProposalPreview(id);
  const run = wf.runs.find(r => r.entityType === 'proposal' && r.entityId === id);
  if (run) {
    $('#drawer').querySelectorAll('button').forEach(button => { if (button.textContent === 'Registrar aprovação do exemplo') button.outerHTML = dxButton('Revisar fluxo de aprovação', 'wfOpenRun', [run.id], 'primary'); });
    $('#drawer').insertAdjacentHTML('beforeend', `<div class="wf-linked"><h3>Fluxo de aprovação</h3><p>${esc(run.definition.name)} · ${esc(run.status)}</p><p>Responsável pela etapa: ${esc(run.assignedOwner)}</p>${dxButton('Acompanhar solicitação', 'wfOpenRun', [run.id])}</div>`);
  }
};
const wfOldProposalStatus = dxProposalStatus;
dxProposalStatus = function(id, status) {
  if (status === 'Aprovada internamente') { const existing = wf.runs.find(r => r.entityType === 'proposal' && r.entityId === id && wfDecisionPending(r)); if (existing) { wfOpenRun(existing.id); return; } const result = wfDispatch('proposal.submitted', 'proposal', id); if (result.length) { wfOpenRun(result[0].id); return; } }
  if (status === 'Aceita' && wf.runs.some(r => r.entityType === 'proposal' && r.entityId === id && wfDecisionPending(r))) { notify('Conclua a aprovação interna antes de registrar o aceite.'); return; }
  wfOldProposalStatus(id, status);
};

dxAdminCards.splice(1, 0, ['Fluxos de Trabalho', 'Crie etapas de revisão, aprovação, distribuição e tarefas.', () => wf.flows.filter(f => f.status === 'Ativo').length + ' fluxos ativos · ' + wf.runs.filter(wfDecisionPending).length + ' pendências']);
dxSpecialPages.push('Fluxos de Trabalho'); dxHashPages['fluxos-de-trabalho'] = ['Núcleo', 'Fluxos de Trabalho'];
const wfOldGuide = dxGuide;
dxGuide = function() { return wfOldGuide() + dxPanel('Criar um fluxo de trabalho', '<p>Revise o desconto de 10% da Vértice, devolva um cadastro incompleto ou processe três leads para acompanhar a distribuição entre Marina e Lucas.</p>' + dxButton('Explorar fluxos de trabalho', 'wfGo', [], 'primary')); };
const wfOldRender = render;
render = function() {
  wfOldRender();
  if (page === 'Fluxos de Trabalho') {
    $('#main').innerHTML = `<div class="dx-demo-band"><span><b>DEMONSTRAÇÃO INTERATIVA</b> · Dados fictícios · Referência em 07/11/2026 · Alterações até recarregar</span><div class="row">${dxButton('Exemplos de uso', 'dxNav', ['Núcleo', 'Exemplos de uso'])}${dxButton('Restaurar exemplos', 'dxResetConfirm')}</div></div>` + wfPage();
    const filter = $('#main select[name="workflowScope"]'); if (filter) filter.addEventListener('change', e => { wf.filter = e.target.value; render(); });
  }
  if (mod === 'Núcleo') {
    const admin = [...$('#nav').querySelectorAll('button')].find(el => el.textContent.trim() === 'Administração');
    if (admin) admin.insertAdjacentHTML('afterend', `<button class="dx-subnav ${page === 'Fluxos de Trabalho' ? 'active' : ''}" onclick="go('Fluxos de Trabalho')">Fluxos de Trabalho</button>`);
  }
};
const wfOldGo = go;
go = function(destination) { wfOldGo(destination); if (destination === 'Fluxos de Trabalho') history.replaceState(null, '', '#fluxos-de-trabalho'); };
if (location.hash === '#fluxos-de-trabalho') { mod = 'Núcleo'; page = 'Fluxos de Trabalho'; }
render();
