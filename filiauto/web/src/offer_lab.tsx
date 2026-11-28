import {useEffect,useState} from 'react'
import {api,errorMessage,money} from './api'
import {NicheSelect} from './niche_select'

const base='/platform/offer-lab'
const providers={none:'Motor nativo — sem IA',openai:'OpenAI',gemini:'Google Gemini',groq:'Groq',ollama:'Ollama local',
  anthropic:'Anthropic Claude',mistral:'Mistral',deepseek:'DeepSeek',openrouter:'OpenRouter',compatible:'Endpoint compatível com OpenAI'}
const modes=['econômico','inteligente','aprofundado']
type Provider=keyof typeof providers
type Config={provider:Provider;model:string;mode:string;requests_month:number;tokens_run:number;tokens_month:number;allow_paid:boolean;input_price_million:number|null;output_price_million:number|null}
type Filters={niche:string;keyword:string;minimum_cents:number;maximum_cents:number;minimum_rate:number;maximum_candidates:number;tokens_total:number;mode:string;source:string}
type Result={id:string;status:string;version:string;started:string;filters:{niche:string};metrics:Record<string,number>;elapsed_ms?:number;failure?:string;selected?:string[];events?:{at:string;stage:string;count:number;product?:string;reason?:string}[];products?:{id:string;name:string;photo:boolean;message_preview:string;media_status:string;status:string;family:string;category:string;subcategory:string;price_cents:number;commission_cents:number|null;score:number|null;diversity:number;exceptional:boolean;reasons:string[];price:{samples:number;previous_cents:number|null;status:string;scope:string};factors:Record<string,number|null>}[];comparisons?:{model:string;provider:string;approved:number;rejected:number;agreement:number|null;consistency:number|null;supported_reasons:number|null;selected:string[];decisions:Record<string,{decision:string;reason:string}>;stats:{status:string;calls:number;cached:number;elapsed_ms?:number;input_tokens?:number;output_tokens?:number;cost_usd?:number|null}}[]}
const configDefaults=(provider:Provider='none'):Config=>({provider,model:'',mode:'econômico',requests_month:30,tokens_run:6000,tokens_month:50000,allow_paid:false,input_price_million:null,output_price_million:null})
const stamp=(value:string)=>new Date(value).toLocaleString('pt-BR')
const statusLabels:Record<string,string>={imagem_indisponível:'Imagem indisponível — publicação adiada',selecionado:'Selecionado',repetição:'Repetição recente',qualidade:'Qualidade abaixo dos critérios',incompatível:'Nicho incompatível',inconclusivo:'Evidência insuficiente',elegível:'Elegível, fora do limite desta seleção'}
const weightsLabels:Record<string,string>={price:'Preço comparável',niche:'Nicho',quality:'Qualidade',commission:'Comissão',diversity:'Diversidade',confidence:'Atualidade'}

function ProviderForm({endpoint,initial,lab,onSave}:{endpoint:string;initial:Config;lab?:boolean;onSave?:()=>void}) {
  const [config,setConfig]=useState(initial),[secret,setSecret]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
  const edit=(patch:Partial<Config>)=>setConfig(old=>({...old,...patch}))
  async function action(test=false){
    setBusy(true);setNotice('')
    try{
      if(test){
        const result=await api<{accessible:boolean}>(lab?base+'/test':endpoint+'/test','POST',lab?{provider:config.provider,model:config.model}:{})
        setNotice(result.accessible?'Acesso ao modelo confirmado. A resposta estruturada será validada na primeira análise.':'Modelo indisponível ou credencial inválida.')
      }else{
        await api(endpoint,'PUT',{config,secret});setSecret('');setNotice('Configuração salva.');onSave?.()
      }
    }catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}
  }
  return <form onSubmit={e=>{e.preventDefault();void action()}}>
    <div className="form-grid">
      <label>Provedor<select value={config.provider} onChange={e=>{setSecret('');setConfig(configDefaults(e.target.value as Provider))}}>{Object.entries(providers).filter(([id])=>!lab||id!=='none').map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
      {config.provider!=='none'&&<><label>Identificador do modelo<input required value={config.model} onChange={e=>edit({model:e.target.value})}/></label>
      {config.provider!=='ollama'&&<label>Chave de API<input type="password" autoComplete="new-password" placeholder="Em branco mantém a chave salva" value={secret} onChange={e=>setSecret(e.target.value)}/></label>}
      {!lab&&<label>Modo<select value={config.mode} onChange={e=>edit({mode:e.target.value})}>{modes.map(m=><option key={m}>{m}</option>)}</select></label>}
      </>}
    </div>
    {config.provider!=='none'&&<details><summary>Consumo e estimativas</summary><div className="form-grid">
      {([['requests_month','Chamadas mensais',1,1000],['tokens_run','Tokens reserváveis por análise',1000,24000],['tokens_month','Tokens reserváveis por mês',1000,24000000]] as const).map(([field,label,min,max])=><label key={field}>{label}<input type="number" min={min} max={max} value={config[field]} onChange={e=>edit({[field]:Number(e.target.value)})}/><small>Máximo de {max.toLocaleString('pt-BR')}</small></label>)}
      {lab&&config.provider!=='ollama'&&(['input_price_million','output_price_million'] as const).map((field,i)=><label key={field}>{i?'Saída':'Entrada'} em USD por milhão de tokens<input type="number" min={0} step="any" value={config[field]??''} onChange={e=>edit({[field]:e.target.value===''?null:Number(e.target.value)})}/></label>)}
    </div></details>}
    {!lab&&config.provider!=='none'&&config.provider!=='ollama'&&<label className="check"><input type="checkbox" checked={config.allow_paid} onChange={e=>edit({allow_paid:e.target.checked})}/>Autorizo usar minha chave na seleção automática, dentro dos limites acima</label>}
    <div className="row-actions"><button className="primary" disabled={busy}>Salvar configuração</button>{config.provider!=='none'&&<button type="button" className="secondary" disabled={busy} onClick={()=>void action(true)}>Testar acesso ao modelo salvo</button>}</div>
    {notice&&<p role="status">{notice}</p>}
  </form>
}

export function OfferAdvisor({root}:{root:string}) {
  const [config,setConfig]=useState<Config|null>(null),[message,setMessage]=useState('')
  const endpoint=root+'/offer-advisor'
  useEffect(()=>{api<{config:Config}>(endpoint).then(value=>setConfig(value.config)).catch(e=>setMessage(errorMessage(e)))},[endpoint])
  return <section className="panel"><h2>Seleção automática de ofertas</h2><p className="muted">O motor nativo usa histórico e similaridade. Um modelo opcional pode ajudar na avaliação. Se a IA falhar ou atingir o limite, o garimpo continua com o motor nativo.</p>{config?<ProviderForm endpoint={endpoint} initial={config}/>:message}</section>
}

export function OfferLab() {
  const [filters,setFilters]=useState<Filters>({niche:'Casa e Cozinha',keyword:'',minimum_cents:0,maximum_cents:100000000,minimum_rate:0,maximum_candidates:12,tokens_total:24000,mode:'econômico',source:'fixture'})
  const [known,setKnown]=useState<Record<string,Config>>({}),[runs,setRuns]=useState<Result[]>([]),[weights,setWeights]=useState<Record<string,number>>({})
  const [id,setId]=useState(''),[run,setRun]=useState<Result|null>(null),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
  const [models,setModels]=useState<{provider:string;model:string}[]>([]),[comparison,setComparison]=useState(false)
  const [estimate,setEstimate]=useState<{provider:string;model:string;estimate_usd:number|null;estimated_input_tokens:number;estimated_output_tokens:number}[]|null>(null)
  const [allowCost,setAllowCost]=useState(false),[allowCatalogue,setAllowCatalogue]=useState(false)
  const [appId,setAppId]=useState(''),[secret,setSecret]=useState('')
  async function load(){const data=await api<{providers:Record<string,Config>;weights:Record<string,number>;runs:Result[]}>(base);setKnown(data.providers);setWeights(data.weights);setRuns(data.runs)}
  useEffect(()=>{void load().catch(e=>setNotice(errorMessage(e)))},[])
  useEffect(()=>{
    if(!id)return
    let current=true, timer=0
    const refresh=async()=>{try{
      const result=await api<Result>(base+'/runs/'+id)
      if(!current)return
      setRun(result)
      if(result.status==='running')timer=window.setTimeout(refresh,1200)
      else await load()
    }catch(e){if(current)setNotice(errorMessage(e))}}
    void refresh()
    return ()=>{current=false;window.clearTimeout(timer)}
  },[id])
  function invalidate(){setEstimate(null);setAllowCost(false)}
  function filter(change:Partial<Filters>){setFilters(prior=>({...prior,...change}));invalidate()}
  const needsCost=models.some(model=>model.provider!=='ollama')
  const command={...filters,models,authorize_paid:allowCost,authorize_catalogue:allowCatalogue}
  const running=run?.status==='running'
  async function action(path:string,method='POST',body:object={},done?:()=>void){
    setBusy(true);setNotice('')
    try{await api(path,method,body);done?.()}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}
  }
  async function submit(){
    setBusy(true);setNotice('')
    try{
      const result=await api<{id:string}>(base+'/runs','POST',command)
      setRun(null);setId(result.id);setAllowCost(false);setAllowCatalogue(false)
    }catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}
  }
  async function preview(){
    setBusy(true)
    try{setEstimate(await api<NonNullable<typeof estimate>>(base+'/estimate','POST',command));setAllowCost(false)}
    catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}
  }
  function exportRun(){
    if(!run)return
    const data={...run,products:run.products?.map(item=>({...item,photo:undefined,message_preview:undefined})),filters:{niche:run.filters.niche}}
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
    const link=document.createElement('a');link.href=url;link.download='filiauto-laboratorio.json';link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <section className="panel"><h2>Laboratório de IA</h2><p>Teste como o Filiauto pesquisa, compara e seleciona as melhores oportunidades.</p>
    <p className="hint">As análises simulam a seleção. Os resultados ficam no laboratório e não alteram filas comerciais.</p>
    <form onSubmit={e=>{e.preventDefault();void submit()}}>
      <div className="form-grid">
        <NicheSelect required showGuide value={filters.niche} change={niche=>filter({niche})}/>
        <label>Palavra-chave opcional<input maxLength={80} value={filters.keyword} onChange={e=>filter({keyword:e.target.value})}/></label>
        <label>Preço mínimo (R$)<input type="number" step=".01" min={0} value={filters.minimum_cents/100} onChange={e=>filter({minimum_cents:Math.round(Number(e.target.value)*100)})}/></label>
        <label>Preço máximo (R$)<input type="number" step=".01" min={.01} value={filters.maximum_cents/100} onChange={e=>filter({maximum_cents:Math.round(Number(e.target.value)*100)})}/></label>
        <label>Comissão mínima (%)<input type="number" min={0} max={100} step=".1" value={filters.minimum_rate} onChange={e=>filter({minimum_rate:Number(e.target.value)})}/></label>
        <label>Máximo de candidatos<input type="number" min={1} max={40} value={filters.maximum_candidates} onChange={e=>filter({maximum_candidates:Number(e.target.value)})}/></label>
        <label>Limite total de tokens por análise<input type="number" min={1000} max={96000} value={filters.tokens_total} onChange={e=>filter({tokens_total:Number(e.target.value)})}/></label>
        <label>Origem<select value={filters.source} onChange={e=>{filter({source:e.target.value});setAllowCatalogue(false)}}><option value="fixture">Cenário de teste</option><option value="shopee">Consulta autorizada à Shopee</option></select></label>
        <label>Modo<select value={filters.mode} onChange={e=>filter({mode:e.target.value})}>{modes.map(m=><option key={m}>{m}</option>)}</select></label>
      </div>
      <p><strong>Motor nativo — sem IA</strong> · Referência em todas as execuções.</p>
      <label className="check"><input type="checkbox" checked={comparison} onChange={e=>{setComparison(e.target.checked);setModels([]);invalidate()}}/>Comparar modelos</label>
      {comparison&&<fieldset><legend>Modelos para comparar com o motor nativo</legend>
        {Object.keys(known).length===0&&<p>Salve um provedor abaixo para começar.</p>}
        {models.map((model,index)=><div className="form-grid" key={index}>
          <label>Provedor<select value={model.provider} onChange={e=>{invalidate();setModels(models.map((m,i)=>i===index?{provider:e.target.value,model:known[e.target.value].model}:m))}}>{Object.keys(known).map(k=><option value={k} key={k}>{providers[k as Provider]}</option>)}</select></label>
          <label>Modelo<input required value={model.model} onChange={e=>{invalidate();setModels(models.map((m,i)=>i===index?{...m,model:e.target.value}:m))}}/></label>
          <button type="button" className="secondary" onClick={()=>{invalidate();setModels(models.filter((_,i)=>i!==index))}}>Remover modelo</button>
        </div>)}
        <button type="button" className="secondary" disabled={!Object.keys(known).length||models.length>=4} onClick={()=>{const provider=Object.keys(known)[0];invalidate();setModels([...models,{provider,model:known[provider].model}])}}>Adicionar modelo</button>
      </fieldset>}
      {filters.source==='shopee'&&<label className="check"><input type="checkbox" checked={allowCatalogue} onChange={e=>setAllowCatalogue(e.target.checked)}/>Autorizo as consultas Shopee desta análise</label>}
      {needsCost&&<><button type="button" className="secondary" disabled={busy} onClick={()=>void preview()}>Ver estimativa de consumo</button>
        {estimate&&<><ul>{estimate.map((value,i)=><li key={i}>{value.model} · {value.estimated_input_tokens} tokens de entrada estimados e {value.estimated_output_tokens} de saída · {value.estimate_usd===null?'custo indisponível':`US$ ${value.estimate_usd}`}</li>)}</ul><label className="check"><input type="checkbox" checked={allowCost} onChange={e=>setAllowCost(e.target.checked)}/>Autorizo o consumo potencial desta análise</label></>}
      </>}
      <div className="row-actions"><button className="primary" disabled={busy||running||(needsCost&&!allowCost)||(filters.source==='shopee'&&!allowCatalogue)}>Iniciar análise</button>
        <button type="button" className="secondary" disabled={!running||busy} onClick={()=>void action(base+'/runs/'+id+'/stop')}>Parar análise</button></div>
    </form>
    {notice&&<p role="status">{notice}</p>}
    <details><summary>Configurar provedores e credenciais</summary>
      <ProviderForm endpoint={base+'/provider'} initial={known.openai||configDefaults('openai')} lab onSave={()=>void load()}/>
      <form onSubmit={e=>{e.preventDefault();void action(base+'/shopee','PUT',{app_id:appId,secret},()=>{setSecret('');setAppId('');setNotice('Credencial independente da Shopee salva.')})}}><div className="form-grid">
        <label>App ID Shopee do Laboratório<input required autoComplete="off" value={appId} onChange={e=>setAppId(e.target.value)}/></label><label>Chave Shopee do Laboratório<input required type="password" autoComplete="new-password" value={secret} onChange={e=>setSecret(e.target.value)}/></label>
      </div><button className="secondary" disabled={busy}>Salvar credencial Shopee</button></form>
    </details>
    <details><summary>Pesos do motor automático</summary><p className="hint">Os pesos salvos passam a valer nas próximas seleções automáticas. A soma deve ser 100.</p>
      <form onSubmit={e=>{e.preventDefault();void action(base+'/weights','PUT',{weights},()=>setNotice('Pesos salvos.'))}}><div className="form-grid">{Object.entries(weights).map(([field,value])=><label key={field}>{weightsLabels[field]}<input type="number" min={0} max={100} value={value} onChange={e=>setWeights({...weights,[field]:Number(e.target.value)})}/></label>)}</div><button className="secondary" disabled={busy}>Salvar pesos</button></form>
    </details>
    {run&&<section>
      <h3>Execução · {run.status}</h3><p>{run.version} · {run.elapsed_ms===undefined?'':`${(run.elapsed_ms/1000).toFixed(1)} s`}</p>
      {run.failure&&<p role="alert">{run.failure}</p>}
      <dl className="ops-health">{Object.entries(run.metrics).map(([name,value])=><div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      <h3>Linha do tempo</h3><ol>{run.events?.map((event,i)=><li key={i}><time dateTime={event.at}>{stamp(event.at)}</time> · {event.stage}{event.product?' · '+(run.products?.find(item=>item.id===event.product)?.name||event.product):' · '+event.count}{event.reason?' · '+event.reason:''}</li>)}</ol>
      {run.selected&&<><h3>Ordem sugerida</h3><ol>{run.selected.map(id=><li key={id}>{run.products?.find(item=>item.id===id)?.name}</li>)}</ol></>}
      {run.products?.map(item=><article className="panel" key={item.id}><div className="row-actions">
        {item.photo&&<img src={`/api/v1${base}/runs/${run.id}/products/${encodeURIComponent(item.id)}/photo`} alt="" width={72} height={72} loading="lazy" style={{objectFit:'contain'}}/>}
        <div><strong>{item.name}</strong><p>{item.family} · {item.category||item.subcategory||'Categoria da Shopee indisponível'}</p><p>{money(item.price_cents)} · {statusLabels[item.status]||item.status}</p></div>
      </div><details><summary>Detalhes da avaliação · nota {item.score??'indisponível'} · variedade {item.diversity}</summary>
        <p>{item.price.samples? `${item.price.samples} observações · ${item.price.status} · anterior ${money(item.price.previous_cents!)}`:'Histórico comparável indisponível.'} {item.price.scope==='range_min'?'Comparação do menor preço anunciado na faixa.':''}</p>
        <p>Comissão estimada {item.commission_cents===null?'indisponível':money(item.commission_cents)}. Frete e cupons não incluídos.</p>
        {item.reasons.length>0&&<p>{item.reasons.join(' · ')}</p>}
        <p role="status">{item.media_status}</p><details><summary>Prévia da mensagem do WhatsApp</summary><p className="message-preview" style={{whiteSpace:"pre-wrap"}}>{item.message_preview}</p></details>
        <dl className="ops-health">{Object.entries(item.factors).map(([label,v])=><div key={label}><dt>{weightsLabels[label]}</dt><dd>{v??'Sem dados'}</dd></div>)}</dl>
      </details></article>)}
      {run.comparisons?.map((model,i)=><details className="panel" key={i}><summary>{model.provider} · {model.model} · {model.stats.status}</summary>
        <p>{model.approved} aprovados · {model.rejected} rejeitados · {model.stats.calls} chamada(s) · {model.stats.cached} em cache</p>
        <p>Concordância com os critérios nativos: {model.agreement===null?'indisponível':model.agreement+'%'} · resposta: {model.stats.elapsed_ms??'indisponível'} ms.</p>
        <p>Concordância entre modelos: {model.consistency??"indisponível"}{model.consistency!==null?"%":""} · motivos sustentados pelos dados: {model.supported_reasons??"indisponível"}{model.supported_reasons!==null?"%":""}.</p>
        <p>Tokens de entrada {model.stats.input_tokens??'indisponíveis'} · saída {model.stats.output_tokens??'indisponíveis'} · {model.stats.cost_usd==null?'custo indisponível':`US$ ${model.stats.cost_usd}`}</p>
        <ol>{Object.entries(model.decisions).map(([id,decision])=><li key={id}>{run.products?.find(item=>item.id===id)?.name} · {decision.decision} · {decision.reason.replaceAll('_',' ')}</li>)}</ol>
      </details>)}
      <button type="button" className="secondary" onClick={exportRun}>Exportar relatório sanitizado</button>
    </section>}
    <h3>Histórico recente</h3>
    {runs.length===0?<p>Nenhuma análise registrada.</p>:<ul>{runs.map(row=><li key={row.id}><button className="secondary" onClick={()=>{if(id!==row.id){setRun(null);setId(row.id)}}}>{stamp(row.started)} · {row.filters.niche} · {row.status}</button></li>)}</ul>}
  </section>
}
