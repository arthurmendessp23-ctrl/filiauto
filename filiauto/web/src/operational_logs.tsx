import {useEffect,useState} from 'react'
import {api,errorMessage} from './api'
import './operational_logs.css'

type Event={id:string;at:string;level:string;service:string;message:string;code:string;operation:string;group?:string;automation?:string;offer?:string;job?:string;correlation?:string;details:Record<string,unknown>}
type Page={items:Event[];next_cursor:string|null;watermark:string|null}
type Diagnostics={backend:string;database:string;scout:{status:string;heartbeat?:string};dispatch:{status:string;heartbeat?:string};pending?:number;overdue?:number;shopee?:string;whatsapp?:string;retention_days?:number}
const severity:Record<string,string>={info:'Info',success:'Sucesso',warning:'Aviso',error:'Erro'}
const states:Record<string,string>={ready:'Respondendo',responding:'Respondendo',unavailable:'Indisponível',idle:'Ocioso',busy:'Processando',stalled:'Travado',storage_error:'Aguardando o banco de dados',connected:'Conectado',read_only:'Conta sem permissão de publicar',permission_unverified:'Permissão de publicação pendente',simulation:'Em simulação',verified:'Verificada em consulta',configured:'Configurada',not_configured:'Não configurada'}
const whatsappState:Record<string,string>={
  waiting_worker:'Transporte sem resposta',connecting:'Inicializando',syncing:'Autenticado · inicializando',
  reconnecting:'Reconectando',disconnected:'Desconectado',error:'Falha no transporte',auth_failure:'Falha de sessão',
  qr:'Aguardando QR Code',pairing:'Aguardando código',inventory_unavailable:'Lista de grupos indisponível',
  no_group:'Grupo indisponível nesta conexão',not_authorized:'Envio sem autorização',
  capacity:'Limite local de conexões',timeout:'Tempo de conexão encerrado',disconnecting:'Desconectando',
}
const stamp=(value:string)=>new Date(value).toLocaleString('pt-BR')

export function OperationalLogs({root,initialGroup='',admin=false}:{root:string;initialGroup?:string;admin?:boolean}){
 const [items,setItems]=useState<Event[]>([]),[cursor,setCursor]=useState<string|null>(null),[health,setHealth]=useState<Diagnostics|null>(null)
 const [search,setSearch]=useState(''),[group,setGroup]=useState(initialGroup),[automation,setAutomation]=useState('')
 const [operation,setOperation]=useState(''),[level,setLevel]=useState(''),[hours,setHours]=useState('24')
 const [notice,setNotice]=useState(''),[loaded,setLoaded]=useState(false),[loadingMore,setLoadingMore]=useState(false)
 const [retention,setRetention]=useState('')
 const path=root+'/operational-logs'
 const params=new URLSearchParams({group,automation,level,hours,search,...(admin?{operation}:{})}).toString()
 useEffect(()=>{
  let alive=true,poll:number
  const controller=new AbortController()
  setItems([]);setLoaded(false);setCursor(null)
  let head:string|undefined,initialized=false
  async function refresh(){
   try{
    const page=await api<Page>(path+'?'+params+(head?'&after='+head:''),'GET',undefined,controller.signal)
    if(!alive)return
    if(page.watermark)head=page.watermark
    if(!initialized){setItems(page.items);setCursor(page.next_cursor);initialized=true}
    else if(page.items.length)setItems(previous=>{
     const ids=new Set(page.items.map(event=>event.id))
     return [...page.items,...previous.filter(event=>!ids.has(event.id))].slice(0,500)
    })
    setLoaded(true)
   }catch(error){if(alive){setNotice(errorMessage(error));setLoaded(true)}}
   finally{if(alive)poll=window.setTimeout(refresh,5000)}
  }
  const start=window.setTimeout(refresh,search?350:0)
  return()=>{alive=false;controller.abort();window.clearTimeout(start);window.clearTimeout(poll)}
 },[path,params,search])
 useEffect(()=>{
  let alive=true,timer:number
  async function refresh(){
   try{
    const value=await api<Diagnostics>(root+'/operational-diagnostics?'+new URLSearchParams(admin?{}:{group}),'GET',undefined,AbortSignal.timeout(10000))
    if(alive){setHealth(value);if(value.retention_days)setRetention(previous=>previous||String(value.retention_days))}
   }catch{if(alive)setHealth(null)}
   finally{if(alive)timer=window.setTimeout(refresh,15000)}
  }
  void refresh()
  return()=>{alive=false;window.clearTimeout(timer)}
 },[root,group,admin])
 async function more(){
  if(!cursor||loadingMore)return
  setLoadingMore(true)
  try{
   const page=await api<Page>(path+'?'+params+'&before='+cursor)
   setItems(previous=>{const ids=new Set(previous.map(event=>event.id));return [...previous,...page.items.filter(event=>!ids.has(event.id))].slice(0,500)})
   setCursor(page.next_cursor)
  }catch(error){setNotice(errorMessage(error))}
  finally{setLoadingMore(false)}
 }
 async function copy(){
  try{await navigator.clipboard.writeText(items.map(event=>JSON.stringify(event)).join('\n'));setNotice('Logs exibidos copiados.')}
  catch(error){setNotice(errorMessage(error))}
 }
 const fields=health?[
  ['Backend',states[health.backend]],['Banco de dados',states[health.database]],
  ['Worker de garimpo',states[health.scout.status],health.scout.heartbeat],
  ['Worker de publicação',states[health.dispatch.status],health.dispatch.heartbeat],
  ...(health.shopee?[['Shopee',states[health.shopee]]]:[]),...(health.whatsapp?[['WhatsApp',whatsappState[health.whatsapp]||states[health.whatsapp]||'Indisponível']]:[]),
  ['Tarefas pendentes',health.pending],['Tarefas atrasadas',health.overdue],
 ]:[]
 return <section className="panel ops-logs">
  <div className="section-heading"><h2>Logs operacionais</h2><button type="button" className="secondary" disabled={!items.length} onClick={()=>void copy()}>Copiar logs</button></div>
  <details open><summary>Diagnóstico operacional</summary>
   {health?<dl className="ops-health">{fields.map(([label,value,heartbeat])=><div key={label}><dt>{label}</dt><dd>{value??'—'}{heartbeat&&<small>Último heartbeat {stamp(String(heartbeat))}</small>}</dd></div>)}</dl>:<p>Diagnóstico indisponível no momento.</p>}
   {admin&&health&&<form className="row-actions" onSubmit={event=>{event.preventDefault();void api<{days:number}>(root+'/operational-retention','PUT',{days:Number(retention)}).then(value=>setNotice('Retenção ajustada para '+value.days+' dias.')).catch(error=>setNotice(errorMessage(error)))}}>
    <label>Retenção em dias<input type="number" min="1" max="30" required value={retention} onChange={event=>setRetention(event.target.value)}/></label><button type="submit" className="secondary">Salvar retenção</button>
   </form>}
  </details>
  <div className="form-grid">
   <label>Pesquisar logs<input type="search" maxLength={120} value={search} onChange={event=>setSearch(event.target.value)}/></label>
   {admin&&<label>ID da operação<input value={operation} onChange={event=>setOperation(event.target.value.trim())}/></label>}
   <label>ID do grupo<input value={group} onChange={event=>setGroup(event.target.value.trim())}/></label>
   <label>ID da automação<input value={automation} onChange={event=>setAutomation(event.target.value.trim())}/></label>
   <label>Gravidade<select value={level} onChange={event=>setLevel(event.target.value)}><option value="">Todas</option>{Object.entries(severity).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
   <label>Período<select value={hours} onChange={event=>setHours(event.target.value)}><option value="1">Última hora</option><option value="24">Últimas 24 horas</option><option value="168">Últimos 7 dias</option><option value="720">Últimos 30 dias</option></select></label>
  </div>
  {notice&&<p role="status">{notice}</p>}
  {!loaded?<p role="status">Carregando eventos…</p>:!items.length&&<p>Nenhum evento encontrado nesta página.</p>}
  <ol className="ops-events">{items.map(event=><li key={event.id}><details>
   <summary><time dateTime={event.at}>{stamp(event.at)}</time><span className={'ops-level '+event.level}>{severity[event.level]}</span><span>{event.service}</span><strong>{event.message}</strong></summary>
   <pre>{JSON.stringify({codigo:event.code,operacao:event.operation,grupo:event.group,automacao:event.automation,oferta:event.offer,tarefa:event.job,correlacao:event.correlation,...event.details},null,2)}</pre>
  </details></li>)}</ol>
  {cursor&&items.length<500&&<button type="button" className="secondary" disabled={loadingMore} onClick={()=>void more()}>Eventos anteriores</button>}
 </section>
}
