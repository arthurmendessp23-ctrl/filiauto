import {AICenter} from './ai_center'
import {SettingsSimple} from './settings_simple'
import {Dashboard2} from './dashboard_simple'
import {Brand,PageHeading} from './ui'
import {useEffect, useState, useRef, lazy, Suspense} from 'react'

import {Access} from './access'
import {Admin} from './admin'
import {Security, type PlatformStatus} from './security'
import {Composer} from './operational'
import {api, ApiError, errorMessage, money, type Account, type Offer} from './api'
import {Library} from './presentation'
import {ScoutPanel} from './scout_simple'
import {GroupsSimple} from './groups_simple'
import {StudioSimple} from './studio_simple'
import {OffersOperating} from './offers_operating'
import {AutomationsCenter} from './automations_center'
import {PreviousPending} from './previous_pending'
import {PrivateBotPanel} from './private_bot'
const ResultsPanel=lazy(()=>import('./results').then(m=>({default:m.ResultsPanel})))
import {ResultsSimple} from './results_simple'
import {SupportContact} from './support_contact'
import {TutorialLibrary} from './tutorials'
import {BillingPanel2 as BillingPanel} from './billing2'
import {Welcome,type WelcomeState} from './welcome'

import {NavigationAreas,ContextTabs,ProfileMenu,areasFor} from './navigation'
import './style.css'
import './visual.css'
import './commercial.css'
import './v2.css'
import './sidebar-reference.css'
import './operating2.css'

const sections: Record<string, string> = {
  favorites:'Favoritos',import_products:'Importação de produtos',studio:'Criar arte',preferences:'Preferências',
  migration:'Migração de teste',
  billing:'Minha assinatura',
  support:'Ajuda e suporte',notifications:'Notificações',
  results:'Resultados',
  ai: 'Inteligência artificial', home: 'Visão geral', offers: 'Ofertas manuais', composer: 'Nova oferta', integrations: 'Integrações',
  brand: 'Minha marca', team: 'Minha equipe', security: 'Segurança', admin: 'Administração',
  storage:'Arquivos e limites',scout:'Garimpo',destinations:'Meus grupos',distribution:'Fila de publicação',private_bot:'Atendimento privado e whitelist',automations:'Automações',calendar:'Calendário',templates:'Modelos de arte e mensagem',
}
const sectionHeadings:Record<string,[string,string]>={
 home:['home','Veja o desempenho e a atividade da sua operação.'],
 offers:['offers','Prepare e organize suas publicações.'],
 scout:['scout','Encontre oportunidades para seus grupos.'],
 automations:['automations','Seus grupos funcionando do seu jeito.'],
 studio:['studio','Transforme produtos em artes que chamam atenção.'],
 results:['results','Entenda o desempenho das suas divulgações.'],
 destinations:['destinations','Gerencie seus destinos e as regras de publicação.'],
 distribution:['automations','Confira a ordem e a previsão das próximas ofertas.'],
 integrations:['integrations','Gerencie as contas conectadas à sua operação.'],
 brand:['settings','Ajuste a marca, o modelo de mensagem e a segurança.'],
 security:['lock','Gerencie o acesso e as sessões da sua conta.'],
 support:['help','Aprenda a usar o Filiauto e encontre suporte.'],
}
function currentSection(){
  const params=new URLSearchParams(location.search)
  const area=params.get('area')
  if(area==='brand'&&params.get('panel')==='ai')return 'ai'
  return area||(location.pathname.startsWith('/conta')?'billing':'home')
}

export default function Application() {
  const demo = location.pathname === '/demo'
  const [account, setAccount] = useState<Account | null>(null)
  const [loading, setLoading] = useState(!demo)
  const [error, setError] = useState('')
  const [section, setSection] = useState(currentSection)
  const [financialAccess,setFinancialAccess]=useState<boolean|null>(null)
  const [checkedAcquisition,setCheckedAcquisition]=useState('')
  const [selected, setSelected] = useState('')
  const [editing, setEditing] = useState<Offer | null>(null)
  const [offers, setOffers] = useState<Offer[]>([])
  const [history, setHistory] = useState<{action: string; at: string}[]>([])
  const [platform, setPlatform] = useState<PlatformStatus>({owner: false, mfa_required: true, bootstrap_available: false})
  const [collapsed, setCollapsed] = useState(localStorage.getItem('filiauto-nav') === 'collapsed')
  const [menuOpen, setMenuOpen] = useState(false)
  const mobileDialog = useRef<HTMLDialogElement>(null)
  useEffect(()=>{const dialog=mobileDialog.current;if(!dialog)return;if(menuOpen&&!dialog.open)dialog.showModal();else if(!menuOpen&&dialog.open)dialog.close()},[menuOpen])
  const [quickLink, setQuickLink] = useState(new URLSearchParams(location.search).get('link')||'')
  const [focusResource,setFocusResource]=useState({module:'',id:''})
  const [totals, setTotals] = useState({all_total: 0, favorite_total: 0, tenant_id: ''})
  const [dataBusy, setDataBusy] = useState(false)
  const [policy, setPolicy] = useState<Record<string, boolean> | null>(null)
  const [welcome,setWelcome]=useState<{root:string;value:WelcomeState|null}|null>(null)
  const [editWelcome,setEditWelcome]=useState(false)
  const workspace = account?.workspaces.find(row => row.tenant_id === selected) ?? account?.workspaces[0]
  const root = '/workspaces/' + workspace?.tenant_id
  const activeWorkspace = useRef(root)
  activeWorkspace.current = root
  const canWrite = workspace?.role !== 'reader' && policy?.offers === true
  const welcomeState=welcome?.root===root?welcome.value:null
  const welcomeAnswers=welcomeState?.answers
  const suggestedNiche=welcomeAnswers?.primary==='Outros'?'':welcomeAnswers?.primary||''
  useEffect(()=>{const back=()=>setSection(currentSection());addEventListener('popstate',back);return()=>removeEventListener('popstate',back)},[])

  async function refresh() {
    const user = await api<Account>('/me')
    setAccount(user)
    setPlatform(await api('/platform/status'))
  }
  async function refreshOffers() {
    if (!workspace) return
    setDataBusy(true)
    try {
      const [items, events] = await Promise.all([api<Offer[]>(root + '/offers?size=4'), api<typeof history>(root + '/history')])
      if (activeWorkspace.current !== root) return
      setOffers(items); setHistory(events)
      const summary = await api<{all_total:number; favorite_total:number}>(root + '/library?size=1')
      if (activeWorkspace.current === root) setTotals({...summary, tenant_id: workspace.tenant_id})
    } catch (e) {if(activeWorkspace.current === root){setError(errorMessage(e)); setOffers([])}} finally {if(activeWorkspace.current === root)setDataBusy(false)}
  }
  useEffect(() => {
    if (demo) return
    refresh().catch(e => {if (!(e instanceof ApiError) || e.status !== 401) setError(errorMessage(e))}).finally(() => setLoading(false))
  }, [demo])
  useEffect(() => {
    setOffers([]); setHistory([]); setPolicy(null)
    if (!workspace) return
    let active = true
    const loadPolicy = () => api<{features: Record<string, boolean>}>(root + '/policy')
      .then(value => {if (active) setPolicy(value.features)}).catch(() => {if (active) setPolicy({})})
    api<{features:Record<string,boolean>}>(root+'/policy').then(p=>{if(active){setPolicy(p.features);if(p.features.offers)refreshOffers()}}).catch(()=>{if(active)setPolicy({})})
    const timer = window.setInterval(loadPolicy, 30000)
    return () => {active = false; clearInterval(timer)}
  }, [workspace?.tenant_id])
  useEffect(()=>{if(!workspace||workspace.role!=='owner'){setFinancialAccess(null);return}let active=true;api<{financial_access:boolean;selection:{plan_id:string|null;interval:string}|null}>(root+'/acquisition').then(r=>{if(!active)return;setFinancialAccess(r.financial_access);if(r.selection?.plan_id){sessionStorage.setItem('filiauto-plan',r.selection.plan_id);sessionStorage.setItem('filiauto-period',r.selection.interval)}if(!r.financial_access&&section==='home'&&!new URLSearchParams(location.search).has('invite'))setSection('billing')}).catch(()=>{if(active)setFinancialAccess(null)}).finally(()=>{if(active)setCheckedAcquisition(root)});return()=>{active=false}},[root,section,workspace?.role])
  useEffect(() => {window.scrollTo(0, 0)}, [section, workspace?.tenant_id])
  useEffect(()=>{
    if(location.pathname!=='/app'||workspace?.role!=='owner')return
    let active=true
    api<WelcomeState>(root+'/welcome').then(value=>{if(active)setWelcome({root,value})}).catch(()=>{if(active)setWelcome({root,value:null})})
    return()=>{active=false}
  },[root,workspace?.role])
  async function logout() {
    try {await api('/auth/logout', 'POST', {}); setAccount(null); setOffers([]); setWelcome(null); setEditWelcome(false); setCheckedAcquisition(''); setSection('home')}
    catch (e) {setError(errorMessage(e))}
  }
  const navigate = (key: string) => {
    if(key==='admin'){location.assign('/admin');return}
    const url=new URL(location.href);url.searchParams.set('area',key)
    if(url.searchParams.get('panel')==='ai')url.searchParams.delete('panel')
    if(key==='automations'){url.searchParams.delete('group');url.searchParams.delete('view')}
    window.history.pushState(null,'',url)
    setFocusResource({module:'',id:''})
    setMenuOpen(false); setSection(key); setError(''); if (key === 'composer') setEditing(null)
    if (key === 'home'&&policy?.offers) refreshOffers()
    if (['security', 'admin'].includes(key)) api<PlatformStatus>('/platform/status').then(setPlatform).catch(e => setError(errorMessage(e)))
  }
  const navigation = ['home', ...(policy?.offers ? ['offers'] : []),...(policy?.scout?['scout']:[]),...(policy?.destinations?['destinations']:[]),...(policy?.destinations?['automations']:[]),...(policy?.distribution?['distribution']:[]),...(policy?.calendar?['calendar']:[]),...(policy?.templates?['templates']:[]),...(policy?.private_bot&&workspace?.role==='owner'?['private_bot']:[]), ...(workspace?.role === 'owner' && policy?.integrations ? ['integrations'] : []), ...(policy?.arts ? ['brand'] : []), ...(workspace?.role === 'owner' && policy?.team ? ['team'] : []), 'security',
        ...(workspace?.role==='owner'&&policy?.offers?['storage']:[]),...(platform.owner ? ['admin'] : [])]
  const invite = new URLSearchParams(location.search).get('invite')
  if(workspace?.role==='owner')navigation.splice(navigation.indexOf('security'),0,'billing')
  if(workspace?.role==='owner'&&policy?.migration)navigation.splice(navigation.indexOf('security'),0,'migration')
  if(policy?.notifications)navigation.splice(navigation.indexOf('security'),0,'notifications')
  if(policy?.support)navigation.splice(navigation.indexOf('security'),0,'support')
  if(workspace?.role==='owner'&&policy?.offers&&(policy.imports||policy.reports))navigation.splice(navigation.indexOf('security'),0,'results')
  if(policy?.offers)navigation.push('studio','favorites')
  if(workspace?.role==='owner'&&policy?.offers&&policy.imports)navigation.push('import_products')
  if(workspace?.role==='owner'&&policy?.offers)navigation.push('ai')
  navigation.push('preferences')
  const areas=areasFor(navigation,canWrite)
  if(location.pathname==='/admin'&&loading)return <main className="loading" role="status">Carregando administração…</main>
  if(location.pathname==='/admin')return <div className="admin-experience"><header className="simple-header"><Brand admin/><div className="row-actions"><a href="/app">Painel do cliente</a><button className="secondary" onClick={logout}>Sair</button></div></header><main className="content">{!account?<Access registrationOpen={false} onLogin={refresh}/>:!platform.owner?<section className="panel"><h1>Acesso exclusivo da administração</h1><p>Sua conta não possui permissão global.</p><a href="/app">Voltar à operação</a></section>:platform.mfa_required?<Security status={platform} refresh={refresh}/>:<><PageHeading icon="lock" title="Administração" description="Gerencie operações, planos e acesso à plataforma."/><Admin/></>}</main></div>
  if (demo) return <><header className="simple-header"><a className="brand" href="/">Filiauto</a><a href="/">Entrar</a></header>
    <main className="demo-page"><p className="eyebrow">DEMONSTRAÇÃO · DADOS ILUSTRATIVOS</p><h1>Sua operação, organizada.</h1>
      <p>O Filiauto reúne rascunhos, imagens e configurações da sua vitrine.</p><a className="primary inline" href="/">Criar minha conta de teste</a></main></>
  if (loading) return <main className="loading" role="status">Carregando sua operação…</main>
  if (!account) return <><header className="simple-header"><a className="brand" href="/">Filiauto</a><a href={'/cadastro'+(invite?'?invite='+encodeURIComponent(invite):'')}>Conhecer planos e criar conta</a></header>
    {error && <p className="error page-notice" role="alert">{error}</p>}<Access registrationOpen={false} onLogin={refresh}/></>
  if(section==='billing'&&workspace?.role==='owner')return <div className="account-experience"><header className="simple-header"><a className="brand" href="/">Filiauto / Minha conta</a>{account.workspaces.length>1&&<select aria-label="Operação ativa" value={workspace.tenant_id} onChange={e=>{setSelected(e.target.value);setSection('home')}}>{account.workspaces.map(w=><option value={w.tenant_id} key={w.tenant_id}>{w.display_name}</option>)}</select>}<div className="row-actions"><a href="/app">Painel operacional</a><a href="/app?area=support">Suporte</a><button className="secondary" onClick={logout}>Sair</button></div></header><main className="content"><PageHeading icon="settings" title="Minha conta" description="Acompanhe sua assinatura e gerencie seu acesso."/><nav className="context-tabs" aria-label="Minha conta"><a href="/conta/assinatura">Plano, limites e faturas</a><a href="/conta/cancelar">Cancelamento</a><a href="/conta/recuperar">Regularizar assinatura</a><a href="/app?area=security">Dados e segurança</a></nav><BillingPanel key={workspace.tenant_id} workspace={workspace} onContinue={async()=>{const entry=await api<{financial_access:boolean}>(root+'/acquisition');if(!entry.financial_access)throw new ApiError(400,'Confirme seu teste ou pagamento no backend antes de continuar.');location.assign('/app')}}/></main></div>
  const firstHome=location.pathname==='/app'&&section==='home'&&workspace?.role==='owner'&&!invite
  if(firstHome&&(checkedAcquisition!==root||(financialAccess&&welcome?.root!==root)))return <main className="loading" role="status">Carregando sua operação…</main>
  if(workspace?.role==='owner'&&welcomeState&&(editWelcome||(firstHome&&financialAccess&&welcomeState.eligible&&['new','in_progress'].includes(welcomeState.status))))return <Welcome
    key={root} workspace={workspace} initial={welcomeState} manual={editWelcome} pro={policy?.custom_messages===true}
    done={value=>{setWelcome({root,value});setEditWelcome(false)}}/>
  return <div className={"app-shell " + (collapsed ? "nav-collapsed" : "")}>
    <dialog ref={mobileDialog} aria-label="Navegar no Filiauto" className="navigation-dialog" onCancel={()=>setMenuOpen(false)} onClose={()=>setMenuOpen(false)}><div className="section-heading"><h2>Navegar no Filiauto</h2><button className="secondary" aria-label="Fechar navegação" onClick={()=>setMenuOpen(false)}>×</button></div><NavigationAreas areas={areas} section={section} navigate={navigate}/><ProfileMenu navigate={navigate} admin={platform.owner} logout={logout} workspace={workspace||undefined}/></dialog>
    <aside className="sidebar"><div className="brand-row"><Brand/>
      <button className="nav-toggle" aria-label={collapsed ? 'Expandir menu' : 'Recolher menu'} aria-expanded={!collapsed} onClick={() => {setCollapsed(!collapsed);localStorage.setItem('filiauto-nav',!collapsed?'collapsed':'expanded')}}>{collapsed?'»':'«'}</button></div>
      <details className="operation-switch"><summary aria-label="Selecionar operação"><span className="operation-monogram" aria-hidden="true">{workspace?.display_name.slice(0,1).toUpperCase()||'F'}</span><span><strong>{workspace?.display_name||'Selecione a operação'}</strong><small>Minha operação</small></span><svg width="14" height="14" viewBox="0 0 24 24" stroke="currentColor" fill="none" aria-hidden="true"><path d="m7 10 5 5 5-5"/></svg></summary><div>{account.workspaces.map(row=><button key={row.tenant_id} aria-pressed={row.tenant_id===workspace?.tenant_id} onClick={e=>{setSelected(row.tenant_id);setSection('home');e.currentTarget.closest('details')?.removeAttribute('open')}}><strong>{row.display_name}</strong><small>{row.role==='owner'?'Sua operação':row.role==='operator'?'Acesso de operador':'Acesso de leitura'}</small></button>)}</div></details>
      <NavigationAreas areas={areas} section={section} navigate={navigate}/><button className="mobile-more secondary" aria-haspopup="dialog" onClick={()=>setMenuOpen(true)}>Mais áreas</button><div className="sidebar-profile"><ProfileMenu navigate={navigate} admin={platform.owner} logout={logout} workspace={workspace||undefined}/></div>
      <div className="sidebar-foot"><span className="tag">Ambiente de teste</span><p>WhatsApp em validação.<br/>Publicações desativadas.</p></div>
    </aside>
    <div className="main-shell"><header className="app-topbar"><span className="breadcrumbs">Sua operação <span aria-hidden="true">/</span> {sections[section]}</span>
      <div className="row-actions"></div></header>
      <main className="content" id="main">
        <ContextTabs areas={areas} section={section} navigate={navigate}/>
        {financialAccess===false&&<p className="callout">Sua operação precisa de assinatura válida, teste ativo ou benefício administrativo. <a href="/conta/recuperar">Regularizar assinatura</a> · <button className="text-button" onClick={()=>navigate('support')}>Solicitar suporte</button></p>}
        {invite && <div className="callout"><strong>Você recebeu um convite para uma operação.</strong>
          <button className="primary" onClick={async () => {
            try {const before=new Set(account.workspaces.map(w=>w.tenant_id));await api('/invites/accept', 'POST', {token: invite});const user=await api<Account>('/me');setAccount(user);setSelected(user.workspaces.find(w=>!before.has(w.tenant_id))?.tenant_id||workspace?.tenant_id||'');window.history.replaceState(null, '', '/app');setSection('home');setError('Convite aceito. Confira a operação selecionada.')}
            catch (e) {setError(errorMessage(e))}
          }}>Aceitar convite</button></div>}
        {error && <p role="alert" className="error page-notice">{error}</p>}
        {section!=='ai'&&!(section==='automations'&&new URLSearchParams(location.search).get('view')==='smartflow'&&new URLSearchParams(location.search).has('group'))&&<PageHeading icon={sectionHeadings[section]?.[0]||'grid'}
          title={section==='brand'?'Configurações':sections[section]||'Sua operação'} description={sectionHeadings[section]?.[1]}>
          {workspace && section==='home' && canWrite && <button className="primary" onClick={() => navigate('composer')}>+ Nova oferta</button>}
        </PageHeading>}
        {section==='ai'&&(workspace?.role==='owner'&&policy?.offers?<AICenter key={workspace.tenant_id} workspace={workspace} canUseAI={Boolean(policy.ai)}/>:<section className="panel"><h1>Inteligência artificial</h1><p>{policy?'Recurso indisponível nesta operação.':'Carregando permissões…'}</p></section>)}
        {section === 'security' && <><p className="muted">Sua conta: {account.email}</p><Security key={workspace?.tenant_id} workspace={workspace} status={platform} refresh={() => refresh().catch(e => setError(errorMessage(e)))}/></>}
        {section === 'admin' && <section className="panel"><h2>Administração global</h2><p>Clientes, planos e configurações da plataforma ficam em um ambiente próprio.</p><a className="primary inline" href="/admin">Abrir administração</a></section>}
        {workspace && section === 'integrations' && <SettingsSimple key={workspace.tenant_id+'integrations'} workspace={workspace} status={platform} refresh={refresh}/>}
        {workspace && section === 'brand' && <SettingsSimple key={workspace.tenant_id+'settings'} workspace={workspace} status={platform} refresh={refresh} scope="settings" onWelcome={welcomeState?()=>setEditWelcome(true):undefined} initial={new URLSearchParams(location.search).get('panel')==='messages'?'messages':'brand'}/>}
        {workspace&&section==='scout'&&policy?.scout&&<ScoutPanel key={workspace.tenant_id} workspace={workspace} suggestedNiche={suggestedNiche} onArt={offer=>{setEditing(offer);setSection('studio')}}/>}
        {workspace&&section==='destinations'&&policy?.destinations&&<GroupsSimple key={workspace.tenant_id} workspace={workspace} suggestedNiche={suggestedNiche}/>}
        {workspace&&section==='private_bot'&&workspace.role==='owner'&&policy?.private_bot&&<PrivateBotPanel key={workspace.tenant_id} workspace={workspace}/>}
        {section==='support'&&<><TutorialLibrary/><section className="panel"><h2>Precisa de ajuda?</h2><SupportContact/></section></>}
        {workspace&&section==='billing'&&workspace.role==='owner'&&<><nav className="tabs" aria-label="Minha conta"><a href="/conta/assinatura">Assinatura, plano e faturas</a><a href="/conta/cancelar">Cancelamento</a><a href="/conta/recuperar">Recuperar assinatura</a><button onClick={()=>navigate('security')}>Dados e segurança</button></nav><BillingPanel key={workspace.tenant_id} workspace={workspace} onContinue={async()=>{const entry=await api<{financial_access:boolean}>(root+'/acquisition');if(!entry.financial_access)throw new ApiError(400,'Confirme seu teste ou pagamento no backend antes de continuar.');const p=await api<{features:Record<string,boolean>}>(root+'/policy');setPolicy(p.features);setFinancialAccess(true);navigate('home')}}/></>}
        {workspace&&section==='results'&&workspace.role==='owner'&&policy?.offers&&(policy.imports||policy.reports)&&<ResultsSimple key={workspace.tenant_id} workspace={workspace} importsEnabled={policy.imports===true} reportsEnabled={policy.reports===true}/>}
        {workspace&&section==='studio'&&policy?.offers&&<StudioSimple key={workspace.tenant_id+(editing?.id||'')} workspace={workspace} initialOffer={editing}/>}
        {workspace&&section==='import_products'&&workspace.role==='owner'&&policy?.offers&&policy.imports&&<Suspense fallback={<p role="status">Abrindo importação…</p>}><ResultsPanel key={workspace.tenant_id+'products'} workspace={workspace} importsEnabled initialTab="products" reportsEnabled={false}/></Suspense>}
        {workspace && section === 'composer' && editing && policy?.offers && <Composer key={workspace.tenant_id + editing.id} workspace={workspace} existing={editing} onSaved={refreshOffers} artsEnabled={policy.arts === true} templatesEnabled={policy.templates===true} initialLink={quickLink}/>}
        {workspace && (section === 'offers'||section==='distribution'||section==='composer'&&!editing) && policy?.offers && <OffersOperating key={workspace.tenant_id} workspace={workspace} initialLink={quickLink} initialTab={section==='distribution'?'queue':'products'} onArt={offer=>{setEditing(offer);setSection('studio')}}/>}
        {workspace&&section==='automations'&&policy&&<AutomationsCenter key={workspace.tenant_id+'automation'} workspace={workspace}
          enabled={Boolean(policy.automations&&policy.scout_automatic)} customMessages={policy.custom_messages===true} suggestedNiche={suggestedNiche}/>}
        {workspace&&section==='home'&&policy?.offers&&<Dashboard2 workspace={workspace} offers={offers} canWrite={canWrite} navigate={key=>{if(key==='composer'){setQuickLink(new URLSearchParams(location.search).get('link')||'');navigate('composer')}else if(navigation.includes(key))navigate(key);else setError('Este recurso depende das permissões da operação.')}} open={offer=>{setEditing(offer);setSection('composer')}}/>}
        {workspace && section==='favorites'&&policy?.offers && <details><summary>Biblioteca anterior e favoritos</summary><PreviousPending workspace={workspace}/><Library key={workspace.tenant_id+section} initialFavorite={section==='favorites'} workspace={workspace} onChanged={refreshOffers} open={item=>{setEditing(item);setSection('composer')}}/></details>}
        {!workspace && !['security', 'admin'].includes(section) && <section className="panel"><h2>Nenhuma operação disponível</h2><p>Confirme um convite ou consulte o administrador sobre o acesso à sua operação.</p></section>}
      </main>
    </div>
  </div>
}
