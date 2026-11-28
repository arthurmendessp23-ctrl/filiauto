import {NicheSelect} from './niche_select'
import {useEffect,useRef,useState} from 'react'
import {api,errorMessage,money,type Offer,type Workspace} from './api'
import {draftPayload} from './operational'
import {Icon,ProductPhoto} from './ui'
import {QueueForecast,predictedTime,type Schedule} from './queue_forecast'
import {ScoutFilters,scoutOrderLabel,type ScoutCriteria,emptyScoutCriteria,scoutPayload} from './scout_filters'
import {LucideIcon,NavigationCards} from './navigation_cards'
import {GroupAvatar,useGroupIdentity} from './groups_simple'
import {QueueRemovalDialog,type RemovableOffer} from './queue_removal'
import {OperationalLogs} from './operational_logs'

type Row={origin?:string;niche?:string;id:string;url:string;state:string;fence:string;error?:string;retry_at?:string|null;product:Offer|null}
type Mode='manual'|'queue'|'scout'|'separate'
type GroupConfig={offer_mode?:Mode|null; enabled?:boolean; prepared?:boolean; collect?:boolean; consent?:boolean; local_sending?:boolean; approval?:boolean; niche:string; interval_minutes:number; manual_interval_minutes?:number|null; manual_start?:string|null; manual_end?:string|null; manual_count?:number|null; manual_continuous?:boolean; automation_configured?:boolean; image?:boolean; message_template?:string; start:string; end:string; minimum_cents:number; maximum_cents:number; minimum_rate_percent?:number; minimum_discount_percent?:number; order?:string}
type Group={id:string;name:string;channel:string;revision:string;manualPaused?:boolean;groupConfig?:GroupConfig}
type Operation={mode:string;revision:string;blocker?:string|null;batch?:{state:string;releasedCount?:number|null}|null}
type Activity={found:number;eligible:number;queued:number;sent:number;simulated:number;coverage?:Coverage;phase?:string;last_at?:string;last_search?:string;last_sent?:string;next_search?:string;search_status?:string;reasons?:Record<string,number>;rate_evidence?:'http_429'|'graphql_10030'|null;catalogue_error?:{kind:string;code?:number|null};last:{queued:number;duplicates:number;rejected:number;errors:number;attempted:number}}
function activityStatus(activity:Activity,niche?:string){
 if(activity.phase==='searching')return niche?'Buscando produtos para '+niche+'…':'Encontrando novas oportunidades…'
 if(activity.phase==='analyzing')return 'Analisando produtos…'
 if(activity.phase==='preparing')return 'Preparando ofertas…'
 if(activity.phase==='refilling')return 'Fila atualizada. Aguardando a próxima verificação.'
 if(activity.phase==='disconnected')return 'Aguardando conexão do grupo.'
 if(activity.phase==='catalogue_error'){
  const evidence=activity.catalogue_error
  if(evidence?.kind==='graphql')return 'A Shopee recusou a consulta de catálogo'+(evidence.code?' (código '+evidence.code+')':'')+'.'
  if(evidence?.kind==='http')return 'A consulta Shopee recebeu erro HTTP'+(evidence.code?' '+evidence.code:'')+'.'
  if(evidence?.kind==='contract')return 'O catálogo Shopee retornou dados em formato inesperado.'
  if(evidence?.kind==='network')return 'Falha de conexão com o catálogo Shopee.'
 }
 if(activity.phase==='provider')return 'A consulta anterior falhou. Aguardando nova verificação.'
 if(activity.phase==='shopee_rate'){
  const evidence=activity.rate_evidence==='http_429'?' (HTTP 429)':activity.rate_evidence==='graphql_10030'?' (GraphQL 10030)':''
  return 'A Shopee pediu uma pausa nas consultas'+evidence+'. A fila continua seguindo o horário do grupo.'
 }
 if(activity.phase==='shopee_busy')return 'Aguardando alguns segundos entre consultas. A fila continua seguindo o horário do grupo.'
 if(activity.phase==='plan_quota')return 'Limite de consultas do plano ou da operação atingido.'
 if(activity.phase==='run_quota')return 'Limite de rodadas configurado para a operação atingido.'
 if(activity.phase==='quota')return 'Aguardando revisão de um limite interno anterior.'
 if(activity.phase==='paused')return 'Automação pausada.'
 if(activity.phase==='not_scheduled')return 'Aguardando registro da pesquisa no agendador.'
 if(activity.phase==='error')return 'Não foi possível executar a automação. O Filiauto vai tentar novamente.'
 if(activity.phase==='stocked')return 'Fila abastecida'
 if(activity.phase==='empty')return 'Nenhuma nova oferta compatível nesta rodada.'
 if(!activity.last_at)return 'Aguardando a primeira busca'
 if(activity.last.errors)return 'Não foi possível preparar ofertas nesta rodada.'
 return 'Aguardando a próxima busca'
}
const waiting=(job:Job)=>['pending','review','running'].includes(job.state)
type Job={origin?:string;id:string;state:string;destinationId:string;fence:string;message:string;priority:number;blocked?:string;error?:string;automationId?:string|null;expeditedAt?:string;removedFromQueue?:boolean;request?:{scheduled_at?:string|null};snapshot:Offer}
const labels:Record<string,string>={pending:'Aguardando',running:'Identificando produto',missing_offer:'Oferta removida',needs_input:'Precisa de dados',sent:'Enviada pelo aparelho · recebimento não confirmado',ready:'Pronta',review:'Aguardando aprovação',simulated:'Publicação simulada',unknown:'Resultado incerto',failed:'Falhou',cancelled:'Cancelada',expired:'Expirada'}

function offerApi<T>(path:string,method='GET',body?:object){
 return api<T>(path,method,body,AbortSignal.timeout(method==='GET'?12000:25000))
}

function usePolling(scope:string,delay:number,refresh:()=>Promise<unknown>){
 const current=useRef(refresh)
 current.current=refresh
 useEffect(()=>{
  if(!scope)return
  let active=true,timer:number
  async function poll(){
   try{await current.current()}finally{if(active)timer=window.setTimeout(()=>void poll(),delay)}
  }
  void poll()
  return()=>{active=false;window.clearTimeout(timer)}
 },[scope,delay])
}

function ProductRow({row,workspace,reload,onArt}:{row:Row;workspace:Workspace;reload:()=>Promise<unknown>;onArt?:(offer:Offer)=>void}){
 const root='/workspaces/'+workspace.tenant_id,[editing,setEditing]=useState(false),[preview,setPreview]=useState(false),[busy,setBusy]=useState(false),[notice,setNotice]=useState('')
 const [data,setData]=useState<Offer>(row.product||{id:'',url:row.url,name:'',price_cents:0,message:'',photo_asset:null,source:'manual',niche:row.niche||'',brand:workspace.display_name,color:'#7c3aed'})
 const waitingForShopee=row.state==='pending'&&Boolean(row.retry_at)
 useEffect(()=>{if(!editing&&row.product)setData(row.product)},[row.product?.updatedAt,row.product?.id,row.product?.photo_asset,editing])
 const run=async(fn:()=>Promise<unknown>)=>{setBusy(true);setNotice('');try{await fn()}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}
 return <article className="operating-product"><ProductPhoto src={data.photo_asset?'/api/v1'+root+'/media/'+data.photo_asset:null} name={data.name||'Produto pendente'}/><div className="operating-product-body"><div className="section-heading"><strong>{row.product?.name||(row.state==='pending'||row.state==='running'?'Buscando produto':'Produto pendente')}</strong><span className={row.state==='ready'?'tag offers-ready':'tag'}>{waitingForShopee?'Aguardando nova tentativa':labels[row.state]||row.state}</span></div>{row.product&&<><strong className="scout-price">{money(row.product.price_cents)}</strong>{row.product.conditions?.confirmed&&row.product.conditions.previous_price_cents&&<del>{money(row.product.conditions.previous_price_cents)}</del>}{row.product.discount_percent!=null&&row.product.discount_percent>0&&<small> {row.product.discount_percent}% informado pela fonte</small>}</>}
 <a href={row.url} target="_blank" rel="noreferrer" className="operating-original">{row.url}</a>{row.error&&<p role="status">{row.error}</p>}
 {waitingForShopee&&row.retry_at&&<small>Nova tentativa {predictedTime(row.retry_at,Intl.DateTimeFormat().resolvedOptions().timeZone,new Date().toISOString())}.</small>}
 {waitingForShopee&&workspace.role!=='reader'&&<button type="button" className="secondary" onClick={()=>setEditing(!editing)}>{editing?'Fechar':'Informar dados agora'}</button>}
 {workspace.role!=='reader'&&<details className="operation-menu"><summary aria-label="Ações do produto">⋯</summary><div className="row-actions">{row.state==='needs_input'&&<button className="secondary" disabled={busy} onClick={()=>run(async()=>{await offerApi(root+'/links/'+row.id+'/retry','POST',{});await reload()})}>Tentar novamente</button>}<button className="secondary" disabled={busy} onClick={()=>run(async()=>{await offerApi(root+'/links/'+row.id,'DELETE');await reload()})}>Excluir da leitura</button>{['ready','needs_input'].includes(row.state)&&<button className="secondary" onClick={()=>setEditing(!editing)}>{editing?'Fechar':row.product?'Editar oferta':'Informar dados'}</button>}{row.product&&<><button className="secondary" onClick={()=>setPreview(!preview)}>Ver mensagem</button>{onArt&&<button className="secondary" onClick={()=>onArt(row.product!)}>Criar arte</button>}<button className="secondary" onClick={()=>run(async()=>{await navigator.clipboard.writeText(row.product!.message);setNotice('Mensagem copiada.')})}>Copiar mensagem</button></>}</div></details>}
 {editing&&<form onSubmit={e=>{e.preventDefault();run(async()=>{await offerApi(root+'/links/'+row.id,'PUT',{expected_fence:row.fence,expected_revision:row.product?.updatedAt||null,product:draftPayload({...data,url:row.url,manual_reviewed:!row.product||['name','price_cents','photo_asset'].some(k=>data[k as keyof Offer]!==row.product![k as keyof Offer])})});setEditing(false);await reload();setNotice('Oferta salva.')})}}><label>Nome<input required minLength={2} maxLength={180} value={data.name} onChange={e=>setData({...data,name:e.target.value})}/></label><label>Preço (R$)<input type="number" required min=".01" step=".01" value={data.price_cents?data.price_cents/100:''} onChange={e=>setData({...data,price_cents:Math.round(Number(e.target.value)*100)})}/></label><label>Fotografia<input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>{const file=e.target.files?.[0];if(file)run(async()=>{const res=await fetch('/api/v1'+root+'/media',{method:'POST',body:file,signal:AbortSignal.timeout(25000)});const result=await res.json();if(!res.ok)throw new Error('Não foi possível carregar a foto.');setData(p=>({...p,photo_asset:result.id,source:'manual',verification_id:undefined}))})}}/></label><NicheSelect placeholder="Sem nicho" value={data.niche||''} change={niche=>setData({...data,niche})}/><label>Descrição disponível<textarea rows={3} maxLength={2000} value={data.description||''} onChange={e=>setData({...data,description:e.target.value})}/></label><label>Mensagem<textarea rows={6} maxLength={3000} value={data.message} onChange={e=>setData({...data,message:e.target.value})}/></label><button type="button" className="secondary" disabled={busy||!data.name||!data.price_cents} onClick={()=>run(async()=>{const result=await offerApi<{message:string;headline:string}>(root+'/ai/generate','POST',{product:draftPayload(data),tone:'direto'});setData(current=>({...current,message:result.message,headline:result.headline?.slice(0,90)||current.headline}));setNotice('Sugestão preparada. Revise antes de salvar.');})}>Melhorar chamada com IA opcional</button><small>Deixe a mensagem vazia para gerar o texto automaticamente com os dados informados.</small><button className="primary" disabled={busy}>Salvar oferta</button></form>}
 {row.origin==='manual_scout'&&<small className="offers-mode-status">Garimpo manual</small>}{row.product?.description&&<details><summary>Descrição</summary><p>{row.product.description}</p></details>}{row.product&&preview&&!editing&&<p className="preserve">{row.product.message}</p>}{notice&&<p role="status">{notice}</p>}</div></article>
}

export function OffersOperating({workspace,initialLink='',initialTab='products',automation=false,fixedGroup,initialHistory=false,onArt}:{workspace:Workspace;initialLink?:string;initialTab?:string;automation?:boolean;fixedGroup?:string;initialHistory?:boolean;onArt?:(offer:Offer)=>void}){
 const root='/workspaces/'+workspace.tenant_id,[links,setLinks]=useState(initialLink),[rows,setRows]=useState<Row[]>([]),[cursor,setCursor]=useState<string|null>(null),[groups,setGroups]=useState<Group[]>([]),[group,setGroup]=useState(new URLSearchParams(location.search).get('group')||sessionStorage.getItem('filiauto-group-'+workspace.tenant_id)||''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[jobs,setJobs]=useState<Job[]>([]),[jobCursor,setJobCursor]=useState<string|null>(null),[count,setCount]=useState(1),[tab,setTab]=useState(initialTab),[editing,setEditing]=useState<Job|null>(null)
 const [operation,setOperation]=useState<Operation|null>(null)
 const [forecast,setForecast]=useState<{group:string;schedule:Schedule;offset:number}|null>(null)
 const [preferencesOpen,setPreferencesOpen]=useState(false),[continuous,setContinuous]=useState(false)
 const [photo,setPhoto]=useState(false),[criteria,setCriteria]=useState<ScoutCriteria>(emptyScoutCriteria),[interval,setIntervalMinutes]=useState(30),[start,setStart]=useState('08:00'),[end,setEnd]=useState('22:00')
 const [legacy,setLegacy]=useState<Job[]>([])
 const [legacyCursor,setLegacyCursor]=useState<string|null>(null)
 const [activity,setActivity]=useState<Activity|null>(null)
 const [policy,setPolicy]=useState<Record<string,boolean>>({}),[history,setHistory]=useState(initialHistory),[handoff,setHandoff]=useState(false)
 const [refreshError,setRefreshError]=useState('')
 const [showLogs,setShowLogs]=useState(false)
 const [removal,setRemoval]=useState<{group:string;items:RemovableOffer[]}|null>(null),[removalError,setRemovalError]=useState('')
 const selected=groups.find(g=>g.id===group),config=selected?.groupConfig
 const identity=useGroupIdentity(root,selected?.id,selected?.revision)
 const active=operation?.mode===(automation?'automated':'manual')
 const batch=operation?.batch
 const preparing=batch?.state==='queued'||batch?.state==='selected'
 const statusText=operation?.blocker||(preparing?'Preparando a fila':operation?.mode==='automated'?'Automação em andamento':operation?.mode==='manual'?'Envio manual em andamento':operation?.mode==='conflict'?'Escolha um modo para retomar':'Parado')
 const workflow=automation?'automated':'manual'
 const schedule=forecast?.group===group?forecast.schedule:null
 const pending=jobs.filter(j=>waiting(j)&&(!automation||j.state!=='review'))
 const canReorder=(job:Job)=>['pending',...(automation?[]:['review'])].includes(job.state)&&!job.request?.scheduled_at&&schedule?.expedited_id!==job.id&&(!automation||!job.expeditedAt)
 const recent=jobs.filter(j=>!waiting(j)||automation&&j.state==='review')
 const displayed=history?recent:pending
 const prepared=rows.filter(row=>row.state==='ready'&&row.product&&row.origin!=='auto_scout')
 const [rejections,setRejections]=useState<{index:number;url:string;reason:string}[]>([])
 const batchKey=useRef(crypto.randomUUID().replaceAll('-','')),releaseKey=useRef(crypto.randomUUID().replaceAll('-',''))
 const latest=useRef(0),currentGroup=useRef(group),queueGeneration=useRef(0),forecastGeneration=useRef(0),mutating=useRef(false);currentGroup.current=group
 const linkPages=useRef(1),jobPages=useRef(1)
 const run=async(fn:()=>Promise<unknown>)=>{
  if(mutating.current)return
  mutating.current=true;setBusy(true);setNotice('')
  try{await fn()}catch(e){setNotice(errorMessage(e))}finally{mutating.current=false;setBusy(false)}
 }
 async function load(before=''){const generation=++latest.current;let next=before;let collected:Row[]=[];const pages=before?1:linkPages.current;for(let pageIndex=0;pageIndex<pages;pageIndex++){const page=await offerApi<{items:Row[];next_cursor:string|null}>(root+'/links?before='+next);collected=[...collected,...page.items];next=page.next_cursor||'';if(!next)break}if(generation!==latest.current)return;if(before)linkPages.current++;setRows(p=>before?[...p,...collected]:collected);setCursor(next||null)}
 async function queue(before=''){
  if(!group){setJobs([]);return}
  const selectedGroup=group,generation=++queueGeneration.current
  const fetchPage=(cursor:string,upcoming:boolean)=>offerApi<{items:Job[];next_cursor:string|null}>(root+'/distribution?'+new URLSearchParams({destination_id:selectedGroup,before:cursor,workflow,upcoming:String(upcoming)}))
  let next=before,collected:Job[]=[]
  for(let index=0;index<(before?1:jobPages.current);index++){
   const page=await fetchPage(next,!history)
   collected.push(...page.items);next=page.next_cursor||''
   if(!next)break
  }
  if(automation&&!history&&!before){
   const latest=await fetchPage('',false)
   const recent=latest.items.filter(job=>!waiting(job)||job.state==='review')
   const recentIds=new Set(recent.map(job=>job.id))
   collected=[...collected.filter(job=>!recentIds.has(job.id)),...recent]
  }
  if(generation!==queueGeneration.current||selectedGroup!==currentGroup.current)return
  if(before)jobPages.current++
  setJobs(previous=>before?[...previous,...collected]:collected);setJobCursor(next||null)
 }
 useEffect(()=>{let active=true;(async()=>{let before='';const all:Group[]=[];do{const p=await offerApi<{items:Group[];next_cursor:string|null}>(root+'/destinations?status=active&before='+before);all.push(...p.items);before=p.next_cursor||''}while(before);if(active){setGroups(all);setGroup(g=>all.some(x=>x.id===g)?g:'')}})().catch(e=>setNotice(errorMessage(e)));return()=>{active=false;latest.current++}},[root])
 const reading=!automation&&tab==='products'
 async function refreshList(refresh:()=>Promise<void>){
  if(mutating.current)return
  try{await refresh();setRefreshError('')}catch{setRefreshError('A lista não atualizou. O Filiauto vai tentar novamente.')}
 }
 usePolling(reading?root:'',3000,()=>refreshList(load))
 useEffect(()=>{api<{features:Record<string,boolean>}>(root+'/policy').then(r=>setPolicy(r.features)).catch(()=>{})},[root])
 useEffect(()=>{
  setIntervalMinutes((automation?config?.interval_minutes:config?.manual_interval_minutes||config?.interval_minutes)||30)
  setPhoto(!!config?.image)
  setCount(config?.manual_count??0);setContinuous(!!config?.manual_continuous)
  setStart((automation?config?.start:config?.manual_start||config?.start)||'08:00')
  setEnd((automation?config?.end:config?.manual_end||config?.end)||'22:00')
  setCriteria(config?{niche:config.niche,minimum:config.minimum_cents?String(config.minimum_cents/100):'',maximum:config.maximum_cents<100000000?String(config.maximum_cents/100):'',rate:config.minimum_rate_percent?String(config.minimum_rate_percent):'',order:config.order||'relevance',discounted:!!config.minimum_discount_percent}:emptyScoutCriteria)
 },[selected?.id,selected?.revision])
 useEffect(()=>{jobPages.current=1;queueGeneration.current++;setJobs([]);setEditing(null);sessionStorage.setItem('filiauto-group-'+workspace.tenant_id,group);releaseKey.current=crypto.randomUUID().replaceAll('-','');setJobCursor(null)},[group,root,history])
 usePolling(!reading&&group?root+'/'+group+'/'+history:'',4000,()=>refreshList(queue))
 async function updateForecast(){
  if(!group)return
  const before=Date.now(), generation=++forecastGeneration.current
  const data=await offerApi<Schedule>(root+'/distribution/schedule?'+new URLSearchParams({destination_id:group,workflow}))
  if(currentGroup.current===group&&forecastGeneration.current===generation)setForecast({group,schedule:data,offset:Date.parse(data.server_time)-(before+Date.now())/2})
 }
 usePolling(group&&!reading&&!history&&!handoff?root+'/'+group+'/'+workflow:'',4000,
  async()=>{if(!mutating.current)await updateForecast().catch(()=>{})})
 async function expedite(id:string){
  const result=await offerApi<{due_at:string;timezone:string}>(root+'/distribution/'+id+'/expedite','POST',{})
  const current=schedule?.server_time||new Date().toISOString()
  setNotice('Solicitação de envio registrada. Processamento previsto '+predictedTime(result.due_at,result.timezone,current)+'. Consulte o histórico para conferir o resultado.')
  await Promise.all([queue(),updateForecast()])
 }
 async function reorder(id?:string){
  const result=await offerApi<{reordered:number}>(root+'/distribution/'+workflow+'/'+group+(id?'/prioritize/'+id:'/shuffle'),'POST',{})
  await Promise.all([queue(),updateForecast()])
  setNotice(id?'Oferta movida para o início da fila.':result.reordered>1?'Fila embaralhada.':'A fila precisa de duas ofertas reordenáveis para embaralhar.')
 }
 const removalPath=root+'/distribution/removal/'+group+'?'+new URLSearchParams({workflow})
 async function openRemoval(){
  const selectedGroup=group
  const options=await offerApi<{items:RemovableOffer[]}>(removalPath)
  if(currentGroup.current===selectedGroup){setRemovalError('');setRemoval({group:selectedGroup,items:options.items})}
 }
 async function removeFromQueue(ids:string[]){
  const result=await offerApi<{removed:string[];in_progress:string[];unavailable:string[]}>(removalPath,'POST',{job_ids:ids})
  setRemoval(null)
  const messages:string[]=[]
  if(result.removed.length)messages.push(result.removed.length+(result.removed.length===1?' oferta removida.':' ofertas removidas.'))
  if(result.in_progress.length)messages.push('Envio já iniciado em '+result.in_progress.length+(result.in_progress.length===1?' oferta.':' ofertas.'))
  if(result.unavailable.length)messages.push('Ofertas já processadas ou retiradas foram preservadas no histórico.')
  setNotice(messages.join(' '))
  await Promise.all([queue(),updateForecast()])
 }
 function expediteBlocker(job:Job){
  if(job.state==='review')return job.error||'Inicie o envio para liberar esta oferta.'
  if(schedule?.expedited_id===job.id)return 'Oferta antecipada. Aguarde a execução.'
  if(schedule?.advance_ids.includes(job.id))return ''
  return schedule?.advance_blockers?.[job.id]||(
   schedule?.status==='disconnected'?'Conecte o WhatsApp e autorize o grupo.':
   schedule?.status==='window'?'Aguarde o horário permitido.':
   schedule?.status==='preparing'?'O lote está sendo preparado.':
   schedule?.status==='sending'||schedule?.status==='waiting_transport'?'Aguarde a publicação em curso.':
   !active?'Inicie o envio deste grupo.':job.error||'Esta oferta não está liberada para antecipação.'
  )
 }
 useEffect(()=>{
  setActivity(null)
  if(!automation||!group)return
  let current=true
  const update=()=>api<Activity>(root+'/groups/'+group+'/activity').then(r=>{if(current)setActivity(r)}).catch(()=>{})
  update()
  const timer=setInterval(update,5000)
  return()=>{current=false;clearInterval(timer)}
 },[automation,group,root])
 useEffect(()=>{setOperation(null);setPreferencesOpen(false)},[group,root])
 usePolling(group&&!reading?root+'/'+group:'',3000,async()=>{
  if(mutating.current)return
  const chosen=group
  await offerApi<Operation>(root+'/groups/'+chosen+'/operation').then(r=>{
   if(currentGroup.current===chosen&&!mutating.current)setOperation(r)
  }).catch(()=>{})
 })
 async function loadLegacy(before=''){
  if(!group)return
  const chosen=group
  const page=await offerApi<{items:Job[];next_cursor:string|null}>(root+'/distribution?'+new URLSearchParams({destination_id:chosen,workflow:'unclassified',before}))
  if(currentGroup.current!==chosen)return
  setLegacy(current=>before?[...current,...page.items]:page.items);setLegacyCursor(page.next_cursor)
 }
 useEffect(()=>{setLegacy([]);setLegacyCursor(null);if(!automation&&history&&group)loadLegacy().catch(e=>setNotice(errorMessage(e)))},[group,history,automation])
 async function addReady(){
  if(!group)return
  const errors:string[]=[]
  let added=0
  for(const row of [...prepared].reverse()){
   try{await offerApi(root+'/distribution','POST',{offer_id:row.product!.id,destination_id:group,require_review:true,stage_only:true,send_photo:true,art:false,format:'square'});added++}
   catch(e){errors.push(row.product!.name+': '+errorMessage(e))}
  }
  setHandoff(false)
  await queue()
  setNotice([added+' ofertas encaminhadas à fila.',...errors].join('\n'))
 }
 async function savePreferences(){
  if(!selected||!config||!operation)return
  const settings=automation?{
   ...scoutPayload(criteria),interval_minutes:interval,start,end,image:photo,
   automation_configured:true,
  }:{manual_interval_minutes:interval,manual_count:continuous?null:count||null,manual_continuous:continuous,manual_start:start,manual_end:end}
  const saved=await offerApi<{groupConfig:GroupConfig;revision:string}>(root+'/groups/'+group,'PUT',{
   ...config,manual_interval_minutes:config.manual_interval_minutes||config.interval_minutes,
   ...settings,offer_mode:'separate',expected_revision:selected.revision,
  })
  setGroups(all=>all.map(g=>g.id===selected.id?{...g,...saved}:g))
  setOperation(current=>current?{...current,revision:saved.revision}:current)
  setPreferencesOpen(false)
  setNotice('Preferências salvas.')
 }
 async function toggleOperation(){
  if(!selected||!config||!operation)return
  const target=automation?'automated':'manual'
  const replace=!active&&['manual','automated'].includes(operation.mode)&&operation.mode!==target
  if(replace&&!confirm(automation?'Este grupo está utilizando o envio manual. Deseja pausá-lo e iniciar a automação?':'Este grupo está utilizando a automação. Deseja pausá-la e iniciar o envio manual?'))return
  const result=await offerApi<{revision:string;groupConfig:GroupConfig;operationMode:string;preparing?:boolean}>(root+'/groups/'+group+'/operation','PUT',{
   mode:active?'stopped':target,expected_revision:operation.revision,replace,
   continuous:!automation&&!!config.manual_continuous,count:!automation?config.manual_count??null:null,
   request_key:!automation&&!active?releaseKey.current:null,
  })
  releaseKey.current=crypto.randomUUID().replaceAll('-','')
  setGroups(all=>all.map(g=>g.id===selected.id?{...g,...result}:g))
  setOperation({mode:result.operationMode,revision:result.revision,batch:result.preparing?{state:'queued'}:null})
  await Promise.allSettled([queue(),updateForecast()])
 }
 async function readLinks(){
  const urls=links.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)
  if(urls.length>200){setNotice('Envie até 200 links por vez.');return}
  const result=await offerApi<{results:{index:number;url:string;accepted:boolean;reason:string}[]}>(root+'/links','POST',{urls,request_key:batchKey.current})
  setRejections(result.results.filter(x=>!x.accepted))
  setNotice(result.results.filter(x=>x.accepted).length+' links recebidos. A leitura continua em segundo plano.')
  batchKey.current=crypto.randomUUID().replaceAll('-','')
  setLinks(result.results.filter(x=>!x.accepted).map(x=>x.url).join('\n'))
  await load().catch(()=>setRefreshError('Os links foram recebidos. A lista vai atualizar automaticamente.'))
 }
 const owner=workspace.role==='owner'
 const canActivate=!!config?.local_sending||selected?.channel==='simulation'
 const groupOptions=<><option value="">Escolha um grupo</option>{groups.map(g=><option key={g.id} value={g.id}>{g.id===group?identity?.name||g.name:g.name}</option>)}</>
 return <div className="offers-operating offers-reference">
  {!automation&&<NavigationCards label="Ofertas manuais" selected={tab==='products'?'products':history?'history':'queue'} items={[
    {id:'products',title:'Ler links',description:'Adicionar produtos',icon:'link'},
    {id:'queue',title:'Enviar ofertas',description:'Gerenciar publicações',icon:'send'},
    {id:'history',title:'Histórico',description:'Consultar envios',icon:'history'},
  ]} select={id=>{
    setTab(id==='products'?'products':'queue')
    setHistory(id==='history')
    if(id==='products')setHandoff(false)
  }}/>}
  {notice&&<p role="status" className="feedback preserve">{notice}</p>}
  {refreshError&&<p role="status" className="feedback">{refreshError}</p>}
  {!automation&&tab==='products'?<>
   <section className="panel"><h2>Adicionar links</h2>
    <label>Cole seus links de afiliado, um por linha<textarea rows={4} value={links} onChange={e=>{setLinks(e.target.value);batchKey.current=crypto.randomUUID().replaceAll('-','')}}/></label>
    <div className="section-heading"><small>{links.split(/\r?\n/).filter(x=>x.trim()).length} links identificados</small><button className="primary" disabled={busy||!links.trim()||workspace.role==='reader'} onClick={()=>run(readLinks)}>Ler produtos</button></div>
    {rejections.length>0&&<details open><summary>{rejections.length} links não aceitos</summary>{rejections.map(r=><p key={r.index}>Linha {r.index+1} · {r.reason}</p>)}</details>}
   </section>
   <div className="section-heading"><h2>Produtos processados</h2><small>{prepared.length} prontos · {rows.length-prepared.length} pendentes</small></div>
   <section className="panel">{rows.filter(row=>row.origin!=='auto_scout').map(row=><ProductRow key={row.id} row={row} workspace={workspace} reload={load} onArt={onArt}/>)}{!rows.length&&<p>Cole seus links para preparar as primeiras ofertas.</p>}{cursor&&<button className="secondary" onClick={()=>run(()=>load(cursor))}>Mais produtos</button>}</section>
   <button className="primary full" disabled={busy||!prepared.length||workspace.role==='reader'} onClick={()=>{setTab('queue');setHandoff(true)}}>Preparar para envio →</button>
  </>:<>
   {(history||handoff)&&!fixedGroup&&<section className="panel"><label>Grupo de destino<select aria-label="Grupo de destino" disabled={busy} value={group} onChange={e=>setGroup(e.target.value)}>{groupOptions}</select></label>
    {handoff&&<button className="primary full" disabled={busy||!group||!prepared.length} onClick={()=>run(addReady)}>Adicionar à fila deste grupo</button>}
   </section>}
   {!history&&!handoff&&<section className="panel operation-summary">
    <div className="operation-group">{selected?<GroupAvatar root={root} id={selected.id} name={identity?.name||selected.name} hasPhoto={identity?.has_photo}/>:<span className="settings-reference-icon"><Icon name="destinations"/></span>}{fixedGroup?<strong>{identity?.name||selected?.name||'Grupo da automação'}</strong>:<label><span>Grupo selecionado</span><select aria-label="Grupo de destino" disabled={busy} value={group} onChange={e=>setGroup(e.target.value)}>{groupOptions}</select></label>}</div>
    {!groups.length&&<a href="/app?area=destinations">Adicionar um grupo</a>}
    {selected&&<><div className="section-heading operation-state"><div><strong>{automation?'Automação':`${pending.length} ${pending.length===1?'oferta':'ofertas'}`}</strong><small>{selected.channel==='simulation'?'Grupo demonstrativo':automation?'Garimpo e envio':'Na fila de envio'}</small></div><p role="status">{statusText}</p></div>
    {automation&&config&&<dl className="operation-facts"><div><dt>Nicho</dt><dd>{config.niche}</dd></div><div><dt>Faixa de preço</dt><dd>{config.minimum_cents?money(config.minimum_cents):'Sem mínimo'} até {config.maximum_cents<100000000?money(config.maximum_cents):'sem máximo'}</dd></div><div><dt>Prioridade</dt><dd>{scoutOrderLabel(config.order)}</dd></div><div><dt>Frequência</dt><dd>A cada {config.interval_minutes} minutos</dd></div></dl>}
    {!canActivate&&<p><a href="/app?area=destinations">Autorizar envios em Meus grupos</a></p>}
    {!fixedGroup&&<button className="secondary full operation-pill" type="button" disabled={busy||!owner||!config||(automation&&!policy.automations)} aria-expanded={preferencesOpen} onClick={()=>setPreferencesOpen(!preferencesOpen)}><Icon name="settings" size={16}/> {automation?'Editar preferências':'Configurar envio'}</button>}
    {preferencesOpen&&config&&<form className="operation-preferences" onSubmit={e=>{e.preventDefault();run(savePreferences)}}>
      {automation?<><ScoutFilters value={criteria} change={setCriteria} requireNiche/><div className="form-grid"><label>Horário inicial<input required type="time" value={start} onChange={e=>setStart(e.target.value)}/></label><label>Horário final<input required type="time" value={end} onChange={e=>setEnd(e.target.value)}/></label></div>
       <a href="/app?area=brand&panel=messages">Editar modelo de mensagem em Configurações</a>
       <label className="check"><input type="checkbox" checked={photo} onChange={e=>setPhoto(e.target.checked)}/>Enviar fotografia do produto</label>
      </>:<>
       <fieldset className="offers-quantity" disabled={continuous}><legend>Quantas ofertas deseja enviar?</legend>
       <label><input type="radio" name="manual-count" checked={count===1} onChange={()=>setCount(1)}/> Uma</label>
       <label><input type="radio" name="manual-count" checked={count>1} onChange={()=>setCount(2)}/> Quantidade</label>
       <label><input type="radio" name="manual-count" checked={count===0} onChange={()=>setCount(0)}/> Todas</label></fieldset>
       {count>1&&!continuous&&<label>Quantidade de ofertas<input type="number" min="2" max="500" required value={count} onChange={e=>setCount(Math.max(2,Number(e.target.value)))}/></label>}
       {policy.automations&&<label className="check"><input type="checkbox" checked={continuous} onChange={e=>setContinuous(e.target.checked)}/>Manter a fila aberta para novas ofertas que eu adicionar</label>}
       <div className="form-grid"><label>Horário inicial<input required type="time" value={start} onChange={e=>setStart(e.target.value)}/></label><label>Horário final<input required type="time" value={end} onChange={e=>setEnd(e.target.value)}/></label></div>
      </>}
      <label>Intervalo entre ofertas<select value={interval} onChange={e=>setIntervalMinutes(Number(e.target.value))}>{[...new Set([5,10,15,30,60,120,interval])].sort((a,b)=>a-b).map(n=><option key={n} value={n}>A cada {n} minutos</option>)}</select></label>
      <button className="primary" disabled={busy}>Salvar preferências</button>
    </form>}
    <button className="full operation-pill operation-start" type="button" disabled={busy||!owner||!operation||!config||preferencesOpen||!active&&(!canActivate||automation&&!policy.automations||!automation&&!config.manual_continuous&&!pending.length)} onClick={()=>run(toggleOperation)}>{active?(automation?'Pausar automação':'Pausar envio'):(automation?'Iniciar automação':'Iniciar envio')}</button>
    {!automation&&<small className="operation-caption">{config?.manual_continuous?'Mantém o envio pronto para novas ofertas.':config?.manual_count?`Envia até ${config.manual_count} ofertas elegíveis.`:'Envia todas as ofertas elegíveis.'}</small>}
    </>}
   </section>}
   {!automation&&history&&(legacy.length>0||legacyCursor)&&<section className="panel"><h2>Ofertas antigas para revisão</h2><p>A origem destas tarefas não foi registrada. Revise o produto e adicione-o de novo em Ler links se desejar publicá-lo.</p>
    {legacy.map(job=><article className="operating-product" key={job.id}><ProductPhoto src={job.snapshot.photo_asset?'/api/v1'+root+'/media/'+job.snapshot.photo_asset:null} name={job.snapshot.name}/><div><strong>{job.snapshot.name}</strong><p>{money(job.snapshot.price_cents)}</p>{job.snapshot.url&&workspace.role!=='reader'&&<button className="text-button" type="button" onClick={()=>{setLinks(job.snapshot.url);batchKey.current=crypto.randomUUID().replaceAll('-','');setTab('products');setHistory(false);setHandoff(false)}}>Reler link</button>}</div></article>)}
    {legacyCursor&&<button className="secondary" onClick={()=>run(()=>loadLegacy(legacyCursor))}>Mais ofertas antigas</button>}
   </section>}
   {automation&&<section className="panel operation-activity"><h2>Atividade automática</h2>
    {activity?.coverage&&<CoverageIndicator coverage={activity.coverage} phase={activity.phase}/>}
    {activity&&<div className="automation-kpis">{[['Encontradas na rodada',activity.found],['Elegíveis na rodada',activity.eligible],['Na fila',activity.queued],[selected?.channel==='simulation'?'Simuladas':'Enviadas',selected?.channel==='simulation'?activity.simulated:activity.sent]].map(([label,value])=><div key={label}><strong>{value}</strong><small>{label}</small></div>)}</div>}
    {activity&&!operation?.blocker&&<p role="status">{active?activityStatus(activity,config?.niche):'Automação pausada.'}</p>}
    {activity&&<div className="automation-activity-times">{([
     ['Última consulta',activity.last_search],
     ['Próxima busca',active&&!['searching','analyzing','preparing','stocked'].includes(activity.phase||'')?activity.next_search:null],
     ['Último envio aceito pelo aparelho',activity.last_sent],
    ] as const).map(([label,instant])=>instant&&<small key={label}>{label} {predictedTime(instant,schedule?.timezone||'America/Sao_Paulo',schedule?.server_time||new Date().toISOString())}</small>)}</div>}
   </section>}
   <section className="panel operation-queue"><div className="section-heading queue-header">
    <div><h2>{history?'Histórico de envios':'Próximas ofertas'}</h2>{!automation&&!history&&!!pending.length&&<small>{pending.length} {jobCursor?'ofertas listadas':pending.length===1?'oferta na fila':'ofertas na fila'}</small>}</div>
    {!history&&workspace.role!=='reader'&&<div className="queue-header-actions">
     <button type="button" className="secondary operation-pill" disabled={busy||preparing||!group||pending.filter(canReorder).length<2} onClick={()=>run(()=>reorder())}><LucideIcon name="shuffle"/> Embaralhar</button>
     <button type="button" className="queue-remove-button operation-pill" disabled={busy||!group||!pending.some(job=>['pending','review'].includes(job.state))} onClick={()=>run(openRemoval)}><LucideIcon name="trash2"/> Remover ofertas</button>
    </div>}
   </div>
    {group&&<button type="button" className="secondary" aria-expanded={showLogs} onClick={()=>setShowLogs(!showLogs)}>{showLogs?'Ocultar logs':'Ver logs'}</button>}
    {group&&showLogs&&<OperationalLogs key={group} root={root} initialGroup={group}/>}
    {!automation&&!history&&batch?.state==='complete'&&batch.releasedCount===0&&<p role="status">Nenhuma oferta ficou elegível. Confira a conexão e as ofertas que precisam de revisão.</p>}
    {!automation&&!history&&batch?.state==='aborted'&&<p role="status">A preparação do lote foi interrompida. Inicie o envio para tentar novamente.</p>}
    {automation&&activity?.reasons&&Object.keys(activity.reasons).length>0&&<details><summary>Por que alguns produtos não entraram na fila?</summary><ul>{Object.entries(activity.reasons).map(([reason,n])=><li key={reason}>{reason} · {n}</li>)}</ul></details>}
    {!history&&!handoff&&schedule&&forecast&&<QueueForecast schedule={schedule} offset={forecast.offset}/>}
    {displayed.map(j=><div className="queue-entry" key={j.id}>
     <article className="operating-product" data-next={schedule?.next_id===j.id}><ProductPhoto src={j.snapshot.photo_asset?'/api/v1'+root+'/media/'+j.snapshot.photo_asset:null} name={j.snapshot.name}/><div className="operating-product-body">
     <strong className="queue-product-title" title={j.snapshot.name}>{j.snapshot.name}</strong>
     <small><b className="queue-product-price">{money(j.snapshot.price_cents)}</b> · {j.origin==='manual_scout'?'Garimpo manual':j.origin==='auto_scout'?'Garimpo automático':j.origin==='manual_link'?'Link manual':'Origem não registrada'}</small>
     {j.state==='review'&&j.error&&<small>{j.error}</small>}
     {!history&&automation&&schedule?.advance_blockers?.[j.id]&&<small>{schedule.advance_blockers[j.id]}</small>}
     </div><div className="queue-product-controls">
     <div className="queue-product-timing"><small className="offers-accent">{j.removedFromQueue?'Removida da fila':j.state==='running'?'Enviando':j.state==='review'&&!j.error?'Pronta para iniciar':labels[j.state]||j.state}</small>
     {!history&&schedule?.slots[j.id]&&<time dateTime={schedule.slots[j.id]}>Previsto {predictedTime(schedule.slots[j.id],schedule.timezone,schedule.server_time)}</time>}</div>
     <div className="queue-product-actions">
     {!history&&owner&&!automation&&['pending','review'].includes(j.state)&&<div className="queue-send-control">
      <button type="button" className="secondary operation-pill queue-expedite" disabled={busy||Boolean(expediteBlocker(j))}
       aria-describedby={expediteBlocker(j)?'advance-'+j.id:undefined} onClick={()=>run(()=>expedite(j.id))}><LucideIcon name="send"/> Enviar agora</button>
      {expediteBlocker(j)&&<small id={'advance-'+j.id}>{expediteBlocker(j)}</small>}
     </div>}
     {!history&&owner&&automation&&schedule?.next_id===j.id&&<button className="primary queue-expedite" disabled={busy||!schedule.advance_ids.includes(j.id)} onClick={()=>run(()=>expedite(j.id))}>Enviar agora</button>}
     {!history&&workspace.role!=='reader'&&['pending','review'].includes(j.state)&&<details className="operation-menu"><summary aria-label="Ações da oferta">⋯</summary><div className="row-actions">
      <button className="text-button" onClick={()=>setEditing(j)}>Editar mensagem</button>
      {owner&&automation&&schedule?.next_id!==j.id&&schedule?.advance_ids.includes(j.id)&&<button className="text-button" disabled={busy} onClick={()=>run(()=>expedite(j.id))}>Enviar agora</button>}
      <button className="text-button" disabled={busy||!canReorder(j)} onClick={()=>run(()=>reorder(j.id))}>Priorizar</button>
      <button className="text-button" disabled={busy} onClick={()=>run(()=>removeFromQueue([j.id]))}>Retirar</button>
     </div></details>}
    </div></div></article></div>)}
    {!group&&<p>Escolha um grupo para abrir sua fila.</p>}{group&&!displayed.length&&<p>{history?'Nenhum envio neste histórico.':'A fila deste grupo está vazia.'}</p>}
    {jobCursor&&<button className="secondary" onClick={()=>run(()=>queue(jobCursor))}>Carregar mais</button>}

    {editing&&<form onSubmit={e=>{e.preventDefault();run(async()=>{await offerApi(root+'/distribution/'+editing.id,'PATCH',{expected_fence:editing.fence,message:editing.message});setEditing(null);await queue()})}}><label>Mensagem pendente<textarea rows={6} required maxLength={3000} value={editing.message} onChange={e=>setEditing({...editing,message:e.target.value})}/></label><button className="primary" disabled={busy}>Salvar mensagem</button><button type="button" className="secondary" onClick={()=>setEditing(null)}>Fechar</button></form>}
   </section>
   {removal?.group===group&&<QueueRemovalDialog items={removal.items} root={root} busy={busy} error={removalError}
    onClose={()=>setRemoval(null)} onRemove={ids=>void run(async()=>{setRemovalError('');try{await removeFromQueue(ids)}catch(error){setRemovalError(errorMessage(error))}})}/>}
          {automation&&!history&&recent.length>0&&<details className="panel"><summary>Histórico recente</summary>{recent.slice(0,5).map(job=><article className="operating-product" key={job.id}><ProductPhoto src={job.snapshot.photo_asset?'/api/v1'+root+'/media/'+job.snapshot.photo_asset:null} name={job.snapshot.name}/><div><strong>{job.snapshot.name}</strong><p>{job.state==='review'?job.error||'Revisão preservada':labels[job.state]||job.state}</p></div></article>)}</details>}
  </>}
 </div>
}
import {CoverageIndicator,type Coverage} from './smartflow'
