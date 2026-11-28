import {useEffect,useState,useRef} from 'react'
import {api,errorMessage,type Workspace} from './api'
import {Icon} from './ui'

type LinkMethod='phone'|'qr'
type PairingCode={code:string;expires_at:string}
type Connection={id:string;name:string;provider:string;status:string;revision:string;number?:string;qr?:boolean;qr_revision?:string;link_method?:LinkMethod;pairing_code_available?:boolean;groups?:{id:string;name:string}[];truncated?:boolean;inventory_error?:boolean}
const status:Record<string,string>={
  connecting:'Abrindo WhatsApp',waiting_worker:'Transporte sem resposta',qr:'Escaneie o QR Code',pairing:'Confirme no WhatsApp',
  pairing_expired:'Código expirado',syncing:'Autenticado · inicializando',connected:'Conectado e pronto',disconnected:'Desconectado',
  disconnecting:'Desconectando',reconnecting:'Reconectando',error:'Não foi possível conectar',
  auth_failure:'Vinculação não concluída',timeout:'Tempo de vinculação encerrado',capacity:'Limite local de dois números ativos atingido',
  link_required:'Vincule o WhatsApp novamente',
}
const inProgress=['qr','pairing','connecting','syncing','reconnecting']
const canRetry=['timeout','error','auth_failure','waiting_worker','qr','pairing','pairing_expired']

export function WhatsAppWebTab({workspace}:{workspace:Workspace}){
  const root='/workspaces/'+workspace.tenant_id
  const [rows,setRows]=useState<Connection[]>([])
  const [current,setCurrent]=useState<Connection|null>(null)
  const [target,setTarget]=useState<Connection|null|undefined>(undefined)
  const [accepted,setAccepted]=useState(false)
  const [method,setMethod]=useState<LinkMethod>('phone')
  const [phone,setPhone]=useState('')
  const [pairing,setPairing]=useState<(PairingCode & {revision:string;id:string})|null>(null)
  const [busy,setBusy]=useState(false)
  const [notice,setNotice]=useState('')
  const codeInput=useRef<HTMLInputElement>(null)
  const epoch=useRef(0)
  const currentId=current?.id,currentRevision=current?.revision,codeAvailable=current?.pairing_code_available
  const code=codeAvailable&&pairing&&pairing.id===currentId&&pairing.revision===currentRevision?pairing:null
  async function load(){setRows(await api<Connection[]>(root+'/channels'))}
  useEffect(()=>{
    let active=true,pending=false
    const update=async()=>{
      if(pending||document.hidden)return
      const stamp=epoch.current
      pending=true
      try{const data=await api<Connection[]>(root+'/channels');if(active&&stamp===epoch.current)setRows(data)}
      catch(e){if(active&&stamp===epoch.current)setNotice(errorMessage(e))}
      finally{pending=false}
    }
    void update()
    const timer=window.setInterval(update,4000)
    return ()=>{active=false;window.clearInterval(timer)}
  },[root])
  useEffect(()=>{
    if(!currentId)return
    let active=true,pending=false
    const update=async()=>{
      if(pending||document.hidden)return
      pending=true
      const stamp=epoch.current
      try{
        const data=await api<Connection>(root+'/whatsapp-web/'+currentId)
        if(active&&stamp===epoch.current)setCurrent(data)
      }catch(e){if(active&&stamp===epoch.current)setNotice(errorMessage(e))}
      finally{pending=false}
    }
    void update()
    const timer=window.setInterval(update,2000)
    return ()=>{active=false;window.clearInterval(timer)}
  },[root,currentId])
  useEffect(()=>{
    if(!codeAvailable||!currentId||!currentRevision){setPairing(null);return}
    let active=true,timer=0
    let retries=0
    const loadCode=()=>api<PairingCode>(root+'/whatsapp-web/'+currentId+'/pairing-code').then(result=>{
      if(!active)return
      const remaining=Date.parse(result.expires_at)-Date.now()
      if(remaining<=0)return
      setPairing({...result,id:currentId,revision:currentRevision})
      timer=window.setTimeout(()=>setPairing(null),remaining)
    }).catch(()=>{if(active&&retries++<2)timer=window.setTimeout(loadCode,1200)})
    void loadCode()
    return ()=>{active=false;window.clearTimeout(timer)}
  },[root,currentId,currentRevision,codeAvailable])
  async function run(fn:()=>Promise<unknown>){
    epoch.current++
    setBusy(true)
    setNotice('')
    try{await fn();await load()}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}
  }
  function setup(connection:Connection|null){
    setTarget(connection);setAccepted(false);setNotice('')
    setPhone('');setMethod(connection?.link_method||'phone')
  }
  function begin(connection:Connection|null){
    if(connection&&inProgress.includes(connection.status)){setCurrent(connection);setTarget(undefined);return}
    setup(connection)
  }
  async function reconnect(connection:Connection){
    setTarget(undefined)
    setPairing(null)
    await run(async()=>{
      const result=await api<Connection>(root+'/whatsapp-web/'+connection.id,'POST',{action:'reconnect',expected_revision:connection.revision})
      setCurrent(result)
    })
  }
  function recovery(connection:Connection){
    if(connection.status==='link_required'){setup(connection);return}
    if(inProgress.includes(connection.status)){begin(connection);return}
    void reconnect(connection)
  }
  async function copyCode(){
    if(!code||Date.parse(code.expires_at)<=Date.now())return
    try{await navigator.clipboard.writeText(code.code);setNotice('Código copiado. Abra o WhatsApp para confirmar.')}
    catch{codeInput.current?.focus();codeInput.current?.select();setNotice('Selecione e copie o código para informar no WhatsApp.')}
  }
  async function disconnect(connection:Connection){
    await run(async()=>{
      const result=await api<Connection>(root+'/whatsapp-web/'+connection.id,'POST',{action:'disconnect',expected_revision:connection.revision})
      if(currentId===connection.id)setCurrent(result)
      setNotice('Conexão encerrada neste servidor.')
    })
  }
  const web=rows.filter(c=>c.provider==='whatsapp_web')
  return <section>
    <h2>WhatsApp</h2>
    <p>Conecte seu número e escolha os grupos da sua operação.</p>
    {notice&&<p className="feedback" role="status">{notice}</p>}
    <section className="panel reference-whatsapp">
      <span className="reference-whatsapp-icon"><Icon name="whatsapp" size={28}/></span>
      <h3>Conecte seu WhatsApp</h3>
      <p>Use um código no mesmo celular ou escaneie um QR Code.</p>
      <button className="primary full" disabled={busy} onClick={()=>begin(rows.find(c=>c.provider==='simulation')||null)}>Conectar WhatsApp</button>
    </section>
    {target!==undefined&&<section className="panel" role="dialog" aria-label="Autorizar conexão local">
      <h3>Escolha como conectar</h3>
      <form onSubmit={e=>{e.preventDefault();void run(async()=>{
        const result=await api<Connection>(root+'/whatsapp-web/connect','POST',{
          unofficial_accepted:true,connection_id:target?.id||null,expected_revision:target?.revision||null,
          ...(method==='phone'?{phone_number:phone}:{})})
        setCurrent(result);setTarget(undefined);setPhone('')
      })}}>
        <fieldset>
          <legend>Método de vinculação</legend>
          <label className="check"><input type="radio" name="whatsapp-link-method" checked={method==='phone'} onChange={()=>setMethod('phone')}/>Conectar por telefone</label>
          <label className="check"><input type="radio" name="whatsapp-link-method" checked={method==='qr'} onChange={()=>setMethod('qr')}/>Escanear QR Code</label>
        </fieldset>
        {method==='phone'&&<label>Número com DDI e DDD
          <input type="tel" inputMode="tel" autoComplete="tel" required maxLength={35} value={phone} placeholder="+55 (11) 99999-9999" onChange={e=>setPhone(e.target.value)}/>
        </label>}
        <p>O WhatsApp Web local usa uma biblioteca não oficial, sujeita a incompatibilidades e bloqueios. Cada grupo exige autorização própria para envios.</p>
        {target?.provider==='simulation'&&<p>A configuração do simulador será substituída. Históricos são preservados.</p>}
        <label className="check"><input type="checkbox" checked={accepted} onChange={e=>setAccepted(e.target.checked)}/>Sou responsável pelo número e autorizo a vinculação local.</label>
        <div className="row-actions">
          <button className="primary" disabled={!accepted||busy}>{method==='phone'?'Gerar código':'Exibir QR Code'}</button>
          <button type="button" className="secondary" onClick={()=>{setTarget(undefined);setPhone('')}}>Cancelar</button>
        </div>
      </form>
    </section>}
    {current&&<section className="panel" aria-label="Vinculação WhatsApp">
      <div className="section-heading"><h3>{status[current.status]||current.status}</h3><button className="secondary" onClick={()=>{setPairing(null);setCurrent(null)}}>Fechar</button></div>
      {code?<><label>Código de vinculação<input ref={codeInput} value={code.code} readOnly autoComplete="off" spellCheck={false}/></label>
        <button className="primary" onClick={()=>void copyCode()}>Copiar código</button>
        <p>Abra a notificação do WhatsApp e informe o código. Se ela não aparecer, vá a <strong>Aparelhos conectados → Conectar aparelho → Conectar usando número de telefone</strong>.</p>
        <p>Depois de confirmar no WhatsApp, volte ao Filiauto.</p></>
      :current.qr?<><img width={280} height={280} style={{maxWidth:'100%',height:'auto',background:'#fff'}} src={'/api/v1'+root+'/whatsapp-web/'+current.id+'/qr?v='+current.qr_revision} alt="QR Code para vincular seu WhatsApp"/><p>No celular: WhatsApp → Aparelhos conectados → Conectar aparelho.</p></>
      :current.status==='connected'?<><p>{current.number||'Número não informado pelo aparelho'}</p><p>{current.inventory_error?'Não foi possível atualizar os grupos. Use Atualizar grupos abaixo.':`${current.groups?.length||0} grupos disponíveis${current.truncated?' (lista limitada a 500)':''}.`}</p><a className="primary inline" href={'/app?area=destinations&connection='+current.id}>Selecionar meu grupo</a></>
      :<p>{current.status==='link_required'?'O WhatsApp pediu uma nova vinculação. Use código no mesmo celular ou escaneie um QR Code.':current.status==='pairing_expired'?'Solicite um novo código para continuar.':canRetry.includes(current.status)&&current.status!=='pairing'?'Tente recuperar a sessão salva ou vincule novamente.':'Aguarde a verificação da conexão.'}</p>}
      {canRetry.includes(current.status)&&!inProgress.includes(current.status)&&<button className="secondary" disabled={busy} onClick={()=>void reconnect(current)}>Reconectar</button>}
      {(canRetry.includes(current.status)||current.status==='link_required')&&<button className="secondary" disabled={busy} onClick={()=>setup(current)}>Vincular novamente</button>}
      {inProgress.includes(current.status)&&<button className="secondary" disabled={busy} onClick={()=>void disconnect(current)}>Cancelar vinculação</button>}
    </section>}
    <section className="panel"><h3>Minhas conexões</h3>
      {!web.length&&<p>Nenhum número conectado.</p>}
      {web.map(c=><article className="list-row" key={c.id}>
        <div><strong>{c.number||'WhatsApp'}</strong><p>{status[c.status]||c.status}</p></div>
        <div className="row-actions">
          {c.status==='connected'?<><a href={'/app?area=destinations&connection='+c.id} className="secondary inline">Meus grupos</a>
          <button className="secondary" disabled={busy} onClick={()=>void run(async()=>{
            await api(root+'/whatsapp-web/'+c.id,'POST',{action:'refresh',expected_revision:c.revision})
            setCurrent(await api(root+'/whatsapp-web/'+c.id));setNotice('Atualizando os grupos do aparelho.')
          })}>Atualizar grupos</button></>:<button className="secondary" disabled={busy||c.status==='disconnecting'} onClick={()=>recovery(c)}>{c.status==='link_required'?'Vincular novamente':inProgress.includes(c.status)?'Acompanhar conexão':'Reconectar'}</button>}
          <button className="secondary" disabled={busy} onClick={()=>void disconnect(c)}>Desconectar</button>
          <button className="text-button" disabled={busy} onClick={()=>{if(confirm('Esquecer o vínculo local? Será preciso vincular este número novamente.'))void run(async()=>{
            await api(root+'/whatsapp-web/'+c.id,'POST',{action:'logout',expected_revision:c.revision})
            setCurrent(null);setNotice('Remoção do vínculo local solicitada. Você também pode revogar em Aparelhos conectados no celular.')
          })}}>Esquecer vínculo</button>
        </div>
      </article>)}
    </section>
  </section>
}
