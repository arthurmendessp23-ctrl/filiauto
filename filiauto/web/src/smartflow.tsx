import {useEffect,useState} from 'react'
import {api,errorMessage,money,type Offer} from './api'
import {GroupAvatar,useGroupIdentity} from './groups_simple'
import {predictedTime,type Schedule} from './queue_forecast'
import {Icon,PageHeading,ProductPhoto} from './ui'
import './smartflow.css'

type Group={id:string;name:string;active:boolean}
type Activity={found:number;matched:number|null;eligible:number;prepared:number|null;queued:number;sent:number;simulated:number;
 last_at:string|null;last_sent:string|null;last_search?:string;next_search:string|null;phase:string;
 coverage?:Coverage;catalogue_error?:{kind:string;code?:number;category?:string};
 integration_capacity?:{status:string;slots:number;retry_at?:string};
 last:Record<string,number>;reasons:Record<string,number>}
export type Coverage={ready:number;minutes:number;minimum_minutes:number;target_minutes:number;critical_minutes:number;average_refill_seconds:number|null;next_publication:string|null}
type Worker={status:string;heartbeat:string|null}
type Health={backend:string;database:string;scout:Worker;dispatch:Worker;shopee?:string;whatsapp?:string;pending?:number;overdue?:number}
type Event={id:string;code:string;level:string;at:string;message:string;offer?:string;job?:string;automation?:string;correlation?:string;
 details:Record<string,string|number|boolean>}
type Task={id:string;offerId:string;state:string;snapshot:Offer}
type Snapshot={activity?:Activity;health?:Health;schedule?:Schedule;events?:Event[];jobs?:Task[]}

const labels:Record<string,string>={
 responding:'Respondendo',ready:'Respondendo',busy:'Em andamento',idle:'Ocioso',unavailable:'Indisponível',
 stalled:'Travado',storage_error:'Falha no banco',verified:'Acesso verificado',configured:'Aguardando validação',
 not_configured:'Não configurada',connected:'Conectado',disconnected:'Desconectado',simulation:'Simulação',
 not_authorized:'Envio sem autorização',not_scheduled:'Agendamento indisponível',no_group:'Grupo indisponível',
 read_only:'Conta sem permissão no grupo',permission_unverified:'Permissão ainda não confirmada',transport_unavailable:'Transporte indisponível',
 inventory_unavailable:'Lista de grupos indisponível',connecting:'Conectando',reconnecting:'Reconectando',syncing:'Sincronizando',
 waiting_worker:'Sem confirmação recente do transporte',scheduled:'Agendada',run_quota:'Limite do plano atingido',
 window:'Aguardando horário',paused:'Pausada',pending:'Na fila',running:'Processando',sending:'Enviando',
 empty:'Aguardando produtos',waiting:'Aguardando nova rodada',searching:'Buscando produtos',analyzing:'Analisando produtos',
 preparing:'Validando ofertas',refilling:'Abastecendo a fila',stocked:'Fila abastecida',quota:'Limite de consultas atingido',
 shopee_rate:'Limitação da Shopee',shopee_busy:'Aguardando consulta à Shopee',catalogue_error:'Falha no catálogo',
 photo_missing:'Anúncio sem foto disponível',photo_expired:'URL da imagem expirada',photo_invalid:'Arquivo de imagem inválido',
 photo_unavailable:'Imagem indisponível',product_quality:'Critérios de qualidade não atendidos',
 product_repetition:'Semelhança com outras ofertas deste grupo',product_niche:'Produto fora do nicho',
 product_unconfirmed:'Dados do produto não confirmados',queue_rejected:'Fila recusou a oferta preparada',
 candidate_invalid:'Dados do candidato inválidos',waiting_transport:'Aguardando tentativa anterior',
 no_slot:'Sem horário antes do vencimento',price_verification:'Aguardando confirmação de preço',
 plan_quota:'Limite do plano atingido',error:'Falha registrada',unknown:'Resultado incerto',
 ai_completed:'IA aplicada',ai_reserve:'IA alternativa aplicada',ai_cache:'Resultado da IA reutilizado',
 ai_native:'Motor nativo · sem IA',ai_fallback:'Motor nativo após tentativa de IA',ai_no_candidates:'Nenhum candidato precisou de IA',
}
const known=(value?:string)=>value?labels[value]||value.replaceAll('_',' '):'Sem informação'
const date=(value?:string|null)=>value?new Date(value).toLocaleString('pt-BR',{dateStyle:'short',timeStyle:'short'}):'—'
const address=(id:string,view='smartflow')=>'/app?'+new URLSearchParams({area:'automations',group:id,view})
const counts:Record<string,string>={found:'Encontrados',matched:'Compatíveis',eligible:'Elegíveis para conferência',
 prepared:'Preparados',queued:'Na fila nesta rodada',duplicates:'Duplicados',rejected:'Rejeitados',errors:'Falhas'}
const stages=new Set(['scout_started','scout_response','scout_finished','scout_wait','candidate_review','candidate_rejected',
 'candidate_prepared','candidate_enqueue_failed','offer_photo_failure','offer_photo_ready','queued','timing','waiting_connection',
 'reserved','dispatch_requested','simulated','sent','rejected','uncertain','recovered','database_error','access_denied','offer_media_unconfirmed',
 'scout_ai','ai_requested','message_ai'])

export function CoverageIndicator({coverage,phase}:{coverage:Coverage;phase?:string}){
 const searching=['searching','analyzing','preparing'].includes(phase||'')
 const state=coverage.minutes<=coverage.critical_minutes?'critical':coverage.minutes<=coverage.minimum_minutes?'attention':'normal'
 return <div className="queue-coverage" data-coverage={state}>
  <div className="section-heading"><strong>{coverage.ready} {coverage.ready===1?'oferta pronta':'ofertas prontas'}</strong>
   <span>{coverage.minutes} min de cobertura estimada</span></div>
  <progress value={Math.min(coverage.minutes,coverage.target_minutes)} max={coverage.target_minutes} aria-label="Cobertura da fila"/>
  <small>Atenção em {coverage.minimum_minutes} min · Meta de {coverage.target_minutes} min</small>
  {searching&&<p>Buscando novas ofertas para manter sua fila abastecida.</p>}
  {phase==='empty'&&<p>A última rodada terminou sem novas ofertas aptas.</p>}
 </div>
}

const blocked=new Set(['error','catalogue_error','plan_quota','run_quota','shopee_rate','disconnected'])
const aiOutcomes:Record<string,string>={budget_or_policy:'Guardas de orçamento, acesso ou frequência',
 invalid_output:'Resposta recusada na validação',rate:'Provedor limitou a consulta',
 http:'Provedor devolveu erro',timeout:'Tempo de resposta expirado',unavailable:'Provedor indisponível'}

function GroupName({root,group}:{root:string;group:Group}){
 const identity=useGroupIdentity(root,group.id)
 const name=identity?.name||group.name
 return <div className="smartflow-identity"><GroupAvatar root={root} id={group.id} name={name} hasPhoto={identity?.has_photo}/><div>
  <strong>{name}</strong><small>{group.active?'Em andamento':'Pausada'}</small>
 </div></div>
}

export function SmartFlowDashboard({root,groups}:{root:string;groups:Group[]}){
 const [selected,setSelected]=useState('')
 const group=groups.find(row=>row.id===selected)||groups[0]
 return <section className="panel smartflow" aria-labelledby="smartflow-overview">
  <header className="section-heading"><div><h2 id="smartflow-overview"><Icon name="automations"/> SmartFlow</h2><p>Sua operação, do garimpo à publicação.</p></div></header>
  {group?<><label>Grupo <select value={group.id} onChange={e=>setSelected(e.target.value)}>{groups.map(row=>
   <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
   <SmartFlowGroup key={root+group.id} root={root} group={group} compact/>
  </>:<p>Cadastre uma automação para acompanhar suas ofertas aqui.</p>}
 </section>
}

export function SmartFlowGroup({root,group,compact=false}:{root:string;group:Group;compact?:boolean}){
 const [data,setData]=useState<Snapshot>({})
 const [reload,setReload]=useState(0),[notice,setNotice]=useState(''),[busy,setBusy]=useState(true)
 const [more,setMore]=useState<string|null>(null)
 const [expanded,setExpanded]=useState<Event[]>([])
 const [reading,setReading]=useState(false)
 const did=group.id
 const logs=root+'/operational-logs?'+new URLSearchParams({group:did,hours:'24'})
 useEffect(()=>{
  const controller=new AbortController()
  const get=<T,>(path:string)=>api<T>(path,'GET',undefined,AbortSignal.any([controller.signal,AbortSignal.timeout(15000)]))
  setBusy(true);setNotice('');setExpanded([])
  Promise.allSettled([
   get<Activity>(root+'/groups/'+did+'/activity'),
   get<Health>(root+'/operational-diagnostics?'+new URLSearchParams({group:did})),
   get<Schedule>(root+'/distribution/schedule?'+new URLSearchParams({destination_id:did,workflow:'automated'})),
   compact?null:get<{items:Event[];next_cursor:string|null}>(logs),
   compact?null:get<{items:Task[]}>(root+'/distribution?'+new URLSearchParams({destination_id:did,workflow:'automated',upcoming:'true'})),
  ]).then(([activity,health,schedule,events,jobs])=>{
   if(controller.signal.aborted)return
   setData({activity:activity.status==='fulfilled'?activity.value:undefined,health:health.status==='fulfilled'?health.value:undefined,
    schedule:schedule.status==='fulfilled'?schedule.value:undefined,events:events.status==='fulfilled'?events.value?.items:undefined,
    jobs:jobs.status==='fulfilled'?jobs.value?.items:undefined})
   setMore(events.status==='fulfilled'?events.value?.next_cursor||null:null)
   if([activity,health,schedule,events,jobs].some(result=>result.status==='rejected'))setNotice('Parte dos dados está indisponível. Atualize para tentar novamente.')
   setBusy(false)
  })
  return()=>controller.abort()
 },[root,did,logs,compact,reload])
 const {activity,health,schedule,jobs}=data
 const events=[...data.events||[],...expanded].filter(event=>event.automation&&stages.has(event.code))
 const next=schedule?.next_id?schedule.slots[schedule.next_id]:null
 const forecast=next&&schedule?predictedTime(next,schedule.timezone,schedule.server_time):null
 const revision=activity?.last_at
 const issues=[health?.database==='unavailable'?'Banco indisponível':null,
  health?.scout&&!['busy','idle'].includes(health.scout.status)?'Garimpo '+known(health.scout.status).toLowerCase():null,
  health?.dispatch&&!['busy','idle'].includes(health.dispatch.status)?'Publicação '+known(health.dispatch.status).toLowerCase():null,
  health?.whatsapp&&!['simulation','connected'].includes(health.whatsapp)?known(health.whatsapp):null]
  .filter(Boolean)
 const figures=[['Encontradas',revision?activity?.found:null],['Elegíveis',revision?activity?.eligible:null],['Preparadas',activity?.prepared],
  ['Pendentes',activity?.queued],['Aceitas pelo aparelho',activity?.sent]]
 return <div className={'smartflow '+(compact?'smartflow-compact':'panel')} aria-busy={busy}>
  {!compact&&<PageHeading icon="automations" title="SmartFlow" description="Acompanhe cada etapa da sua operação."/>}
  <div className="section-heading"><GroupName root={root} group={group}/><div className="row-actions">
   {compact?<a className="secondary inline" href={address(did)}>Ver SmartFlow</a>:<button className="secondary" disabled={busy||reading} onClick={()=>setReload(n=>n+1)}>Atualizar</button>}
  </div></div>
  {notice&&<p className="feedback" role="status">{notice}</p>}
  {busy&&<p role="status">Consultando operação…</p>}
  <dl className="smartflow-counts">{figures.map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value??'—'}</dd></div>)}</dl>
  {activity?.coverage&&<CoverageIndicator coverage={activity.coverage} phase={activity.phase}/>}
  <div className="smartflow-status"><span>WhatsApp <strong>{known(health?.whatsapp)}</strong></span>
   <span>Último aceite <strong>{date(activity?.last_sent)}</strong></span><span>Próximo envio estimado <strong>{forecast||known(schedule?.status)}</strong></span></div>
  {!!issues.length&&<p className="smartflow-warning">{issues.join(' · ')}</p>}
  {activity&&blocked.has(activity.phase)&&<p className="smartflow-warning">Não foi possível repor a fila: {known(activity.phase).toLowerCase()}
   {activity.phase==='catalogue_error'&&activity.catalogue_error?.code?' · código '+activity.catalogue_error.code:''}
   {activity.phase==='catalogue_error'&&activity.catalogue_error?.category==='system_error'?' · erro interno informado pela Shopee':''}.</p>}
  {!compact&&<>
   <section className="smartflow-section"><h2>Última rodada</h2>
    {revision?<><p>{date(revision)} · {known(activity.phase)} · Próxima pesquisa {date(activity.next_search)}</p>
     <dl className="smartflow-counts">{Object.entries({matched:activity.matched,eligible:activity.eligible,prepared:activity.prepared,...activity.last}).filter(([key])=>counts[key]).map(([key,value])=>
      <div key={key}><dt>{counts[key]}</dt><dd>{value??'—'}</dd></div>)}</dl>
     <p className="muted">Elegibilidade inicia a conferência. Fotos, dados comerciais e regras da fila ainda podem impedir a inclusão.</p>
     <p className="muted">Última consulta ao catálogo {date(activity.last_search)}
      {activity.coverage?.average_refill_seconds!=null?' · Tempo médio até repor '+activity.coverage.average_refill_seconds+' s':''}</p>
     {activity.integration_capacity&&<p className="muted">{activity.integration_capacity.status==='available'
      ?'Capacidade local de consulta disponível agora · '+activity.integration_capacity.slots
      :known(activity.integration_capacity.status)+(activity.integration_capacity.retry_at?' até '+date(activity.integration_capacity.retry_at):'')}</p>}
     {Object.keys(activity.reasons).length>0&&<ul>{Object.entries(activity.reasons).map(([reason,value])=><li key={reason}>{reason} · {value}</li>)}</ul>}
    </>:<p>Nenhuma rodada registrada.</p>}
   </section>
   <section className="smartflow-section"><h2>Próximas publicações</h2>
    <p className="muted">Horários estimados pelo agendador. O aceite pelo aparelho não comprova entrega.</p>
    {jobs?.length?jobs.slice(0,8).map(job=>{
     const slot=schedule?.slots[job.id]
     const queued=events.find(event=>event.job===job.id&&event.code==='queued')
     const proof=queued?.correlation&&events.find(event=>event.offer===job.offerId&&event.code==='candidate_prepared'&&event.correlation===queued.correlation)
     return <article key={job.id} className="smartflow-product">
      <ProductPhoto name={job.snapshot.name} src={job.snapshot.photo_asset?'/api/v1'+root+'/media/'+job.snapshot.photo_asset:null}/>
      <div><strong>{job.snapshot.name}</strong><p>{money(job.snapshot.price_cents)} · {known(job.state)} · {slot&&schedule?predictedTime(slot,schedule.timezone,schedule.server_time):'Sem horário estimado'}</p>
       <details><summary>Por que esta oferta?</summary>{proof?<p>Produto compatível com o nicho e os filtros, com dados comerciais e foto validados.
        {typeof proof.details.diversity_score==='number'&&<> Variedade {proof.details.diversity_score}/100 no grupo.</>}
        {typeof proof.details.price_change_percent==='number'?<> {proof.details.price_change_percent===0?'Preço estável':
         (proof.details.price_change_percent>0?'Queda de ':'Aumento de ')+Math.abs(proof.details.price_change_percent).toLocaleString('pt-BR')+'%'} em relação à última observação comparável.</>:
         <> Histórico comparável insuficiente para informar variação.</>} Estoque não confirmado pelo catálogo de afiliados.</p>:<p>A fila registrou esta oferta. A avaliação detalhada não consta nos eventos carregados.</p>}</details>
      </div>
     </article>
    }):<p>{jobs?'Nenhuma publicação pendente neste grupo.':'Fila indisponível.'}</p>}
    <a href={address(did,'queue')}>Abrir fila</a>
   </section>
   <section className="smartflow-section"><h2>Linha do tempo</h2><p className="muted">Últimas 24 horas · eventos registrados pelo Filiauto</p>
    {events.length?<ol className="smartflow-timeline">{events.map(event=>
     <li data-level={event.level} key={event.id}><div><strong>{event.message}</strong><time dateTime={event.at}>{date(event.at)}</time></div>
      <small>{event.level==='success'?'Concluído':event.level==='error'?'Erro':event.code==='uncertain'?'Bloqueado':event.level==='warning'?'Aguardando / bloqueado':'Em andamento'}
       {typeof event.details.reason==='string'&&' · '+known(event.details.reason)}</small>
      {event.details.task&&<p className="muted">{event.details.task==='copy'?'Mensagem':'Classificação'}
       {event.details.provider?' · '+String(event.details.provider).toUpperCase():''}{event.details.model?' / '+event.details.model:''}
       {typeof event.details.input_tokens==='number'&&typeof event.details.output_tokens==='number'?' · '+event.details.input_tokens+' + '+event.details.output_tokens+' tokens':''}
       {typeof event.details.elapsed_ms==='number'?' · '+event.details.elapsed_ms+' ms':''}
       {typeof event.details.cache_hits==='number'&&event.details.cache_hits>0?' · '+event.details.cache_hits+' em cache':''}
       {aiOutcomes[String(event.details.outcome)]?' · '+aiOutcomes[String(event.details.outcome)]:''}
       {typeof event.details.provider_code==='number'?' · HTTP '+event.details.provider_code:''}</p>}
      {Object.entries(counts).some(([key])=>typeof event.details[key]==='number')&&<small>
       {Object.entries(counts).filter(([key])=>typeof event.details[key]==='number').map(([key,label])=>label+' '+event.details[key]).join(' · ')}
      </small>}
      {event.correlation&&<small>Execução <code>{event.correlation}</code></small>}
     </li>)}</ol>:<p>Nenhum evento disponível.</p>}
    {more&&<button className="secondary" disabled={reading||busy} onClick={async()=>{
     setReading(true)
     try{
      const page=await api<{items:Event[];next_cursor:string|null}>(logs+'&before='+encodeURIComponent(more),'GET',undefined,AbortSignal.timeout(15000))
      setExpanded(page.items);setMore(page.next_cursor)
     }catch(error){setNotice(errorMessage(error))}finally{setReading(false)}
    }}>Ver eventos anteriores</button>}
   </section>
   <details className="smartflow-section"><summary>Diagnóstico da automação</summary>
    <dl className="smartflow-counts">
     {[['Backend',known(health?.backend)],['Banco',known(health?.database)],['Shopee',known(health?.shopee)],
      ['Garimpo e preparação',known(health?.scout?.status)],['Publicação',known(health?.dispatch?.status)],
      ['Agendamento',known(schedule?.status)],['Pendentes no grupo',health?.pending??'—'],['Atrasadas no grupo',health?.overdue??'—']].map(([label,value])=>
       <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl><p>Últimos sinais do worker · Garimpo {date(health?.scout?.heartbeat)} · Publicação {date(health?.dispatch?.heartbeat)}.</p>
    <p>Simulações concluídas neste grupo · {activity?.simulated??'—'}</p>
    <a href={address(did,'logs')}>Ver logs operacionais</a>
   </details>
  </>}
 </div>
}
