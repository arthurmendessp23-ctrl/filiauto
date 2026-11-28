import {NavigationCards} from './navigation_cards'
import {WhatsAppWebTab} from './whatsapp_web_tab'
import {ShopeeProbe} from './integration_probes'
import {useEffect,useState} from 'react'
import {api,errorMessage,type Workspace} from './api'
import {BrandEditor} from './presentation'
import {Security,type PlatformStatus} from './security'
import {PrivateBotPanel} from './private_bot'
import {MessagePreferences} from './message_preferences'
import {TutorialButton} from './tutorials'
export function SettingsSimple({workspace,status,refresh,onWelcome,scope='integrations',initial=scope==='settings'?'brand':new URLSearchParams(location.search).get('provider')==='shopee'?'shopee':'whatsapp'}:{workspace:Workspace;status:PlatformStatus;refresh:()=>void;onWelcome?:()=>void;scope?:'integrations'|'settings';initial?:string}){
 const root='/workspaces/'+workspace.tenant_id,[tab,setTab]=useState(initial==='cloud'?'whatsapp':initial),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[appId,setAppId]=useState(''),[secret,setSecret]=useState('')
 const [connections,setConnections]=useState<{id:string;name:string;status:string;diagnostic:string;provider:string;number?:string;revision:string}[]>([]),[features,setFeatures]=useState<Record<string,boolean>>({}),[integrations,setIntegrations]=useState<{provider:string;status:string}[]>([])
 async function load(){const [c,p,i]=await Promise.all([api<typeof connections>(root+'/channels'),api<{features:typeof features}>(root+'/policy'),api<typeof integrations>(root+'/integrations')]);setConnections(c);setFeatures(p.features);setIntegrations(i)}
 useEffect(()=>{if(workspace.role==='owner')load().catch(e=>setNotice(errorMessage(e)))},[root])
 async function run(action:()=>Promise<unknown>){setBusy(true);setNotice('');try{await action();await load()}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}
 const tabs=scope==='integrations'?[['whatsapp','WhatsApp'],['shopee','Shopee']]:[['brand','Minha marca'],['messages','Modelo de mensagem'],['security','Segurança']]
 const descriptions:Record<string,string>={whatsapp:'Gerenciar números e conexões',shopee:'App ID e App Secret',brand:'Identidade visual das artes',messages:'Personalizar suas ofertas',security:'Senha e sessões'}
 const icons:Record<string,string>={whatsapp:'whatsapp',shopee:'offers',brand:'studio',messages:'whatsapp',security:'lock'}
 const summaries:Record<string,string>={whatsapp:connections.some(c=>c.provider==='whatsapp_web'&&c.status==='connected')?'Conectado':'Configurar',shopee:integrations.some(c=>c.provider==='shopee'&&c.status==='verified')?'Verificada':'Configurar',brand:'Configurar',messages:'Editar',security:'Gerenciar'}
 if(workspace.role!=='owner')return <Security workspace={workspace} status={status} refresh={refresh}/>
 return <div className="settings-simple"><NavigationCards label={scope==='integrations'?'Provedores de integração':'Preferências da operação'} selected={tab} select={id=>{setTab(id);setSecret('')}} items={tabs.map(([id,title])=>({id,title,description:descriptions[id],icon:icons[id],status:summaries[id]}))}/>{notice&&<p role="status" className="feedback">{notice}</p>}
 {(tab==='whatsapp'||tab==='shopee')&&<div className="tutorial-entry"><TutorialButton guide={tab}/></div>}
 {tab==='whatsapp'&&<><WhatsAppWebTab workspace={workspace}/>{features.private_bot&&<details className="panel"><summary>Bot privado e números autorizados</summary><PrivateBotPanel workspace={workspace}/></details>}</>}
 {tab==='shopee'&&<section className="panel"><h2>Shopee Afiliados</h2><p>App Secret é a chave do acesso oficial de afiliados, não a senha pessoal da Shopee. Sem API, você pode preencher suas ofertas manualmente.</p><p>Status: {integrations.find(i=>i.provider==='shopee')?.status==='verified'?'Conectada · acesso verificado':integrations.some(i=>i.provider==='shopee')?'Credencial salva · aguardando validação':'Não configurada'}</p><form onSubmit={e=>{e.preventDefault();run(async()=>{await api(root+'/integrations','PUT',{provider:'shopee',app_id:appId,secret});setSecret('');setNotice('Credencial cifrada salva. A chave não será exibida novamente.')})}}><label>App ID<input required value={appId} onChange={e=>setAppId(e.target.value)}/></label><label>App Secret<input type="password" required autoComplete="new-password" value={secret} onChange={e=>setSecret(e.target.value)}/></label><button className="primary" disabled={busy}>Salvar Shopee</button></form>{integrations.some(i=>i.provider==='shopee')&&<button className="text-button" disabled={busy} onClick={()=>run(()=>api(root+'/integrations/shopee','DELETE'))}>Desconectar Shopee</button>}</section>}
 {tab==='shopee'&&<ShopeeProbe workspace={workspace} onVerified={load}/>}
 {tab==='brand'&&<BrandEditor workspace={workspace}/>} {tab==='security'&&<Security workspace={workspace} status={status} refresh={refresh}/>} {tab==='messages'&&<MessagePreferences workspace={workspace}/>}
 {scope==='settings'&&onWelcome&&<button type="button" className="secondary" onClick={onWelcome}>Editar preferências de boas-vindas</button>}
 </div>
}
