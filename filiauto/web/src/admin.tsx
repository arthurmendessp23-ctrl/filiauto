import {useEffect, useState} from 'react'
import type {FormEvent} from 'react'
import {api, errorMessage, money} from './api'
import {SupportPanel} from './support'
import {BillingAdmin} from './billing'
import {CockpitAdmin} from './setup'
import {CommercialAdmin} from './commercial'
import {Icon} from './ui'
import {AffiliateProfile} from './welcome'
import {OperationalLogs} from './operational_logs'
import {OfferLab} from './offer_lab'

type Plan = {id: string; name: string; monthly_cents: number | null; annual_cents: number | null; benefits: string[];
  description?:string;access_type?:string;
  features: Record<string, boolean>; limits: Record<string, number>; trial_days: number; active: boolean; version?: number}
type Client = {id: string; displayName: string; status: string; planId?: string; features?: Record<string, boolean>;
  limits?: Record<string, number>; trialEndsAt?: string; overrideEndsAt?: string}
const featureLabels: Record<string, string> = {offers: 'Ofertas', arts: 'Estúdio', integrations: 'Integrações', team: 'Equipe',ai:'IA opcional',scout:'Garimpo',destinations:'Destinos e nichos',distribution:'Fila de teste',private_bot:'Atendimento privado de teste',automations:'Automações de teste',calendar:'Calendário',templates:'Modelos de arte e mensagem'}
const limitLabels: Record<string, string> = {drafts: 'Rascunhos', members: 'Membros', arts_per_day: 'Artes por dia',ai_requests_day:'Tentativas de IA por dia',ai_tokens_day:'Reserva de tokens IA por dia',storage_mb:'Armazenamento em MiB',distribution_requests_day:'Tarefas de distribuição por dia',automations:'Rotinas de automação',automation_runs_day:'Rodadas de automação por dia',calendar_reminders_day:'Lembretes assistidos por dia',templates:'Modelos salvos por biblioteca',channel_connections:'Conexões de teste',private_contacts:'Remetentes autorizados',private_requests_day:'Pedidos privados por dia',private_events_day:'Eventos privados por dia',destinations:'Destinos',scout_profiles:'Perfis de garimpo',scout_requests_day:'Consultas de garimpo por dia'}
const newPlan = (): Plan => ({id: '', name: '', monthly_cents: null, annual_cents: null, benefits: [], features: {}, limits: {}, trial_days: 0, active: true})
Object.assign(featureLabels,{imports:'Importações CSV',reports:'Relatórios de resultados'})
Object.assign(featureLabels,{notifications:'Notificações internas',support:'Ajuda e chamados'})
Object.assign(limitLabels,{imports:'Arquivos de importação retidos',import_rows:'Linhas por arquivo CSV (máximo técnico 50.000)'})
Object.assign(limitLabels,{support_tickets_day:'Novos chamados por dia'})
Object.assign(featureLabels,{scout_automatic:'Garimpo automático',custom_messages:'Mensagens personalizadas por grupo',reports_advanced:'Resultados Pro'});
Object.assign(featureLabels,{migration:'Migração de teste',onboarding:'Primeiros passos'})
Object.assign(limitLabels,{migration_items:'Registros por pacote de migração (máximo técnico 500)'})
Object.assign(limitLabels,{arts_per_month:'Solicitações de arte por mês UTC'})

function PolicyFields({features, limits, change}: {features: Record<string, boolean>; limits: Record<string, number>;
  change: (features: Record<string, boolean>, limits: Record<string, number>) => void}) {
  return <><div className="form-grid">{Object.entries(featureLabels).map(([key, label]) =>
    <label key={key}>{label}<select value={key in features ? String(features[key]) : ''} onChange={e => {
      const next = {...features}; if (!e.target.value) delete next[key]; else next[key] = e.target.value === 'true'; change(next, limits)
    }}><option value="">Herdar padrão</option><option value="true">Habilitar</option><option value="false">Desabilitar</option></select></label>)}</div>
    <div className="form-grid">{Object.entries(limitLabels).map(([key, label]) =>
      <label key={key}>{label}<input type="number" min={1} max={100000} value={limits[key] ?? ''} placeholder="Herdar limite"
        onChange={e => {const next = {...limits}; if (!e.target.value) delete next[key]; else next[key] = Number(e.target.value); change(features, next)}}/></label>)}</div></>
}

export function Admin() {
  const [clients, setClients] = useState<Client[]>([])
  const [plans, setPlans] = useState<Plan[]>([])
  const [selected, setSelected] = useState<Client | null>(null)
  const [plan, setPlan] = useState<Plan>(newPlan)
  const [tab, setTab] = useState<'overview' | 'clients' | 'plans' | 'audit' | 'support' | 'billing'|'commercial'|'affiliate-profile'|'offer-lab'>('overview')
  const [audit, setAudit] = useState<{action: string; target: string; reason: string; at: string}[]>([])
  const [trial, setTrial] = useState<number | ''>('')
  const [overrideDays, setOverrideDays] = useState<number | ''>('')
  const [newName, setNewName] = useState('')
  const [newEmail, setNewEmail] = useState('')
  const [newInvite, setNewInvite] = useState('')
  const [reason, setReason] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [logsOpen,setLogsOpen]=useState(false)
  const [clientQuery,setClientQuery]=useState(''),[clientStatus,setClientStatus]=useState(''),[clientOrder,setClientOrder]=useState('name'),[clientPage,setClientPage]=useState(1)
  const filteredClients=clients.filter(c=>c.displayName.toLocaleLowerCase().includes(clientQuery.toLocaleLowerCase())&&(!clientStatus||c.status===clientStatus)).sort((a,b)=>clientOrder==='name'?a.displayName.localeCompare(b.displayName):a.status.localeCompare(b.status))
  async function load() {
    const [c, p, a] = await Promise.all([api<Client[]>('/platform/clients'), api<Plan[]>('/platform/plans'), api<typeof audit>('/platform/audit')])
    setClients(c); setPlans(p); setAudit(a)
  }
  useEffect(() => {load().catch(e => setNotice(errorMessage(e)))}, [])
  async function saveClient(event: FormEvent) {
    event.preventDefault(); if (!selected) return; setBusy(true); setNotice('')
    try {
      await api('/platform/clients/' + selected.id, 'PATCH', {
        status: selected.status, plan_id: selected.planId || null, features: selected.features || {},
        limits: selected.limits || {}, trial_days: trial === '' ? null : trial, override_days: overrideDays === '' ? null : overrideDays, reason,
      })
      await load(); setNotice('Configurações do cliente atualizadas.'); setSelected(null); setReason('')
    } catch (e) {setNotice(errorMessage(e))} finally {setBusy(false)}
  }
  async function savePlan(event: FormEvent) {
    event.preventDefault(); setBusy(true)
    const id = plan.id
    const value = {access_type:plan.access_type||'paid',name: plan.name, description:plan.description||'',monthly_cents: plan.monthly_cents, annual_cents: plan.annual_cents,
      benefits: plan.benefits, features: plan.features, limits: plan.limits, trial_days: plan.trial_days, active: plan.active}
    try {
      await api('/platform/plans' + (id ? '/' + id : ''), id ? 'PUT' : 'POST', value)
      await load(); setPlan(newPlan()); setNotice('Plano salvo com nova versão.')
    } catch (e) {setNotice(errorMessage(e))} finally {setBusy(false)}
  }
  return <div className="admin">
    <div className="tabs" role="tablist" aria-label="Administração">
      {(['overview','clients', 'plans', 'billing','audit','support','commercial','affiliate-profile','offer-lab'] as const).map(key => <button role="tab" aria-selected={tab === key} key={key}
        onClick={() => setTab(key)}>{key==='offer-lab'?'Laboratório de IA':key==='affiliate-profile'?'Perfil dos afiliados':key==='commercial'?'Configurações comerciais':key==='overview'?'Saúde e visão da plataforma':key === 'clients' ? 'Clientes' : key === 'plans' ? 'Planos e benefícios' : key==='support'?'Atendimento':key==='billing'?'Assinaturas e financeiro':'Auditoria'}</button>)}
    </div>
    {notice && <p role="status" className="feedback">{notice}</p>}
    {tab==='support'&&<SupportPanel admin/>}
    {tab==='billing'&&<BillingAdmin/>}
    {tab==='overview'&&<><CockpitAdmin/><button type="button" className="secondary" aria-expanded={logsOpen} onClick={()=>setLogsOpen(!logsOpen)}>{logsOpen?'Ocultar logs operacionais':'Ver logs operacionais'}</button>{logsOpen&&<OperationalLogs root="/platform" admin/>}</>}
    {tab==='commercial'&&<CommercialAdmin/>}
    {tab==='affiliate-profile'&&<AffiliateProfile/>}
    {tab==='offer-lab'&&<OfferLab/>}
    {tab === 'clients' && <div className="split-view"><section className="panel">
      <div className="section-heading"><h2>Operações cadastradas</h2><span>{clients.length} {clients.length === 1 ? 'cliente' : 'clientes'}</span></div>
      <div className="form-grid"><label>Buscar operação<input type="search" value={clientQuery} onChange={e=>{setClientQuery(e.target.value);setClientPage(1)}}/></label><label>Status<select value={clientStatus} onChange={e=>{setClientStatus(e.target.value);setClientPage(1)}}><option value="">Todos</option><option value="active">Ativos</option><option value="suspended">Suspensos</option></select></label><label>Ordenar<select value={clientOrder} onChange={e=>setClientOrder(e.target.value)}><option value="name">Nome</option><option value="status">Status</option></select></label></div>
      <p className="hint">{filteredClients.length} operações no lote administrativo carregado (máximo atual: 200). Busca e ordenação deste lote.</p>
      <div className="row-list">{filteredClients.slice((clientPage-1)*15,clientPage*15).map(item => <button className="list-row" disabled={busy} key={item.id} onClick={() => {
        setSelected(item); setReason(''); setOverrideDays(''); setTrial('')
      }}><span><strong>{item.displayName}</strong><small>{item.planId ? plans.find(p => p.id === item.planId)?.name || 'Plano vinculado' : 'Sem plano comercial'}</small></span>
        <span className={'tag ' + (item.status === 'active' ? 'good' : '')}>{item.status === 'active' ? 'Ativo' : 'Suspenso'}</span></button>)}</div>
      <div className="pagination"><button className="secondary" disabled={clientPage===1} onClick={()=>setClientPage(clientPage-1)}>Anterior</button><span>Página {clientPage} / {Math.max(1,Math.ceil(filteredClients.length/15))}</span><button className="secondary" disabled={clientPage*15>=filteredClients.length} onClick={()=>setClientPage(clientPage+1)}>Próxima</button></div>
      <details className="section-divider"><summary>Criar cliente por convite</summary><form onSubmit={async event => {
        event.preventDefault()
        try {const result = await api<{url: string}>('/platform/clients', 'POST', {name: newName, email: newEmail}); setNewInvite(location.origin + result.url); await load()}
        catch (e) {setNotice(errorMessage(e))}
      }}><label>Nome da operação<input required value={newName} onChange={e => setNewName(e.target.value)}/></label>
        <label>E-mail do proprietário<input type="email" required value={newEmail} onChange={e => setNewEmail(e.target.value)}/></label>
        <button className="secondary">Criar cliente e convite</button></form>
        {newInvite && <label>Link do proprietário<input readOnly value={newInvite}/></label>}</details>
    </section>{selected ? <section className="panel"><h2>{selected.displayName}</h2><ClientMetadata key={selected.id} tid={selected.id}/><form onSubmit={saveClient}>
      <label>Estado da conta<select value={selected.status} onChange={e => setSelected({...selected, status: e.target.value})}>
        <option value="active">Ativa</option><option value="suspended">Suspensa</option></select></label>
      <label>Plano<select value={selected.planId || ''} onChange={e => setSelected({...selected, planId: e.target.value})}>
        <option value="">Sem plano comercial</option>{plans.map(p => <option key={p.id} value={p.id} disabled={!p.active && p.id !== selected.planId}>{p.name}{!p.active ? ' · indisponível' : ''}</option>)}</select></label>
      <p className="hint">Teste atual: {selected.trialEndsAt ? new Date(selected.trialEndsAt).toLocaleString('pt-BR') : 'sem prazo'}. Exceções: {selected.overrideEndsAt ? new Date(selected.overrideEndsAt).toLocaleString('pt-BR') : 'até revogar'}.</p>
      <label>Alterar teste em dias, zero remove o prazo<input type="number" min={0} max={365} placeholder="Manter prazo atual" value={trial} onChange={e => setTrial(e.target.value === '' ? '' : Number(e.target.value))}/></label>
      <h3>Exceções deste cliente</h3><PolicyFields features={selected.features || {}} limits={selected.limits || {}}
        change={(features, limits) => setSelected({...selected, features, limits})}/>
      <label>Alterar validade das exceções em dias, zero mantém até revogar<input type="number" min={0} max={365} placeholder="Manter prazo atual" value={overrideDays} onChange={e => setOverrideDays(e.target.value === '' ? '' : Number(e.target.value))}/></label>
      <label>Motivo da alteração<input required minLength={3} value={reason} onChange={e => setReason(e.target.value)}/></label>
      <button className="primary" disabled={busy}>Salvar cliente</button>
      <button type="button" className="secondary" disabled={busy || reason.length < 3} onClick={async () => {
        try {await api('/platform/clients/' + selected.id + '/revoke', 'POST', {reason}); setNotice('Sessões revogadas.')}
        catch (e) {setNotice(errorMessage(e))}
      }}>Encerrar sessões dos membros</button>
    </form></section> : <aside className="muted aside-note">Selecione uma operação para ajustar o acesso, o plano e as permissões.</aside>}</div>}
    {tab === 'plans' && <div className="split-view"><section className="panel"><div className="section-heading"><h2>Catálogo de planos</h2>
      <button className="secondary" onClick={() => setPlan(newPlan())}>Novo plano</button></div>
      {!plans.length && <p className="empty">Crie um plano com os benefícios que deseja oferecer. Os valores são definidos por você.</p>}
      {plans.map(item => <button className="list-row" key={item.id} onClick={() => setPlan(item)}>
        <span><strong>{item.name}</strong><small>{item.monthly_cents == null ? 'Preço a definir' : money(item.monthly_cents) + ' / mês'}</small></span>
        <span className="tag">v{item.version}</span></button>)}</section>
      <section className="panel"><h2>{plan.id ? 'Editar plano' : 'Novo plano'}</h2><form onSubmit={savePlan}>
        {plan.id&&<div className="row-actions"><button type="button" className="secondary" onClick={()=>setPlan({...plan,id:'',name:plan.name+' · cópia',version:undefined})}><Icon name="offers" size={16}/> Duplicar como novo plano</button><a href="/?preview=plans#planos" target="_blank" rel="noreferrer">Conferir landing</a></div>}
        <label>Nome do plano<input required value={plan.name} onChange={e => setPlan({...plan, name: e.target.value})}/></label>
        <label>Tipo de acesso<select value={plan.access_type||'paid'} onChange={e=>setPlan({...plan,access_type:e.target.value})}><option value="paid">Assinatura / teste</option><option value="free">Gratuito permanente</option></select></label><label>Descrição pública<input maxLength={240} value={plan.description||''} onChange={e=>setPlan({...plan,description:e.target.value})}/></label>
        <div className="form-grid">{(['monthly_cents', 'annual_cents'] as const).map(key => <label key={key}>
          {key === 'monthly_cents' ? 'Preço mensal (R$)' : 'Preço anual (R$)'}
          <input type="number" min={0} step="0.01" value={plan[key] == null ? '' : plan[key] / 100} onChange={e => setPlan({...plan, [key]: e.target.value === '' ? null : Math.round(Number(e.target.value) * 100)})}/></label>)}</div>
        <label>Benefícios, um por linha<textarea value={plan.benefits.join('\n')} onChange={e => setPlan({...plan, benefits: e.target.value.split('\n').filter(Boolean)})}/></label>
        <label>Dias de teste sugeridos<input type="number" min={0} max={365} value={plan.trial_days} onChange={e => setPlan({...plan, trial_days: Number(e.target.value)})}/></label>
        <label className="check"><input type="checkbox" checked={plan.active} onChange={e => setPlan({...plan, active: e.target.checked})}/>Plano disponível</label>
        <details><summary>Personalizar recursos e cotas</summary><PolicyFields features={plan.features} limits={plan.limits} change={(features, limits) => setPlan({...plan, features, limits})}/></details>
        <p className="hint">{plan.id ? `${clients.filter(client => client.planId === plan.id).length} operações vinculadas receberão os novos limites e funcionalidades, preservando exceções individuais.` : 'Este plano poderá ser vinculado a clientes depois de salvo.'} Os preços ficam cadastrados; nenhuma cobrança será feita.</p>
        <button className="primary" disabled={busy}>Salvar plano</button></form>
        <aside className="plan-editor-preview" aria-label="Prévia do plano em edição"><p className="eyebrow">PRÉVIA LOCAL · NÃO PUBLICADA</p><h3>{plan.name||'Nome do plano'}</h3><p>{plan.description||'A descrição comercial aparecerá aqui.'}</p><div className="form-grid"><div><strong>{plan.monthly_cents==null?'A definir':money(plan.monthly_cents)}</strong><small>por mês no sandbox</small></div><div><strong>{plan.annual_cents==null?'A definir':money(plan.annual_cents)}</strong><small>total anual no sandbox</small></div></div><p>{plan.trial_days?`${plan.trial_days} dias de teste configurados`:'Sem período de teste'}</p><ul>{plan.benefits.map((benefit,i)=><li key={i}>{benefit}</li>)}</ul><details><summary>Limites configurados</summary><dl>{Object.entries(plan.limits).map(([key,value])=><div key={key}><dt>{limitLabels[key]||key}</dt><dd>{value.toLocaleString('pt-BR')}</dd></div>)}</dl></details><p className="hint">{plan.active?'Plano disponível para seleção após salvar. A publicação na landing é escolhida em Configurações comerciais.':'Plano indisponível. As assinaturas anteriores conservam seus snapshots financeiros.'} Salvar esta edição não realiza cobranças.</p></aside>
        </section></div>}
    {tab === 'audit' && <section className="panel"><h2>Alterações administrativas</h2>
      {audit.map((item, index) => <div className="list-row" key={index}><span><strong>{item.action}</strong><small>{item.reason || item.target}</small></span>
        <time>{new Date(item.at).toLocaleString('pt-BR')}</time></div>)}</section>}
  </div>
}

function ClientMetadata({tid}:{tid:string}){
  type Details={created_at:string|null;owner:{name:string|null;email:string|null}|null;usage:Record<string,number>;limits:Record<string,number>;connections:{provider:string;configured:boolean;status:string}[];last_activity:string|null;admin_history:{action:string;at:string;reason:string}[];notice:string}
  const [details,setDetails]=useState<Details|null>(null),[error,setError]=useState(''),[version,setVersion]=useState(0)
  useEffect(()=>{let active=true;setError('');api<Details>('/platform/clients/'+tid+'/details').then(d=>{if(active)setDetails(d)}).catch(e=>{if(active)setError(errorMessage(e))});return()=>{active=false}},[tid,version])
  return <details className="section-divider"><summary>Dados do cliente, consumo e histórico</summary><button className="text-button" onClick={()=>setVersion(v=>v+1)}>Atualizar dados administrativos</button>{error&&<p className="error" role="alert">{error}</p>}{details?<><dl><dt>Nome pessoal do proprietário</dt><dd>{details.owner?.name||'Não registrado'}</dd><dt>E-mail registrado</dt><dd>{details.owner?.email||'Indisponível neste cadastro'}</dd><dt>Criação da operação</dt><dd>{details.created_at?new Date(details.created_at).toLocaleString('pt-BR'):'Não registrada'}</dd><dt>Último evento da operação</dt><dd>{details.last_activity?new Date(details.last_activity).toLocaleString('pt-BR'):'Nenhum evento registrado'}</dd></dl><div className="result-table"><table><thead><tr><th>Uso atual</th><th>Consumo</th><th>Limite efetivo</th></tr></thead><tbody>{[['drafts','Rascunhos','drafts'],['members','Membros ativos','members'],['destinations','Destinos não arquivados','destinations'],['arts_month','Artes no mês UTC','arts_per_month'],['storage','Armazenamento (MiB)','storage_mb']].map(([key,label,quota])=><tr key={key}><td>{label}</td><td>{key==='storage'?(details.usage[key]/1048576).toLocaleString('pt-BR',{maximumFractionDigits:2}):details.usage[key]}</td><td>{details.limits[quota]?.toLocaleString('pt-BR')??'Padrão técnico'}</td></tr>)}</tbody></table></div><h3>Integrações cadastradas</h3><ul>{details.connections.map(c=><li key={c.provider}>{c.provider}: {c.configured?(c.status==='verified'?'Última consulta concluída':'Configuração salva · validação pendente'):'Não configurada'}</li>)}</ul><h3>Últimas alterações administrativas</h3>{details.admin_history.length?details.admin_history.map((entry,i)=><div className="list-row" key={i}><span>{entry.reason||entry.action}</span><time>{new Date(entry.at).toLocaleString('pt-BR')}</time></div>):<p className="hint">Nenhuma alteração administrativa registrada.</p>}<p className="hint">{details.notice}</p></>:!error&&<p role="status">Consultando metadados…</p>}</details>
}
