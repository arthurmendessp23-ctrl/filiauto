import {lazy,Suspense,useEffect,useState,useRef} from 'react'
import {api,ApiError,errorMessage,money,type Workspace} from './api'
const Imports=lazy(()=>import('./results').then(m=>({default:m.ResultsPanel})))
type Breakdown={label:string;orders:number;commission_cents:number|null}
type Report={coverage:string;totals:{orders:number|null;sales_cents?:number|null;commission_cents?:number|null};breakdowns:Record<string,Breakdown[]>;daily_utc:{day:string;commission_cents:number|null}[];operational:{real_publications:number|null;simulated?:number}}
type Dates={start:string;end:string}
const localDate=(date:Date)=>[String(date.getFullYear()).padStart(4,'0'),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-')
function recentDates(days:number):Dates {
 const end=new Date()
 const start=new Date(end)
 start.setDate(start.getDate()-days+1)
 return {start:localDate(start),end:localDate(end)}
}
const amount=(value:number|null|undefined)=>value==null?'—':money(value)
function Evolution({days}:{days:Report['daily_utc']}){
 const values=days.map(d=>d.commission_cents).filter((v):v is number=>v!==null),low=Math.min(0,...values),high=Math.max(1,...values),y=(v:number)=>190-(v-low)*170/(high-low),x=(i:number)=>20+i*560/Math.max(1,days.length-1)
 let path='';let previous=-2
 days.forEach((d,i)=>{if(d.commission_cents!==null){path+=`${previous===i-1?'L':'M'}${x(i)},${y(d.commission_cents)} `;previous=i}})
 return <section className="panel result-evolution"><h2>Evolução das comissões</h2>{values.length?<><svg viewBox="0 0 600 220" role="img" aria-label="Evolução das comissões informadas na origem, em UTC"><line x1="20" x2="580" y1={y(0)} y2={y(0)} stroke="var(--muted)" strokeDasharray="5 6" opacity=".45"/>{[.25,.5,.75].map(t=><line key={t} x1="20" x2="580" y1={20+t*170} y2={20+t*170} stroke="var(--line)" strokeDasharray="5 6"/>)}<defs><linearGradient id="commission-fill" x2="0" y2="1"><stop stopColor="#8b5cf6" stopOpacity=".35"/><stop offset="100%" stopColor="#8b5cf6" stopOpacity="0"/></linearGradient></defs>{path.trim().split(/(?=M)/).filter(segment=>segment.includes('L')).map(segment=>{const points=segment.match(/[ML][\d.]+,[\d.]+/g)||[];const first=points[0]?.slice(1).split(',')[0],last=points.at(-1)?.slice(1).split(',')[0];return <path key={segment} d={segment+` L${last},${y(0)} L${first},${y(0)} Z`} fill="url(#commission-fill)"/>})}<path d={path} fill="none" stroke="var(--accent)" strokeWidth="3.5" strokeLinejoin="round"/>{days.map((d,i)=>d.commission_cents!==null?<circle key={d.day} cx={x(i)} cy={y(d.commission_cents)} r="4" fill="var(--accent)"><title>{d.day+' · '+money(d.commission_cents)}</title></circle>:null)}</svg><div className="section-heading"><small>{days[0]?.day}</small><small>{days.at(-1)?.day}</small></div><details><summary>Ver valores por dia</summary>{days.map(d=><p key={d.day}>{d.day} · {d.commission_cents===null?'Não informado':money(d.commission_cents)}</p>)}</details></>:<p className="empty">Os dados do período aparecerão aqui.</p>}<small>Comissões informadas · datas UTC · valores ausentes não são tratados como zero.</small></section>
}
export function ResultsSimple({workspace,importsEnabled,reportsEnabled}:{workspace:Workspace;importsEnabled:boolean;reportsEnabled:boolean}){
 const root='/workspaces/'+workspace.tenant_id,[period,setPeriod]=useState('7'),[source,setSource]=useState<'shopee'|'csv'>('shopee'),[report,setReport]=useState<Report|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[importOpen,setImportOpen]=useState(false),generation=useRef(0)
 const [dates,setDates]=useState(()=>recentDates(7))
 const [draft,setDraft]=useState(dates)
 const [dateError,setDateError]=useState('')
 async function load(){
  const version=++generation.current
  setBusy(true);setError('');setReport(null)
  try{
   const start=new Date(dates.start+'T00:00:00')
   const end=new Date(dates.end+'T00:00:00')
   end.setDate(end.getDate()+1)
   const q=new URLSearchParams({start:start.toISOString(),end:end.toISOString()})
   for(let attempt=0;attempt<4&&generation.current===version;attempt++){
    try{
     const value=await api<Report>(root+'/results/'+(source==='shopee'?'shopee':'report')+'?'+q)
     if(generation.current===version)setReport(value)
     break
    }catch(e){
     if(!(e instanceof ApiError)||e.status!==503||attempt===3)throw e
     await new Promise(r=>setTimeout(r,1200))
    }
   }
  }catch(e){if(generation.current===version)setError(errorMessage(e))}
  finally{if(generation.current===version)setBusy(false)}
 }
 useEffect(()=>{if(reportsEnabled)load();return()=>{generation.current++}},[root,dates,source,reportsEnabled])
 function selectPeriod(value:string){
  setPeriod(value);setDateError('')
  if(value==='custom'){setDraft(dates);return}
  setDates(recentDates(Number(value)))
 }
 function applyDates(){
  const days=(Date.parse(draft.end)-Date.parse(draft.start))/86400000+1
  if(!Number.isFinite(days)||days<1||draft.end>localDate(new Date())){
   setDateError('Escolha datas válidas em ordem, até hoje.');return
  }
  if(days>30){setDateError('Escolha um intervalo de até 30 dias.');return}
  setDateError('')
  setDates({...draft})
 }
 const byStatus=report?.breakdowns.commission_status||[]
 const financial=(status:string)=>amount(byStatus.find(r=>r.label===status)?.commission_cents)
 const kpis=[
  [source==='shopee'?'Comissão estimada (pedidos concluídos)':'Comissões confirmadas no CSV',financial(source==='shopee'?'estimated':'confirmed')],
  ['Comissões pendentes',financial('pending')],
  ['Comissões informadas no período',amount(report?.totals.commission_cents)],
  ['Vendas',report?.totals.orders??'—'],
  ...(source==='csv'?[['Valor de vendas no CSV',amount(report?.totals.sales_cents)]]:[]),
  ['Ofertas divulgadas',report?.operational.real_publications??'—'],
 ]
 const top=[...(report?.breakdowns.name||[])].sort((a,b)=>b.orders-a.orders),maximum=Math.max(1,...top.map(p=>p.orders))
 return <div className="results-reference" aria-busy={busy}>
  <div className="section-heading">
   <label>Fonte<select value={source} onChange={e=>setSource(e.target.value==='csv'?'csv':'shopee')}><option value="shopee">Shopee</option><option value="csv">Importação CSV</option></select></label>
   <label>Período<select value={period} onChange={e=>selectPeriod(e.target.value)}>
    <option value="7">Últimos 7 dias</option><option value="14">Últimos 14 dias</option><option value="30">Últimos 30 dias</option><option value="custom">Personalizado</option>
   </select></label>
  </div>
  {period==='custom'&&<form className="panel" onSubmit={e=>{e.preventDefault();applyDates()}}>
   <div className="form-grid">
    <label>Data inicial<input type="date" required max={draft.end||localDate(new Date())} value={draft.start} onChange={e=>setDraft({...draft,start:e.target.value})}/></label>
    <label>Data final<input type="date" required min={draft.start} max={localDate(new Date())} value={draft.end} onChange={e=>setDraft({...draft,end:e.target.value})}/></label>
   </div>
   {dateError&&<p role="alert" className="error">{dateError}</p>}
   <button className="primary">Aplicar período</button>
  </form>}
  {error&&<p role="alert" className="error">{error} <button type="button" className="secondary" onClick={load}>Tentar novamente</button></p>}
  {report&&<p className="hint">Período consultado <strong>{dates.start.split('-').reverse().join('/')} a {dates.end.split('-').reverse().join('/')}</strong></p>}
  <div className="results-kpis">{kpis.map(([label,value])=><section key={label} className="panel"><span>{label}</span><strong>{busy?'…':value}</strong></section>)}</div>
  <Evolution days={report?.daily_utc||[]}/>
  <section className="panel">
   <h2>Produtos mais vendidos</h2>
   {top.length?top.map(p=><div className="result-ranking" key={p.label}><div className="section-heading"><span>{p.label.split(' · item ')[0]}</span><small>{p.orders} {p.orders===1?'venda':'vendas'}</small></div><div className="result-track"><span style={{width:100*p.orders/maximum+'%'}}/></div></div>):<p>Nenhum produto com vendas registradas neste período.</p>}
  </section>
  <p className="hint">
   {report?.coverage==='shopee'?'Conversões da sua conta Shopee.':report?.coverage==='shopee_partial'?'A Shopee retornou resultados parciais para o período.':report?.coverage==='partial_imported_test'?'Dados fictícios importados para teste.':report?.coverage==='partial_csv'?'Dados da sua importação Shopee. A cobertura pode ser parcial.':'Aguardando dados de conversão.'}
   {' '}{source==='shopee'?'A Shopee fornece comissões de conversões nesta consulta. Para ver valores confirmados na origem e valores de venda, use um CSV que inclua esses campos.':'Comissão confirmada na origem não comprova recebimento.'}
  </p>
  {!!report?.operational.simulated&&<small>{report.operational.simulated} publicações simuladas no período, separadas dos envios reais.</small>}
  {importsEnabled&&<details className="panel" onToggle={e=>{setImportOpen(e.currentTarget.open);if(!e.currentTarget.open&&reportsEnabled&&source==='csv')load()}}><summary>Importar resultados da Shopee</summary>{importOpen&&<Suspense fallback={<p>Abrindo importação…</p>}><Imports workspace={workspace} importsEnabled reportsEnabled={false} initialTab="conversions"/></Suspense>}</details>}
 </div>
}
