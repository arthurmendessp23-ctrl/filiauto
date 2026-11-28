import {useEffect,useRef,useState} from 'react'
import {api,errorMessage,type Workspace} from './api'
import './message_preferences.css'

type Preference = {enabled:boolean;body:string|null;revision:number;default:string;inherited:string|null}
type Group = {id:string;name:string;groupConfig?:{image?:boolean}}
type GroupStyle = {style:string|null;revision:number;options:{id:string;name:string}[]}
const variables = [
 ['nome','Nome do produto'],['descricao','Descrição'],['preco','Preço atual'],
 ['preco_original','Preço original'],['desconto','Desconto'],['link','Link de afiliado'],
 ['chamada','Chamada promocional'],['cupom','Cupom'],
]

export function WhatsAppText({message}:{message:string}){
 return <div className="message-chat-text">{message.split(/(\*[^*\n]+\*|_[^_\n]+_|~[^~\n]+~|```[^`]+```)/g).map((part,index)=>{
   if(part.startsWith('```')&&part.endsWith('```')&&part.length>6)return <code key={index}>{part.slice(3,-3)}</code>
   if(part.length>2&&part[0]===part.at(-1)){
    if(part.startsWith('*'))return <strong key={index}>{part.slice(1,-1)}</strong>
    if(part.startsWith('_'))return <em key={index}>{part.slice(1,-1)}</em>
    if(part.startsWith('~'))return <s key={index}>{part.slice(1,-1)}</s>
   }
   return <span key={index}>{part}</span>
 })}</div>
}

function GroupMessageStyle({endpoint}:{endpoint:string}){
 const [state,setState]=useState<GroupStyle|null>(null),[style,setStyle]=useState('')
 const [notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
 useEffect(()=>{
  const controller=new AbortController()
  api<GroupStyle>(endpoint,'GET',undefined,controller.signal).then(value=>{
   if(!controller.signal.aborted){setState(value);setStyle(value.style||'')}
  }).catch(error=>{if(!controller.signal.aborted)setNotice(errorMessage(error))})
  return()=>controller.abort()
 },[endpoint])
 async function save(){
  if(!state)return
  setBusy(true);setNotice('')
  try{
   const saved=await api<Pick<GroupStyle,'style'|'revision'>>(endpoint,'PUT',{style:style||null,revision:state.revision})
   setState({...state,...saved});setNotice('Estilo salvo para este grupo.')
  }catch(error){setNotice(errorMessage(error))}
  finally{setBusy(false)}
 }
 return <div className="message-group-style">
  {state&&<><label>Estilo das mensagens deste grupo
   <select value={style} disabled={busy} onChange={event=>setStyle(event.target.value)}>
    <option value="">Herdar da operação</option>
    {state.options.map(option=><option key={option.id} value={option.id}>{option.name}</option>)}
   </select></label>
   <button type="button" className="secondary" disabled={busy||style===(state.style||'')} onClick={()=>void save()}>Salvar estilo do grupo</button>
   <small>Um modelo próprio salvo neste grupo tem prioridade sobre o estilo.</small></>}
  {notice&&<small role="status">{notice}</small>}
 </div>
}

export function MessagePreferences({workspace,preset}:{workspace:Workspace;preset?:string}){
 const root='/workspaces/'+workspace.tenant_id
 const [groups,setGroups]=useState<Group[]>([]),[group,setGroup]=useState('')
 const [settings,setSettings]=useState<Preference|null>(null),[draft,setDraft]=useState<string|null>(null)
 const [preview,setPreview]=useState(''),[warning,setWarning]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
 const [photo,setPhoto]=useState(true)
 const editor=useRef<HTMLTextAreaElement>(null)
 const endpoint=root+'/message-preference'
 const scope=endpoint+'?'+new URLSearchParams({group})
 useEffect(()=>{
  let active=true
  async function load(){
   const all:Group[]=[]
   let cursor=''
   do{
    const page: {items:Group[];next_cursor:string|null}=await api(root+'/destinations?'+new URLSearchParams({status:'active',before:cursor}))
    all.push(...page.items)
    cursor=page.next_cursor||''
   }while(cursor&&active)
   if(active)setGroups(all)
  }
  load().catch(error=>{if(active)setNotice(errorMessage(error))})
  return()=>{active=false}
 },[root])
 useEffect(()=>{
  let active=true
  setSettings(null);setPreview('');setWarning('');setNotice('')
  api<Preference>(scope).then(value=>{
   if(active){setSettings(value);setDraft(value.enabled&&!group&&preset?preset:value.body)}
  }).catch(error=>{if(active)setNotice(errorMessage(error))})
  return()=>{active=false}
 },[scope,group,preset])
 const body=draft??settings?.inherited??settings?.default??''
 useEffect(()=>{
  if(!settings?.enabled)return
  let active=true
  const timer=window.setTimeout(()=>{
   api<{message:string}>(endpoint+'/preview','POST',{body:draft??settings.inherited}).then(result=>{
    if(active){setPreview(result.message);setWarning('')}
   }).catch(error=>{if(active)setWarning(errorMessage(error))})
  },220)
  return()=>{active=false;window.clearTimeout(timer)}
 },[draft,settings,endpoint])
 function insert(token:string){
  const field=editor.current
  if(!field)return
  const start=field.selectionStart,end=field.selectionEnd
  setDraft(body.slice(0,start)+token+body.slice(end))
  requestAnimationFrame(()=>{field.focus();field.setSelectionRange(start+token.length,start+token.length)})
 }
 async function save(){
  if(!settings)return
  setBusy(true);setNotice('')
  try{
   const updated=await api<Preference>(scope,'PUT',{body:draft,revision:settings.revision})
   setSettings(updated);setDraft(updated.body);setNotice('Modelo salvo para os próximos envios.')
  }catch(error){setNotice(errorMessage(error))}
  finally{setBusy(false)}
 }
 if(!settings)return <section className="panel" role="status">{notice||'Carregando modelo…'}</section>
 if(!settings.enabled)return <section className="panel"><h2>Modelo de mensagem <span className="tag">Pro</span></h2><p>Você pode usar os estilos prontos na aba Inteligência artificial. O Pro permite editar e salvar seu próprio texto.</p><a className="primary inline" href="/conta/assinatura">Ver opções do Pro</a></section>
 const selected=groups.find(item=>item.id===group)
 return <section className="message-settings panel">
   <div className="section-heading"><h2>Modelo de mensagem</h2><span className="tag">Pro</span></div>
   <label>Aplicar modelo a<select value={group} disabled={busy} onChange={event=>{
    const id=event.target.value
    setGroup(id);setPhoto(id?Boolean(groups.find(item=>item.id===id)?.groupConfig?.image):true)
   }}><option value="">Padrão da operação</option>{groups.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
   {group&&<GroupMessageStyle key={group} endpoint={root+'/message-styles?'+new URLSearchParams({group})}/>}
   <div className="message-layout">
    <form onSubmit={event=>{event.preventDefault();void save()}}>
     <p>Insira variáveis na posição do cursor.</p>
     <div className="message-variables">{variables.map(([id,label])=><button type="button" className="secondary" key={id}
      disabled={busy} onClick={()=>insert('{'+id+'}')}>+ {label}</button>)}</div>
     <label>Seu modelo<textarea ref={editor} value={body} rows={13} maxLength={2000} disabled={busy} onChange={event=>setDraft(event.target.value)}/></label>
     <small>Use *negrito*, _itálico_ e ~riscado~. Mantenha a variável {'{link}'} para inserir a URL da oferta. Coloque preço original, cupom e desconto em linhas próprias.</small>
     {warning&&<p role="status">{warning}</p>}
     <div className="row-actions"><button className="secondary" type="button" disabled={busy||draft===null} onClick={()=>setDraft(null)}>{group?'Usar modelo da operação':'Restaurar padrão'}</button>
      <button className="primary" disabled={busy||draft===settings.body||Boolean(warning)}>{busy?'Salvando…':'Salvar modelo'}</button></div>
     {notice&&<p role="status">{notice}</p>}
    </form>
    <aside className="message-chat" aria-label="Prévia da mensagem">
     <div className="section-heading"><div><strong>{selected?.name||'Grupo demonstrativo'}</strong><small>Prévia com dados demonstrativos</small></div></div>
     <label className="check"><input type="checkbox" checked={photo} onChange={event=>setPhoto(event.target.checked)}/>Mostrar foto na prévia</label>
     <div className="message-chat-bubble">
      {photo&&<img src="/api/v1/public/demo/products/headphones/image" alt="Fone de ouvido demonstrativo"/>}
      {preview?<WhatsAppText message={preview}/>:<p>Preparando prévia…</p>}
     </div>
    </aside>
   </div>
  </section>
}
