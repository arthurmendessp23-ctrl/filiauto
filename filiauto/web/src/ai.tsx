import {useEffect,useState} from 'react'
import {api,errorMessage,type Workspace} from './api'
type Settings={enabled:boolean;scout_classification:boolean;provider:string;model:string;daily_requests:number;daily_tokens:number;max_output_tokens:number;timeout_seconds:number}
type State={settings:Settings;models:Record<string,string[]>;configured:boolean;usage:{requests?:number;reserved_tokens?:number;reported_tokens?:number;unreported_responses?:number}}
export function AISettingsPanel({workspace}:{workspace:Workspace}) {
  const root='/workspaces/'+workspace.tenant_id
  const [state,setState]=useState<State|null>(null)
  const [notice,setNotice]=useState('')
  const [busy,setBusy]=useState(false)
  const load=()=>api<State>(root+'/ai/settings').then(setState)
  useEffect(()=>{load().catch(e=>setNotice(errorMessage(e)))},[root])
  if(!state)return <section className="panel">{notice||'Carregando configuração de IA…'}</section>
  const s=state.settings
  const change=(data:Partial<Settings>)=>setState({...state,settings:{...s,...data}})
  return <section className="panel"><h2>Mensagens e classificação de nichos</h2><p className="muted">Configuração de mensagens e sugestões de nicho. Ao ativar, as gerações usam sua chave e podem consumir saldo do provedor. O Filiauto mantém o controle de preços e condições.</p>
    <form onSubmit={async e=>{e.preventDefault();setBusy(true);try{await api(root+'/ai/settings','PUT',s);await load();setNotice('Configuração de IA salva.')}catch(error){setNotice(errorMessage(error))}finally{setBusy(false)}}}>
      <div className="form-grid"><label>Provedor de IA<select aria-label="Provedor de IA" value={s.provider} onChange={e=>change({provider:e.target.value,model:state.models[e.target.value][0]})}>{Object.keys(state.models).map(name=><option key={name} value={name}>{name==='openai'?'OpenAI':'Google Gemini'}</option>)}</select></label>
      <label>Modelo de IA<select aria-label="Modelo de IA" value={s.model} onChange={e=>change({model:e.target.value})}>{state.models[s.provider].map(model=><option key={model}>{model}</option>)}</select></label></div>
      <details><summary>Limites e proteção de consumo</summary><div className="form-grid"><label>Tentativas por dia (UTC)<input type="number" min={1} max={10000} value={s.daily_requests} onChange={e=>change({daily_requests:Number(e.target.value)})}/></label><label>Reserva diária de tokens<input type="number" min={1024} max={100000} value={s.daily_tokens} onChange={e=>change({daily_tokens:Number(e.target.value)})}/></label>
      <label>Máximo de tokens por resposta<input type="number" min={128} max={1024} value={s.max_output_tokens} onChange={e=>change({max_output_tokens:Number(e.target.value)})}/></label><label>Tempo limite (segundos)<input type="number" min={3} max={20} value={s.timeout_seconds} onChange={e=>change({timeout_seconds:Number(e.target.value)})}/></label></div></details>
      <label className="check"><input type="checkbox" checked={s.enabled} onChange={e=>change({enabled:e.target.checked})}/>Ativar uso da minha chave e consumo no provedor</label>
      <label className="check"><input type="checkbox" checked={s.scout_classification} disabled={!s.enabled} onChange={e=>change({scout_classification:e.target.checked})}/>Usar IA para sugerir o nicho de produtos ambíguos no Garimpo e na Automação</label>
      <button className="primary" disabled={busy}>Salvar configuração de IA</button>
      <button type="button" className="secondary" disabled={busy||!state.configured} onClick={async()=>{setBusy(true);try{await api(root+'/ai/test','POST',{});setNotice('O provedor confirmou acesso ao modelo salvo. Nenhuma geração foi executada pelo teste.')}catch(error){setNotice(errorMessage(error))}finally{setBusy(false)}}}>Testar acesso ao modelo salvo</button>
      <p className="hint">Cadastre a chave correspondente no formulário de credenciais. Salve o provedor e o modelo antes de testar. A reserva é conservadora e inclui tentativas; não representa cobrança em reais.</p>
    </form><p className="hint">Hoje: {state.usage.requests||0} tentativa(s) · {state.usage.reserved_tokens||0} tokens reservados · {state.usage.reported_tokens??'indisponível'} tokens informados pelo provedor{state.usage.unreported_responses?' · Há respostas sem informação de consumo.':''}</p>
    {notice&&<p className="feedback" role="status">{notice}</p>}</section>
}
