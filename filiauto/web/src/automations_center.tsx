import {useEffect,useRef,useState} from 'react'
import {ApiError,api,errorMessage,money,type Workspace} from './api'
import {GroupAvatar,useGroupIdentity} from './groups_simple'
import {OffersOperating} from './offers_operating'
import {OperationalLogs} from './operational_logs'
import {QueueForecast,type Schedule} from './queue_forecast'
import {ScoutFilters,scoutOrderLabel,scoutPayload,type ScoutCriteria} from './scout_filters'
import {TutorialButton} from './tutorials'
import {SmartFlowGroup} from './smartflow'
import './automations_center.css'

type Preferences = {
 niche:string; minimum_cents:number; maximum_cents:number; minimum_rate_percent:number
 minimum_discount_percent:number; minimum_commission_cents:number; order:string; interval_minutes:number
 start:string; end:string; all_day?:boolean; image:boolean
}
type Routine = {
 id:string; name:string; revision:string; channel:string; mode:string; registered:boolean
 settings?:Preferences; template?:string|null; pending?:number; sent?:number; simulated?:number
}
type Editor = {group:Routine; criteria:ScoutCriteria; interval:number; start:string; end:string; allDay:boolean; commission:string; discount:string; template:string}
type RoutineAction = 'start'|'pause'|'remove'
const actions = {
 start:{label:'Iniciar selecionadas',done:'iniciadas',eligible:(row:Routine)=>row.mode!=='automated'},
 pause:{label:'Pausar selecionadas',done:'pausadas',eligible:(row:Routine)=>row.mode==='automated'},
 remove:{label:'Excluir selecionadas',done:'excluídas',eligible:()=>true},
}
const address=(id:string,history=false)=>'/app?'+new URLSearchParams({area:'automations',group:id,...(history?{view:'history'}:{})})

function formFor(group:Routine,suggestedNiche:string):Editor {
 const saved=group.settings
 return {group,criteria:{niche:saved?.niche||suggestedNiche,minimum:saved?.minimum_cents?String(saved.minimum_cents/100):'',
  maximum:saved&&saved.maximum_cents<100000000?String(saved.maximum_cents/100):'',rate:saved?.minimum_rate_percent?String(saved.minimum_rate_percent):'',
  order:saved?.order||'relevance',discounted:Boolean(saved?.minimum_discount_percent)},
  interval:saved?.interval_minutes||30,start:saved?.start||'08:00',end:saved?.end||'22:00',allDay:Boolean(saved?.all_day),
  commission:saved?.minimum_commission_cents?String(saved.minimum_commission_cents/100):'',
  discount:saved?.minimum_discount_percent?String(saved.minimum_discount_percent):'',template:group.template||''}
}

function RoutineCard({row,root,owner,busy,checked,onSelect,edit,toggle,remove}:{
 row:Routine;root:string;owner:boolean;busy:boolean;checked:boolean;onSelect:()=>void;edit:()=>void;toggle:()=>void;remove:()=>void
}){
 const identity=useGroupIdentity(root,row.id,row.revision)
 const [forecast,setForecast]=useState<{schedule:Schedule;offset:number}|null>(null)
 const [blocker,setBlocker]=useState('')
 const active=row.mode==='automated'
 useEffect(()=>{
  if(!active){setForecast(null);setBlocker('');return}
  let alive=true,timer:number
  async function refresh(){
   const before=Date.now()
   try{
    const [schedule,status]=await Promise.all([
     api<Schedule>(root+'/distribution/schedule?'+new URLSearchParams({destination_id:row.id,workflow:'automated'}),'GET',undefined,AbortSignal.timeout(10000)),
     api<{blocker:string|null}>(root+'/groups/'+row.id+'/operation','GET',undefined,AbortSignal.timeout(10000)),
    ])
    if(alive){setForecast({schedule,offset:Date.parse(schedule.server_time)-(before+Date.now())/2});setBlocker(status.blocker||'')}
   }catch{if(alive)setBlocker('A previsão será atualizada na próxima consulta.')}
   finally{if(alive)timer=window.setTimeout(refresh,8000)}
  }
  void refresh()
  return()=>{alive=false;window.clearTimeout(timer)}
 },[root,row.id,row.revision,active])
 const name=identity?.name||row.name,prefs=row.settings
 if(!prefs)return null
 return <article className="panel automation-card" data-selected={checked}>
  <header className="automation-card-header">
   {owner&&<label className="automation-pick">
    <input type="checkbox" aria-label={'Selecionar '+name} checked={checked} disabled={busy} onChange={onSelect}/>
   </label>}
   <div className="automation-identity">
    <GroupAvatar root={root} id={row.id} name={name} hasPhoto={identity?.has_photo}/>
    <div><h2>{name}</h2><span className={active?'automation-live':'muted'}>{active?'● Em andamento':'● Pausada'}{row.channel==='simulation'?' · Simulação':''}</span></div>
   </div>
   <details className="operation-menu"><summary aria-label={'Ações de '+name}>⋯</summary><div className="row-actions">
    <a href={address(row.id)}>Visualizar fila</a><a href={address(row.id,true)}>Visualizar histórico</a>
    <a href={address(row.id)+'&view=logs'}>Ver logs</a>
    <a href={address(row.id)+'&view=smartflow'}>Ver SmartFlow</a>
    {owner&&<><button type="button" className="text-button" disabled={busy} onClick={edit}>Editar preferências</button>
     <button type="button" className="text-button" disabled={busy} onClick={remove}>Remover automação</button></>}
   </div></details>
  </header>
  <dl className="automation-facts">
   <div><dt>Nicho</dt><dd>{prefs.niche}</dd></div>
   <div><dt>Faixa de preço</dt><dd>{prefs.minimum_cents?money(prefs.minimum_cents):'Sem mínimo'} até {prefs.maximum_cents<100000000?money(prefs.maximum_cents):'sem máximo'}</dd></div>
   <div><dt>Prioridade</dt><dd>{scoutOrderLabel(prefs.order)}</dd></div>
   <div><dt>Frequência</dt><dd>A cada {prefs.interval_minutes} min</dd></div>
   <div><dt>Horário de publicação</dt><dd>{prefs.all_day?'24 horas':prefs.start+'–'+prefs.end}</dd></div>
   <div><dt>Ofertas pendentes</dt><dd>{row.pending??0}</dd></div>
   <div><dt>Ofertas enviadas</dt><dd>{row.sent??0}{Boolean(row.simulated)&&' · '+row.simulated+' simuladas'}</dd></div>
  </dl>
  {active&&(blocker?<p className="automation-wait" role="status">{blocker}</p>:forecast?<QueueForecast {...forecast}/>:<p className="automation-wait" role="status">Buscando previsão da próxima oferta…</p>)}
  {owner&&<button className={active?'secondary full operation-pill':'primary full operation-pill automation-action'} type="button" disabled={busy} onClick={toggle}>{active?'Pausar automação':'Iniciar automação'}</button>}
 </article>
}

export function AutomationsCenter({workspace,enabled,customMessages,suggestedNiche=''}:{
 workspace:Workspace;enabled:boolean;customMessages:boolean;suggestedNiche?:string
}){
 const root='/workspaces/'+workspace.tenant_id
 const [rows,setRows]=useState<Routine[]|null>(null),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
 const [adding,setAdding]=useState(false),[editor,setEditor]=useState<Editor|null>(null)
 const [restricted,setRestricted]=useState(false)
 const [selection,setSelection]=useState<string[]>([])
 const [batchErrors,setBatchErrors]=useState<{id:string;message:string}[]>([])
 const busyRef=useRef(false),loadSequence=useRef(0)
 const owner=workspace.role==='owner'
 const query=new URLSearchParams(location.search)
 const selected=query.get('group'),history=query.get('view')==='history'
 const showLogs=Boolean(selected&&query.get('view')==='logs')
 const showSmartFlow=query.get('view')==='smartflow'
 const access=enabled&&!restricted
 async function load(){
  const sequence=++loadSequence.current
  try{
   const result=await api<{items:Routine[]}>(root+'/group-automations','GET',undefined,AbortSignal.timeout(15000))
   if(sequence===loadSequence.current){
    setRows(result.items)
    setSelection(previous=>previous.filter(id=>result.items.some(row=>row.registered&&row.id===id)))
   }
  }
  catch(e){if(sequence!==loadSequence.current)return;if(e instanceof ApiError&&e.status===404)setRestricted(true);else throw e}
 }
 useEffect(()=>{
  setRestricted(false)
 },[root,enabled])
 useEffect(()=>{
  if(!access||showLogs)return
  let alive=true,timer:number
  async function refresh(){
   try{if(!busyRef.current)await load()}catch(e){if(alive&&!busyRef.current)setNotice(errorMessage(e))}
   finally{if(alive&&!showSmartFlow)timer=window.setTimeout(refresh,10000)}
  }
  void refresh()
  return()=>{alive=false;window.clearTimeout(timer)}
 },[root,access,selected,showLogs,showSmartFlow])
 async function run(action:()=>Promise<unknown>){
  if(busyRef.current)return
  busyRef.current=true
  ++loadSequence.current
  setBusy(true);setNotice('');setBatchErrors([])
  try{
   await action()
   try{await load()}catch{setNotice(previous=>[previous,'Atualize a página para conferir o estado dos grupos.'].filter(Boolean).join(' '))}
  }
  catch(e){setNotice(errorMessage(e))}
  finally{busyRef.current=false;setBusy(false)}
 }
 function applyAction(action:RoutineAction,row:Routine){
  const revision={expected_revision:row.revision}
  if(action==='remove')return api(root+'/group-automations/'+row.id+'/remove','POST',revision,AbortSignal.timeout(15000))
  return api(root+'/groups/'+row.id+'/operation','PUT',{
   ...revision,mode:action==='start'?'automated':'stopped',replace:action==='start'&&row.mode==='manual',
  },AbortSignal.timeout(15000))
 }
 function batch(action:RoutineAction,targets:Routine[]){
  const eligible=targets.filter(actions[action].eligible)
  if(!eligible.length)return
  if(action==='remove'&&!confirm(`Excluir ${eligible.length===1?'esta automação':eligible.length+' automações'}? Os grupos, as ofertas e o histórico serão mantidos.`))return
  const manual=eligible.filter(row=>row.mode==='manual').length
  if(action==='start'&&manual&&!confirm(`Pausar o envio manual em ${manual===1?'um grupo':manual+' grupos'} e iniciar a automação? As ofertas serão mantidas.`))return
  void run(async()=>{
   const completed:string[]=[],errors:{id:string;message:string}[]=[]
   for(const row of eligible){
    try{await applyAction(action,row);completed.push(row.id)}
    catch(error){errors.push({id:row.id,message:row.name+' — '+errorMessage(error)})}
   }
   setSelection(previous=>previous.filter(id=>!completed.includes(id)))
   setBatchErrors(errors)
   setNotice(`Automações ${actions[action].done}: ${completed.length} de ${eligible.length}.`)
  })
 }
 if(showLogs&&selected)return <><a href={address(selected)}>‹ Voltar à fila</a><OperationalLogs root={root} initialGroup={selected}/></>
 if(!access)return <><div className="tutorial-entry"><TutorialButton guide="automation"/></div><section className="panel"><h2>Automações <span className="tag">Pro</span></h2><p>Encontre ofertas e abasteça a fila de cada grupo com filtros e horários próprios.</p>{owner&&<a className="primary inline" href="/conta/assinatura">Ver Filiauto Pro</a>}</section></>
 if(selected&&!rows)return <p role="status">{notice||'Carregando automação…'}</p>
 if(selected&&!rows?.some(row=>row.id===selected&&row.registered))return <section className="panel"><p>Automação indisponível.</p><a href="/app?area=automations">Todas as automações</a></section>
 const smartGroup=showSmartFlow?rows?.find(row=>row.id===selected&&row.registered):undefined
 if(smartGroup)return <><div className="row-actions"><a href="/app?area=automations">‹ Automações</a><a href={address(smartGroup.id)}>Ver fila</a></div>
  <SmartFlowGroup key={root+smartGroup.id} root={root} group={{id:smartGroup.id,name:smartGroup.name,active:smartGroup.mode==='automated'}}/></>
 if(selected)return <><div className="row-actions"><a href="/app?area=automations">‹ Todas as automações</a><a href={address(selected,!history)}>{history?'Visualizar fila':'Visualizar histórico'}</a></div>
  <OffersOperating key={selected+history} workspace={workspace} initialTab="queue" automation fixedGroup={selected} initialHistory={history}/></>
 const registered=rows?.filter(row=>row.registered)||[]
 const available=rows?.filter(row=>!row.registered)||[]
 const active=registered.filter(row=>row.mode==='automated').length
 const picked=registered.filter(row=>selection.includes(row.id))
 const allPicked=registered.length>0&&picked.length===registered.length
 const stats=[['Automações',registered.length],['Em andamento',active],['Pausadas',registered.length-active]] as const
 return <div className="automations-center">
  <div className="tutorial-entry"><TutorialButton guide="automation"/></div>
  {notice&&<p className="feedback" role="status">{notice}</p>}
  {!!batchErrors.length&&<ul className="feedback automation-batch-errors" aria-label="Automações com erro">{batchErrors.map(error=><li key={error.id}>{error.message}</li>)}</ul>}
  {!rows?<p role="status">Carregando automações…</p>:<>
   <div className="automation-summary">{stats.map(([label,value])=><div className="panel" key={label}><strong>{value}</strong><span>{label}</span></div>)}</div>
   {owner&&!adding&&!editor&&<button type="button" className="primary full operation-pill automation-action" disabled={busy} onClick={()=>setAdding(true)}>＋ Adicionar automação</button>}
   {(adding||editor)&&<section className="panel automation-editor">
    <h2>{adding?'Adicionar automação':'Editar preferências'}</h2>
    {adding&&<label>Grupo de destino<select required value={editor?.group.id||''} onChange={e=>{
     const group=available.find(row=>row.id===e.target.value);setEditor(group?formFor(group,suggestedNiche):null)
    }}><option value="">Selecione um grupo</option>{available.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>}
    {adding&&!available.length&&<p>Todos os seus grupos já têm automação ou ainda não há grupos disponíveis. <a href="/app?area=destinations">Meus grupos</a></p>}
    {editor&&<form onSubmit={e=>{
     e.preventDefault()
     void run(async()=>{
      const {group,criteria,interval,start,end,allDay,commission,discount,template}=editor
      await api(root+'/group-automations/'+group.id,adding?'POST':'PUT',{
       ...scoutPayload(criteria),minimum_commission_cents:Math.round(Number(commission||0)*100),
       minimum_discount_percent:criteria.discounted?Number(discount||.01):0,interval_minutes:interval,start,end,all_day:allDay,image:true,
       expected_revision:group.revision,...(customMessages?{template:template.trim()}:{}),
      })
      setEditor(null);setAdding(false);setNotice(adding?'Automação criada e pausada.':'Preferências salvas.')
     })
    }}>
     <ScoutFilters value={editor.criteria} change={criteria=>setEditor({...editor,criteria})} requireNiche/>
     <div className="form-grid">
      <label>Comissão estimada mínima (R$)<input type="number" min="0" max="1000000" step=".01" value={editor.commission} onChange={e=>setEditor({...editor,commission:e.target.value})}/></label>
      {editor.criteria.discounted&&<label>Desconto mínimo (%)<input type="number" min=".01" max="100" step=".01" value={editor.discount} onChange={e=>setEditor({...editor,discount:e.target.value})}/></label>}
     </div>
     <label>Intervalo entre publicações<select value={editor.interval} onChange={e=>setEditor({...editor,interval:Number(e.target.value)})}>
      {[...new Set([5,10,15,30,60,120,editor.interval])].sort((a,b)=>a-b).map(n=><option value={n} key={n}>A cada {n} minutos</option>)}</select></label>
     <label className="check"><input type="checkbox" checked={editor.allDay} onChange={e=>setEditor({...editor,allDay:e.target.checked})}/>Permitir publicações 24 horas</label>
     {!editor.allDay&&<div className="form-grid">
      <label>Horário inicial<input type="time" required value={editor.start} onChange={e=>setEditor({...editor,start:e.target.value})}/></label>
      <label>Horário final<input type="time" required value={editor.end} onChange={e=>setEditor({...editor,end:e.target.value})}/></label>
     </div>}
     {customMessages&&<label>Modelo de mensagem<textarea rows={4} maxLength={2000} placeholder="Usar o modelo do grupo ou da operação" value={editor.template} onChange={e=>setEditor({...editor,template:e.target.value})}/><small>Para um modelo próprio, inclua {'{link}'}. Você também pode usar {'{nome}'} e {'{preco}'}.</small></label>}
     <p className="hint">Toda publicação automática inclui a fotografia do produto.</p>
     <button type="submit" className="primary" disabled={busy}>{adding?'Criar automação':'Salvar preferências'}</button>
    </form>}
    <button type="button" className="secondary" disabled={busy} onClick={()=>{setAdding(false);setEditor(null)}}>Cancelar</button>
   </section>}
   {!registered.length&&!adding&&<p className="empty">Adicione uma automação para escolher o grupo, o nicho e os horários.</p>}
   {owner&&registered.length>0&&<div className="panel automation-batch" role="group" aria-label="Ações em lote">
    <div className="automation-batch-heading">
     <label className="automation-select-all"><input type="checkbox" checked={allPicked} disabled={busy}
      ref={node=>{if(node)node.indeterminate=picked.length>0&&!allPicked}}
      onChange={()=>setSelection(allPicked?[]:registered.map(row=>row.id))}/>Selecionar todas</label>
     <span className="muted" role="status">{busy?'Processando…':picked.length+' de '+registered.length+' selecionadas'}</span>
    </div>
    <div className="automation-batch-actions">
     {(Object.keys(actions) as RoutineAction[]).map(action=><button type="button" key={action}
      className={action==='start'?'primary':'secondary'} data-danger={action==='remove'}
      disabled={busy||!picked.some(actions[action].eligible)} onClick={()=>batch(action,picked)}>{actions[action].label}</button>)}
     <button type="button" className="secondary" disabled={busy||!active} onClick={()=>batch('pause',registered)}>Pausar todas</button>
    </div>
   </div>}
   {registered.map(row=><RoutineCard key={row.id} row={row} root={root} owner={owner} busy={busy}
    checked={selection.includes(row.id)} onSelect={()=>setSelection(previous=>previous.includes(row.id)?previous.filter(id=>id!==row.id):[...previous,row.id])}
    edit={()=>{setAdding(false);setEditor(formFor(row,suggestedNiche));window.scrollTo(0,0)}}
    toggle={()=>{
     if(row.mode==='manual'&&!confirm('Pausar o envio manual deste grupo e iniciar a automação? As ofertas serão mantidas.'))return
     void run(()=>applyAction(row.mode==='automated'?'pause':'start',row))
    }}
    remove={()=>{if(confirm('Remover esta automação? O grupo, as ofertas e o histórico serão mantidos.'))void run(()=>applyAction('remove',row))}}/>)}
  </>}
 </div>
}
