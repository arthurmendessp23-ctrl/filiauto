import {useEffect,useRef,useState} from 'react'
import {api,errorMessage,type Workspace} from './api'
import {Icon,PageHeading} from './ui'
import {WhatsAppText} from './message_preferences'
import './ai_center.css'

type Config={provider:string;model:string;mode:string;requests_month:number|null;tokens_run:number;tokens_month:number|null;allow_paid:boolean;
 input_price_million?:number|null;output_price_million?:number|null;requests_day?:number|null;requests_minute?:number|null;tokens_day?:number|null;tokens_minute?:number|null}
type Catalogue={models:string[];billing:Record<string,string>}
type Profile=Partial<Catalogue>&{configured:boolean;config?:Config}
type Uses={messages:boolean;selection:boolean;automatic_messages?:boolean}
type State={names:Record<string,string>;providers:Record<string,Profile>;active:Partial<Config>;revision:string|null;
 uses:Uses;legacy_provider:string|null;budget_usd:number|null;limit_day?:number|null;limit_month?:number|null;automatic?:boolean}
type Choice={provider:string;model:string;free:boolean;risk:boolean;tested:boolean;cost_30:number|null}
type Analysis=Catalogue&{groups:{name:string;active:boolean;timezone:string;interval:number;slots_30:number}[];
 active_groups:number;paused_groups:number;slots_30:number;consumption:{days:number;economy:number;expected:number;peak:number;next_30_days:number;tokens_daily:number|null;cached:number;items:number}|null;
 facts:{structured?:boolean;input_price?:number;output_price?:number;rates?:Record<string,number>;source?:string;rate_source?:string;
 observed?:Record<string,number>;context?:number;output?:number;verified?:string;observed_at?:string;capability_source?:string;retry_at?:string};
 recommended:Choice|null;alternatives:Choice[];selected_available:boolean;checked:string}
type Preview={mode:string;message:string;reason?:string;provider_called?:boolean;
 evidence?:{provider:string;model:string;input_tokens?:number;output_tokens?:number;elapsed_ms?:number;provider_code?:number}}
type Styles={style:string|null;revision:number;recommended:string;options:{id:string;name:string;description:string;example:string}[]}
const styleIcons:Record<string,string>={natural:'ai',direct:'automations',interest:'scout',minimal:'offers',spontaneous:'whatsapp'}
const tiers:Record<string,string>={free:'Gratuito',paid:'Pago',quota:'Gratuito com cota / pago conforme a conta',local:'Local',unknown:'Preço a confirmar'}
const defaultConfig=(provider:string):Config=>({provider,model:'',mode:'econômico',requests_month:30,tokens_run:6000,tokens_month:50000,allow_paid:false})
export function AICenter({workspace,canUseAI}:{workspace:Workspace;canUseAI:boolean}){
 const path='/workspaces/'+workspace.tenant_id
 const root=path+'/ai-center'
 const [data,setData]=useState<State|null>(null),[config,setConfig]=useState<Config>(defaultConfig('groq'))
 const [uses,setUses]=useState<Uses>({messages:false,selection:false})
 const [secret,setSecret]=useState(''),[visible,setVisible]=useState(false),[manual,setManual]=useState(false)
 const [catalogue,setCatalogue]=useState<Catalogue|null>(null),[verified,setVerified]=useState('')
 const [analysis,setAnalysis]=useState<Analysis|null>(null)
 const [autoModel,setAutoModel]=useState(false)
 const [limitDay,setLimitDay]=useState(''),[limitMonth,setLimitMonth]=useState('')
 const [budget,setBudget]=useState('0'),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
 const [preview,setPreview]=useState<Preview|null>(null)
 const [styles,setStyles]=useState<Styles|null>(null),[selection,setSelection]=useState('')
 const [styleNotice,setStyleNotice]=useState('')
 const help=useRef<HTMLDialogElement>(null),advanced=useRef<HTMLDetailsElement>(null)
 useEffect(()=>{
  const controller=new AbortController()
  api<Styles>(path+'/message-styles','GET',undefined,controller.signal).then(value=>{
   if(controller.signal.aborted)return
   setStyles(value);setSelection(value.style||value.recommended)
  }).catch(error=>{if(!controller.signal.aborted)setStyleNotice(errorMessage(error))})
  return()=>controller.abort()
 },[path])
 useEffect(()=>{
  if(!canUseAI)return
  const controller=new AbortController()
  api<State>(root+'/workspace','GET',undefined,controller.signal).then(state=>{
   if(controller.signal.aborted)return
   const provider=state.active.provider&&state.active.provider!=='none'?state.active.provider:state.legacy_provider||'groq'
   setData(state);setUses(state.uses);setBudget(String(state.budget_usd??0));setLimitDay(String(state.limit_day??''));setLimitMonth(String(state.limit_month??''))
   setConfig({...defaultConfig(provider),...(state.providers[provider]?.config||{})})
  }).catch(error=>{if(!controller.signal.aborted)setNotice(errorMessage(error))})
  return()=>controller.abort()
 },[root,canUseAI])
 const requestedModel=autoModel?'':config.model
 useEffect(()=>{
  if(busy||secret||!data?.automatic&&!catalogue)return
  const controller=new AbortController()
  const timer=window.setTimeout(()=>{
   api<Analysis|null>(root+'/workspace/analyze','POST',{
    config:{...config,model:requestedModel},...uses,budget_usd:Number(budget||0),cache_only:true,
   },controller.signal).then(value=>{
    if(!value||controller.signal.aborted)return
    setAnalysis(value)
    if(autoModel)setConfig(current=>({...current,model:value.recommended?.model||''}))
   }).catch(()=>{})
  },350)
  return()=>{window.clearTimeout(timer);controller.abort()}
 },[root,config.provider,requestedModel,config.allow_paid,uses,budget,secret,busy,data?.automatic,Boolean(catalogue),autoModel])
 async function run(action:()=>Promise<void>){
  setBusy(true);setNotice('')
  try{await action()}catch(error){
   const message=errorMessage(error)
   if((message.includes('teto positivo')||message.includes('Opções avançadas'))&&advanced.current)advanced.current.open=true
   setNotice(message)
  }finally{setBusy(false)}
 }
 async function saveStyle(style:string|null){
  if(!styles)return
  await run(async()=>{
   const saved=await api<Pick<Styles,'style'|'revision'>>(path+'/message-styles','PUT',{style,revision:styles.revision})
   setStyles({...styles,...saved})
   setStyleNotice(style?'Estilo salvo para novas ofertas.':'Estilo removido. As novas ofertas seguem o modelo de Configurações.')
  })
 }
 const profile=data?.providers[config.provider]
 const models=catalogue?.models||profile?.models||[]
 const billing=catalogue?.billing||profile?.billing||{}
 const costLabel=tiers[billing[config.model]||'unknown']
 const activeLabel=uses.messages||uses.selection?'Salvar e ativar':'Salvar configuração'
 const previewReady=data?.uses.messages&&data.revision&&!data.legacy_provider&&
  data.active.provider===config.provider&&data.active.model===config.model&&!secret
 const example=styles?.options.find(option=>option.id===selection)?.example
 function changeModel(model:string){setConfig({...config,model});setVerified('');setPreview(null);setAnalysis(null)}
 const request=()=>({config,secret,...uses,expected_revision:data?.revision,budget_usd:Number(budget||0),automatic:true,
  limit_day:limitDay?Number(limitDay):null,limit_month:limitMonth?Number(limitMonth):null})
 async function analyze(){
  const form=request()
  const value=await api<Analysis>(root+'/workspace/analyze','POST',
   {...form,config:{...config,model:autoModel?'':config.model}},AbortSignal.timeout(45000))
  setCatalogue(value);setAnalysis(value)
  const model=autoModel?value.recommended?.model||'':config.model
  if(autoModel)setConfig({...config,model})
  setVerified(value.selected_available?model:'')
 }
 async function test(){
  const result=await api<Catalogue>(root+'/providers/'+config.provider+'/discover','POST',{secret,fresh_catalogue:true},AbortSignal.timeout(35000))
  setCatalogue(result)
  const model=config.model||(!manual&&result.models.length===1?result.models[0]:'')
  if(model&&!config.model)setConfig({...config,model})
  setVerified(result.models.includes(model)?model:'')
  setNotice(model?(result.models.includes(model)?'Modelo encontrado no catálogo.':'API respondeu. O modelo selecionado não aparece no catálogo.'):
   result.models.length?'API respondeu. Escolha um dos '+result.models.length+' modelos.':'API respondeu sem listar modelos.')
 }
 return <div className="ai-studio" aria-busy={busy}>
  <PageHeading icon="ai" title="Inteligência artificial" description="Escolha a IA e defina como usá-la no seu Filiauto.">
   <button className="ai-outline" onClick={()=>help.current?.showModal()}><Icon name="help" size={21}/> Como funciona?</button>
  </PageHeading>
  <dialog ref={help} className="ai-help" aria-labelledby="ai-help-title">
   <h2 id="ai-help-title">Como funciona?</h2>
   <p>Escolha o provedor, informe sua chave e use <strong>Testar IA</strong> para consultar o catálogo e conferir o modelo.</p>
   <p>Ative as tarefas que quiser. A IA pode sugerir uma chamada para sua mensagem e ajudar a avaliar produtos. O Filiauto confere preço, link e elegibilidade pelas regras do garimpo.</p>
   <p>O teste de acesso consulta o catálogo. A prévia gerada usa uma amostra fictícia e pode consumir sua cota.</p>
   <form method="dialog"><button className="ai-outline">Fechar</button></form>
  </dialog>
  <div className="ai-page-grid">
   <form className="ai-glass ai-config" onSubmit={event=>{event.preventDefault();void run(async()=>{
    const saved=await api<{revision:string;profile:Profile;budget_usd:number}>(root+'/workspace','PUT',request())
    if(!data)return
    setData({...data,revision:saved.revision,active:saved.profile.config||config,uses,budget_usd:saved.budget_usd,legacy_provider:null,automatic:true,
     providers:{...data.providers,[config.provider]:saved.profile}})
    setSecret('');setVisible(false);setPreview(null);setNotice(uses.messages||uses.selection?'Preferências salvas e ativadas.':'Configuração salva. IA desativada.')
   })}}>
    <fieldset disabled={busy}>
     {data&&<>
     <h2>1. Qual IA você quer usar?</h2>
     <div className="ai-fields">
      <label>Provedor<select value={config.provider} onChange={e=>{
       const provider=e.target.value
       setConfig(data.providers[provider]?.config||defaultConfig(provider));setCatalogue(null);setSecret('')
       setVisible(false);setManual(false);setAutoModel(false);setVerified('');setPreview(null);setNotice('');setAnalysis(null)
      }}>{Object.entries(data.names).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
      <label>Modelo<select value={autoModel?'!auto':manual?'!manual':config.model} onChange={e=>{
       const option=e.target.value
       setManual(option==='!manual');setAutoModel(option==='!auto');changeModel(option.startsWith('!')?'':option)
      }}>
       <option value="">Escolher modelo</option><option value="!auto">Automático</option>
       {config.model&&!models.includes(config.model)&&<option value={config.model}>{config.model}</option>}
       {models.map(model=><option key={model} value={model}>{model} ({tiers[billing[model]||'unknown']})</option>)}
       <option value="!manual">Informar modelo</option>
      </select></label>
     </div>
     {manual&&<label>Identificador do modelo<input required maxLength={100} value={config.model} onChange={e=>changeModel(e.target.value)}/></label>}
     {config.provider!=='ollama'&&<label>Chave de API<span className="ai-password">
      <input type={visible?'text':'password'} autoComplete="new-password" spellCheck={false} maxLength={1024} value={secret}
       placeholder={profile?.configured?'Chave já salva':'Cole sua chave de API'} onChange={e=>{setSecret(e.target.value);setVerified('');setCatalogue(null);setNotice('');setAnalysis(null)}}/>
      <button type="button" className="ai-outline" aria-label={visible?'Ocultar chave':'Mostrar chave'} aria-pressed={visible} onClick={()=>setVisible(!visible)}><Icon name="eye" size={18}/></button>
     </span></label>}
     <div className="ai-connection">
      <span className={verified?'ai-connected':'ai-hint'}>{verified?<><Icon name="check" size={17}/> Acesso ao modelo verificado no catálogo</>:profile?.configured?'Chave salva · teste o acesso':'Teste a chave para carregar os modelos'}</span>
      <button type="button" className="ai-outline" disabled={!profile?.configured&&!secret.trim()&&config.provider!=='ollama'} onClick={()=>run(test)}>Testar IA</button>
     </div>
     {config.model&&<small className="ai-hint">{costLabel}</small>}
     <h2 className="ai-tasks-title">2. Em quais tarefas a IA deve atuar?</h2>
     {([
      ['messages','Criar mensagens de ofertas','Sugere uma chamada para o texto da oferta.','whatsapp'],
      ['selection','Encontrar e classificar nichos','Ajuda a avaliar produtos para cada nicho.','offers'],
     ] as const).map(([id,title,text,icon])=><label className="ai-task" key={id}>
      <span className="ai-task-icon"><Icon name={icon} size={23}/></span><span><strong>{title}</strong><small>{text}</small></span>
      <input type="checkbox" role="switch" aria-label={title} checked={uses[id]} onChange={e=>{
       const checked=e.target.checked
       setUses({...uses,[id]:checked,...(id==='messages'&&!checked?{automatic_messages:false}:{})});setAnalysis(null)
      }}/>
     </label>)}
     {uses.messages&&<label className="ai-consent"><input type="checkbox" checked={Boolean(uses.automatic_messages)}
      onChange={e=>setUses({...uses,automatic_messages:e.target.checked})}/> Resumir títulos nas novas ofertas automáticas</label>}
     </>}
     <section className="ai-style-section" aria-labelledby="ai-styles-title">
      <h2 id="ai-styles-title">Como você quer suas mensagens?</h2>
      <p>Escolha o estilo que combina com suas ofertas.</p>
      {styles&&<>
       <div className="ai-style-options" role="radiogroup" aria-labelledby="ai-styles-title">
        {styles.options.map(option=><label className="ai-style-option" key={option.id}>
         <span className="ai-task-icon"><Icon name={styleIcons[option.id]} size={18}/></span>
         <span><strong>{option.name}</strong>{option.id===styles.recommended&&<small className="ai-style-recommended">Recomendado</small>}
          <small>{option.description}</small></span>
         <input type="radio" name="message-style" checked={selection===option.id} onChange={()=>{
          setSelection(option.id);setPreview(null);setStyleNotice('')
         }}/>
        </label>)}
       </div>
       <div className="row-actions">
        <button type="button" className="ai-outline" disabled={styles.style===selection} onClick={()=>void saveStyle(selection)}>Salvar estilo</button>
        {styles.style&&<button type="button" className="ai-outline" onClick={()=>void saveStyle(null)}>Usar modelo de Configurações</button>}
       </div>
       {!styles.style&&!styleNotice&&<small className="ai-hint">Salve para aplicar este estilo às novas ofertas.</small>}
      </>}
      {styleNotice&&<p role="status" className="ai-hint">{styleNotice}</p>}
      <div className="ai-style-no-provider">
       <strong>Não quer utilizar inteligência artificial?</strong>
       <p>Você também pode personalizar suas mensagens sem precisar conectar uma IA.</p>
       <a href="/app?area=brand&panel=messages">Personalizar sem IA <Icon name="arrow" size={16}/></a>
      </div>
     </section>
     {data&&<>
     {(uses.messages||uses.selection)&&config.provider!=='ollama'&&<label className="ai-consent"><input type="checkbox" checked={config.allow_paid} onChange={e=>{setConfig({...config,allow_paid:e.target.checked});setAnalysis(null)}}/> {Number(budget)>0?'Autorizo uso com cobrança dentro do teto configurado.':'Autorizo uso apenas em uma rota gratuita verificável.'}</label>}
     <button type="button" className="ai-outline" disabled={!profile?.configured&&!secret.trim()&&config.provider!=='ollama'} onClick={()=>run(analyze)}>
      <Icon name="ai" size={18}/> Analisar minha operação
     </button>
     {analysis&&<section className="ai-analysis" aria-live="polite">
      <strong>{analysis.groups.length} grupos · {analysis.active_groups} automações ativas · {analysis.paused_groups} pausadas</strong>
      <p>{analysis.recommended
       ? <>{data.names[analysis.recommended.provider]} · {analysis.recommended.model}. {analysis.recommended.free?'Opção sem cobrança por chamada.':'Modelo com tarifa documentada.'} {analysis.recommended.tested?'Já avaliado no Filiauto.':'Compatibilidade baseada no catálogo.'}</>
       : 'Nenhum modelo recomendado com as permissões e os dados disponíveis. O motor nativo continua disponível.'}</p>
      <p>{analysis.consumption?analysis.consumption.expected.toLocaleString('pt-BR')+' chamadas/dia observadas em média.':
       'Ainda não há histórico suficiente para estimar chamadas.'} {analysis.recommended?.risk?'A demanda pode superar os limites conhecidos.':''}</p>
      {analysis.facts.rates&&<p>Limite estimado conforme documentação. Cota restante da conta desconhecida.</p>}
      {!analysis.facts.rates&&!analysis.facts.observed&&<p>Cota da conta desconhecida.</p>}
      {analysis.facts.retry_at&&<p>IA temporariamente em espera. O motor nativo continua disponível.</p>}
      <details><summary>Ver detalhes da análise</summary>
       <p>{analysis.slots_30.toLocaleString('pt-BR')} horários de publicação projetados em 30 dias. A IA usa lotes e cache, e o motor nativo processa ofertas sem IA.</p>
       {analysis.groups.map((g,index)=><small key={index}>{g.name} · {g.active?g.slots_30+' horários':'sem publicações automáticas na projeção'} · {g.timezone}</small>)}
       {analysis.consumption&&<p>Econômico {analysis.consumption.economy} · esperado {analysis.consumption.expected} · pico {analysis.consumption.peak} chamadas/dia · {analysis.consumption.cached} respostas reaproveitadas.</p>}
       {analysis.facts.context&&<p>Contexto: {analysis.facts.context.toLocaleString('pt-BR')} tokens. Saída máxima: {analysis.facts.output?.toLocaleString('pt-BR')??'desconhecida'}.</p>}
       {analysis.facts.observed&&<p>Limites informados em uso: {analysis.facts.observed.requests_day??'—'} chamadas/dia · {analysis.facts.observed.tokens_minute??'—'} tokens/minuto.</p>}
       {analysis.facts.rates&&<p>Referência: {analysis.facts.rates.requests_day} chamadas/dia · {analysis.facts.rates.requests_minute} chamadas/minuto.</p>}
       {analysis.facts.input_price!=null&&<p>Tarifa por milhão de tokens: entrada US$ {analysis.facts.input_price} · saída US$ {analysis.facts.output_price}.</p>}
       {analysis.facts.source&&<a href={analysis.facts.source} target="_blank" rel="noreferrer">Tarifas e modelo</a>}
       {analysis.facts.rate_source&&<a href={analysis.facts.rate_source} target="_blank" rel="noreferrer">Limites documentados</a>}
       <small>Catálogo consultado em {new Date(analysis.checked).toLocaleString('pt-BR')}{analysis.facts.verified?' · Documentação verificada em '+analysis.facts.verified:''}.</small>
       {analysis.alternatives.length>0&&<><strong>Alternativas conectadas</strong>{analysis.alternatives.map(row=>
        <small key={row.provider+row.model}>{data.names[row.provider]} · {row.model}{row.free?' · gratuito ou local':''}</small>)}</>}
      </details>
     </section>}
     <details ref={advanced} className="ai-advanced"><summary>Opções avançadas</summary>
      <div className="ai-fields">
       <label>Teto mensal opcional (USD)<input type="number" min="0" max="10000" step="any" value={budget} onChange={e=>{
        setBudget(e.target.value);setConfig({...config,allow_paid:false});setAnalysis(null)
       }}/></label>
       <label>Chamadas máximas por dia (opcional)<input type="number" min="1" max="1000000" value={limitDay} onChange={e=>setLimitDay(e.target.value)}/></label>
       <label>Chamadas máximas por mês (opcional)<input type="number" min="1" max="31000000" value={limitMonth} onChange={e=>setLimitMonth(e.target.value)}/></label>
      </div>
      <small className="ai-hint">US$ 0 prioriza opções gratuitas verificáveis e modelos locais. Os limites opcionais podem reduzir o uso desta operação.</small>
      {data.automatic&&data.uses.selection&&data.active.provider===config.provider&&data.active.model===config.model&&!secret&&
       <button className="ai-outline" type="button" onClick={()=>{
        if(window.confirm('Avaliar o modelo salvo em quatro casos fictícios? Pode consumir cota do provedor.'))void run(async()=>{
         const result=await api<{quality:number;size:number;status:string;completed:number}>(root+'/workspace/evaluate','POST',{authorized:true},AbortSignal.timeout(30000))
         setNotice(result.completed?'Avaliação concluída: '+result.quality+' de '+result.size+' casos corretos.':result.status)
        })
       }}>Avaliar seleção com exemplos</button>}
     </details>
     <button type="button" className="ai-outline ai-preview-button" disabled={!previewReady||!selection} onClick={()=>{
      if(window.confirm('Testar o estilo com o modelo salvo e um produto fictício? O teste pode consumir tokens.'))void run(async()=>{
       const result=await api<Preview>(root+'/workspace/preview','POST',{authorized:true,style:selection},AbortSignal.timeout(30000))
       setPreview(result)
      })
     }}><Icon name="eye"/> Testar com minha IA</button>
     {!previewReady&&<small className="ai-hint">Para testar com IA, salve o modelo com o uso em mensagens ativado.</small>}
     <button type="submit" className="ai-save" disabled={!config.model||(uses.messages||uses.selection)&&!analysis?.selected_available}><Icon name="save"/> {activeLabel}</button>
     </>}
    </fieldset>
    {notice&&<p role="status" className="ai-feedback">{notice}</p>}
   </form>
   <section className="ai-glass ai-preview" aria-labelledby="ai-preview-title">
    <header><span className="ai-preview-check"><Icon name="check" size={18}/></span><div><h2 id="ai-preview-title">Prévia da mensagem</h2><p>{preview?.mode==='ai'?'Teste gerado pelo modelo salvo.':preview?.mode==='ai_cache'?'Resposta reaproveitada do modelo salvo.':preview?'Teste indisponível · exemplo nativo.':'Demonstração · preço e link fictícios.'}</p></div></header>
    <div className="ai-bubble" aria-live="polite">
     <img className="ai-example-photo" src="/api/v1/public/demo/products/headphones/image" alt="Foto ilustrativa de fones de ouvido Bluetooth"/>
     {(preview?.message||example)&&<WhatsAppText message={preview?.message||example||''}/>}
     <small>Foto ilustrativa · Link de exemplo</small>
    </div>
    {preview?.mode==='deterministic'&&<p className="ai-hint">{preview.reason}</p>}
    {preview?.provider_called&&<p className="ai-hint">
     {preview.evidence?.provider?.toUpperCase()} {preview.evidence?.model}
     {preview.evidence?.input_tokens!=null&&preview.evidence?.output_tokens!=null
      ?' · '+(preview.evidence.input_tokens+preview.evidence.output_tokens)+' tokens informados pelo provedor'
      :' · O teste chamou o provedor e pode ter consumido tokens.'}
     {preview.evidence?.elapsed_ms!=null?' · '+preview.evidence.elapsed_ms+' ms':''}
     {preview.evidence?.provider_code?' · HTTP '+preview.evidence.provider_code:''}
    </p>}
   </section>
  </div>
 </div>
}
