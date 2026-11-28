import {useEffect,useState} from 'react'
import {api,errorMessage,type Workspace} from './api'

type Settings={enabled:boolean;greeting:string;art_template_id:string|null;message_template_id:string|null;format:string;revision:number}
export function PrivateSettings({workspace}:{workspace:Workspace}){
  const root='/workspaces/'+workspace.tenant_id
  const [settings,setSettings]=useState<Settings|null>(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState('')
  async function reload(){setBusy(true);try{setSettings(await api(root+'/private/settings'));setNotice('')}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}
  useEffect(()=>{reload()},[root])
  return <section className="panel"><div className="section-heading"><div><p className="eyebrow">DO SEU JEITO</p><h2>Preferências do atendimento</h2></div><button className="secondary" disabled={busy} onClick={reload}>Recarregar preferências</button></div>
    <p className="muted">Salvas somente nesta operação. A pausa impede novos pedidos e interrompe os pendentes; não pausa o garimpo nem a fila de publicação.</p>
    {settings&&<form onSubmit={async e=>{e.preventDefault();setBusy(true);try{const {revision,...fields}=settings;setSettings(await api(root+'/private/settings','PUT',{...fields,art_template_id:null,message_template_id:null,expected_revision:revision}));setNotice('Preferências salvas. Novos pedidos usarão a apresentação padrão; o transporte continua simulado.')}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}}>
      <label className="check"><input type="checkbox" checked={settings.enabled} onChange={e=>setSettings({...settings,enabled:e.target.checked})}/>Ativar atendimento simulado para remetentes autorizados</label>
      <label>Mensagem inicial personalizada<textarea maxLength={500} rows={3} placeholder="Olá! Vamos preparar sua próxima oferta?" value={settings.greeting} onChange={e=>setSettings({...settings,greeting:e.target.value})}/></label><p className="hint">O menu 1 — oferta / 2 — arte é acrescentado pelo sistema. Quem não está na whitelist continua sem resposta.</p>
      <label>Formato da arte do bot<select value={settings.format} onChange={e=>setSettings({...settings,format:e.target.value})}><option value="story">Stories / Status</option><option value="square">Quadrado</option><option value="portrait">Vertical</option></select></label><p className="hint">Novos pedidos usam a apresentação padrão. Referências históricas de modelos permanecem preservadas no servidor.</p>
      <button className="primary" disabled={busy}>Salvar preferências do bot</button>
    </form>}{notice&&<p className="feedback" role="status">{notice}</p>}
  </section>
}
