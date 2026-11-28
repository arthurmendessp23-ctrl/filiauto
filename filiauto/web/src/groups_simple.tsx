import {useEffect,useState} from 'react'
import {api,errorMessage,type Workspace} from './api'
import {NicheSelect} from './niche_select'
import './groups_list.css'

type Config={connection_id:string;external_id:string;name:string;niche:string;consent:boolean;local_sending?:boolean;enabled?:boolean;prepared?:boolean;collect?:boolean|null}
type Row={id:string;name:string;revision:string;channel:string;groupConfig?:Config}
type Connection={id:string;name:string;number?:string;provider:string;status:string}
type Eligible={id:string;name:string;simulated:boolean}
type Identity={name:string;number:string|null;has_photo:boolean;connected:boolean;mode:string}

export function useGroupIdentity(root:string,id?:string,revision?:string){
 const [identity,setIdentity]=useState<Identity|null>(null)
 useEffect(()=>{
  setIdentity(null)
  if(!id)return
  let alive=true
  const update=()=>api<Identity>(root+'/groups/'+id+'/identity').then(value=>{if(alive)setIdentity(value)}).catch(()=>{})
  update()
  const timer=window.setInterval(update,30000)
  return()=>{alive=false;window.clearInterval(timer)}
 },[root,id,revision])
 return identity
}
export function GroupAvatar({root,id,name,hasPhoto}:{root:string;id:string;name:string;hasPhoto?:boolean}){
 const [broken,setBroken]=useState(false)
 useEffect(()=>setBroken(false),[root,id,hasPhoto])
 const initials=name.trim().split(/\s+/).slice(0,2).map(part=>part.charAt(0)).join('').toUpperCase()
 return <span className="group-list-avatar" aria-hidden="true">{hasPhoto&&!broken
  ?<img src={'/api/v1'+root+'/groups/'+id+'/avatar'} alt="" loading="lazy" onError={()=>setBroken(true)}/>
  :initials}</span>
}
function GroupRow({root,row,multiple,children}:{root:string;row:Row;multiple:boolean;children:React.ReactNode}){
 const identity=useGroupIdentity(root,row.id,row.revision)
 const name=identity?.name||row.name
 const mode=identity?.mode
 const status=mode==='automated'?'Automação ativa':mode==='manual'?'Envio manual ativo':mode==='conflict'?'Selecione um modo':'Parado'
 return <article className="group-list-row">
  <GroupAvatar root={root} id={row.id} name={name} hasPhoto={identity?.has_photo}/>
  <div><strong>{name}</strong><small>{status}{row.channel==='simulation'?' · Demonstração':identity?.connected?' · WhatsApp conectado':''}</small>
   {multiple&&identity?.number&&<small>{identity.number}</small>}
  </div>
  <details className="group-list-menu"><summary aria-label={'Ações de '+name}>⋯</summary><div>{children}</div></details>
 </article>
}

export function GroupsSimple({workspace,suggestedNiche=''}:{workspace:Workspace;suggestedNiche?:string}){
 const root='/workspaces/'+workspace.tenant_id
 const [rows,setRows]=useState<Row[]>([]),[connections,setConnections]=useState<Connection[]>([]),[eligible,setEligible]=useState<Eligible[]>([])
 const [editing,setEditing]=useState<Config|null>(null),[current,setCurrent]=useState<Row|null>(null),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
 const owner=workspace.role==='owner'
 async function load(){
  const items:Row[]=[]
  let before=''
  do{const page=await api<{items:Row[];next_cursor:string|null}>(root+'/destinations?status=active&before='+before);items.push(...page.items);before=page.next_cursor||''}while(before)
  setRows(items)
  if(owner)setConnections((await api<Connection[]>(root+'/channels')).filter(c=>c.provider==='simulation'||c.provider==='whatsapp_web'))
 }
 useEffect(()=>{load().catch(e=>setNotice(errorMessage(e)))},[root])
 useEffect(()=>{
  let active=true
  setEligible([])
  if(editing?.connection_id&&!current)api<{items:Eligible[]}>(root+'/channels/'+editing.connection_id+'/eligible-groups').then(r=>{if(active)setEligible(r.items)}).catch(e=>{if(active)setNotice(errorMessage(e))})
  return()=>{active=false}
 },[root,editing?.connection_id,current?.id])
 async function run(action:()=>Promise<void>){setBusy(true);setNotice('');try{await action();await load()}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}
 const real=connections.find(c=>c.id===editing?.connection_id)?.provider==='whatsapp_web'
 return <div className="offers-reference">
  <div className="section-heading"><h2>Grupos cadastrados</h2>{owner&&<button className="primary" onClick={()=>{setCurrent(null);setEditing({connection_id:new URLSearchParams(location.search).get('connection')||'',external_id:'',name:'',niche:suggestedNiche||'Variedades',consent:false})}}>Adicionar grupo</button>}</div>
  {notice&&<p role="status" className="feedback">{notice}</p>}
  {!rows.length&&<section className="panel"><p>Nenhum grupo cadastrado.</p><a href="/app?area=integrations">Conectar WhatsApp</a></section>}
  {!!rows.length&&<section className="panel group-list">{rows.map(row=><GroupRow root={root} row={row} multiple={connections.filter(c=>c.provider==='whatsapp_web').length>1} key={row.id}>
   <a className="secondary inline" href={'/app?area=automations&group='+row.id}>Configurar automação</a>
   {owner&&row.groupConfig&&<button className="secondary" onClick={()=>{setCurrent(row);setEditing({...row.groupConfig!})}}>Permissões do grupo</button>}
   {owner&&<button className="text-button" disabled={busy} onClick={()=>{if(confirm('Remover este grupo do Filiauto e pausar seus envios?'))run(async()=>{await api(root+'/groups/'+row.id,'DELETE');setNotice('Grupo removido. O histórico permanece salvo.')})}}>Remover</button>}
  </GroupRow>)}</section>}
  {editing&&<section className="panel"><h2>{current?'Permissões do grupo':'Novo grupo'}</h2><form onSubmit={e=>{e.preventDefault();run(async()=>{
   await api(root+'/groups'+(current?'/'+current.id:''),current?'PUT':'POST',{...editing,expected_revision:current?.revision||null})
   setEditing(null);setNotice('Grupo salvo.')
  })}}>
   {!current&&<><label>Conexão<select required value={editing.connection_id} onChange={e=>setEditing({...editing,connection_id:e.target.value,external_id:'',name:'',consent:false,local_sending:false})}><option value="">Selecione a conexão</option>{connections.map(c=><option value={c.id} key={c.id}>{c.number||c.name}</option>)}</select></label><label>Grupo<select required value={editing.external_id} onChange={e=>setEditing({...editing,external_id:e.target.value,name:eligible.find(g=>g.id===e.target.value)?.name.slice(0,120)||''})}><option value="">Selecione um grupo</option>{eligible.map(g=><option value={g.id} key={g.id}>{g.name}</option>)}</select></label></>}
   <label>Nome<input required minLength={2} maxLength={120} value={editing.name} onChange={e=>setEditing({...editing,name:e.target.value})}/></label>
   <NicheSelect required showGuide value={editing.niche} change={niche=>setEditing({...editing,niche})}/>
   {real&&<label className="check"><input type="checkbox" checked={!!editing.local_sending} onChange={e=>{const enabled=e.target.checked;setEditing({...editing,local_sending:enabled,consent:enabled,...(!enabled?{enabled:false,prepared:false,collect:false}:{})})}}/>Autorizo o Filiauto a publicar neste grupo real pelo WhatsApp Web local</label>}
   <div className="row-actions"><button className="primary" disabled={busy}>Salvar grupo</button><button type="button" className="secondary" onClick={()=>setEditing(null)}>Cancelar</button></div>
  </form></section>}
 </div>
}
