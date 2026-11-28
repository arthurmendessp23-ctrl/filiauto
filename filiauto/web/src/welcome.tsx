import {useEffect,useRef,useState} from 'react'
import {api,errorMessage,type Workspace} from './api'
import {Brand,Icon} from './ui'
import {MessagePreferences,WhatsAppText} from './message_preferences'
import './welcome.css'

export type WelcomeAnswers = {
 experience:string|null;niches:string[];primary:string|null;other:string;style:string|null;goal:string|null
}
export type WelcomeState = {
 eligible:boolean;status:'new'|'in_progress'|'complete'|'skipped';step:number;revision:number;answers:WelcomeAnswers
}
const experiences = [
 ['beginner','Estou começando agora'],['affiliate','Já sou afiliado'],
 ['groups','Já tenho grupos de ofertas'],['multiple','Trabalho com vários grupos'],
]
const goals = [
 ['automation','Automatizar meus grupos'],['time','Economizar tempo'],['offers','Encontrar melhores ofertas'],
 ['commissions','Aumentar minhas comissões'],['art','Criar artes promocionais'],
]
const styleOptions = [
 ['promotional','🔥 Promocional e chamativa'],['direct','🏷️ Simples e objetiva'],
 ['detailed','📦 Informativa e detalhada'],['custom','✏️ Personalizada — Pro'],
]
const presets:Record<string,string> = {
 promotional:'🔥 *Olha esse achado da Shopee!*\n\n🛍️ *{nome}*\nDe: ~{preco_original}~\nPor: *{preco}*\n\n🛒 *COMPRE AQUI*\n{link}\n\n⚠️ Preço e disponibilidade podem mudar.',
 direct:'*{nome}*\n{preco}\n\n{link}\n\nPreço sujeito a alteração.',
 detailed:'📦 *{nome}*\n{descricao}\n\nDe: ~{preco_original}~\nPor: *{preco}*\n\n🛒 Confira a oferta\n{link}\n\nPreço sujeito a alteração.',
}
const sample:Record<string,string> = {nome:'Fone Bluetooth sem fio',preco:'R$ 39,90',preco_original:'R$ 89,90',
 descricao:'Estojo compacto com carregamento USB.',link:'https://s.shopee.com.br/exemplo'}
const niches = [
 ['Casa e cozinha','M3 11h18M5 11v8a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-8M3 15H1m20 0h2M5 8l14-4M10 6a2 2 0 1 1 4-1'],
 ['Tecnologia','M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM11 17h2'],
 ['Moda','M8 3 3 6l-2 5 4 2 2-3v11h10V10l2 3 4-2-2-5-5-3a4 4 0 0 1-8 0Z'],
 ['Beleza','m9 2 2 6 6 2-6 2-2 6-2-6-6-2 6-2 2-6Zm10 10v6m-3-3h6M18 3v4m-2-2h4'],
 ['Pets','M7 13a2 3 0 1 1-4 0 2 3 0 1 1 4 0Zm5-6a2 3 0 1 1-4 0 2 3 0 1 1 4 0Zm6 1a2 3 0 1 1-4 0 2 3 0 1 1 4 0Zm4 6a2 3 0 1 1-4 0 2 3 0 1 1 4 0ZM8 19c0-2 2-5 4-5s4 3 4 5-2 2-4 1c-2 1-4 1-4-1Z'],
 ['Decoração','M9 3h6l5 10H4ZM12 13v8M8 21h8m1-8v3'],
 ['Variedades','M5 7h14l2 12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2L5 7Zm4 2V6a3 3 0 0 1 6 0v3'],
 ['Outros','M12 2 3 7v10l9 5 9-5V7l-9-5ZM3 7l9 5 9-5m-9 5v10'],
]

function RadioChoices({items,value,change,name,cards=false}:{items:string[][];value:string|null;change:(value:string)=>void;name:string;cards?:boolean}){
 return <div className={cards?'welcome-choices welcome-choices-cards':'welcome-choices'}>
  {items.map(([id,label])=><label key={id} className={value===id?'chosen':''}>
   <input type="radio" name={name} value={id} checked={value===id} onChange={()=>change(id)}/><span>{label}</span>
   {cards&&<span className="welcome-choice-mark" aria-hidden="true">{value===id&&<Icon name="check" size={11}/>}</span>}
  </label>)}
 </div>
}

export function Welcome({workspace,initial,manual,pro,done}:{
 workspace:Workspace;initial:WelcomeState;manual:boolean;pro:boolean;done:(value:WelcomeState)=>void
}){
 const [saved,setSaved]=useState(initial),[step,setStep]=useState(manual?1:initial.step)
 const [answers,setAnswers]=useState(initial.answers),[busy,setBusy]=useState(false),[error,setError]=useState('')
 const [usePreset,setUsePreset]=useState(false)
 const title=useRef<HTMLHeadingElement>(null)
 useEffect(()=>{title.current?.focus({preventScroll:true});window.scrollTo(0,0)},[step])
 const update = (name:keyof WelcomeAnswers,value:string|null)=>setAnswers(previous=>({...previous,[name]:value}))
 function toggle(niche:string){
  setAnswers(previous=>{
   const selected=previous.niches.includes(niche)?previous.niches.filter(value=>value!==niche):[...previous.niches,niche]
   const primary=previous.primary&&selected.includes(previous.primary)?previous.primary:selected[0]||null
   return {...previous,niches:selected,primary,other:selected.includes('Outros')?previous.other:''}
  })
 }
 async function move(action:'progress'|'complete'|'skip',next:number){
  setError('');setBusy(true)
  try{
   const value=await api<WelcomeState>('/workspaces/'+workspace.tenant_id+'/welcome','PUT',
    {revision:saved.revision,step:Math.min(next,5),action,answers})
   setSaved(value)
   if(action==='progress')setStep(next)
   else done(value)
  }catch(e){setError(errorMessage(e))}
  finally{setBusy(false)}
 }
 const style=answers.style||'promotional'
 const preview=(presets[style]||presets.promotional).replace(/\{(\w+)\}/g,(_match,name:string)=>sample[name]||'')
 const headings=['Bem-vindo ao Filiauto!','Você já trabalha como afiliado?','Qual é o seu principal nicho?','Como você prefere suas mensagens?','O que você deseja alcançar?','Tudo pronto!']
 return <main className="welcome-screen" aria-labelledby="welcome-title"><article className="welcome-shell">
  <header className="welcome-top"><Brand/><button type="button" className="welcome-skip" disabled={busy} onClick={()=>void move('skip',step)}>Pular apresentação</button></header>
  <div className="welcome-progress" aria-hidden="true">{[1,2,3,4,5].map(i=><span key={i} className={i<=step?'current':''}/>)}</div>
  {step<=5&&<p className="welcome-step">Etapa {step} de 5</p>}
  <div key={step} className={'welcome-content welcome-stage-'+step}>
   {(step===1||step===6)&&<div className="welcome-hero-symbol"><span>{step===1?<svg width="42" height="42" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M14.2 1.4c.4-.4 1.1 0 1 .5l-1.4 6.6h6c.6 0 .9.6.5 1.1L8.2 22.7c-.4.4-1.1 0-1-.5l1.4-7.7H3.2c-.6 0-.9-.7-.5-1.1z"/></svg>:<Icon name="check" size={34}/>}</span></div>}
   <h1 id="welcome-title" ref={title} tabIndex={-1}>{headings[step-1]}</h1>
   {step===1&&<><p className="welcome-lead">Uma nova maneira de encontrar ofertas, automatizar seus grupos e economizar tempo.</p><p>Vamos personalizar sua experiência em poucos passos.</p></>}
   {step===2&&<RadioChoices items={experiences} value={answers.experience} change={value=>update('experience',value)} name="experience" cards/>}
   {step===3&&<>
    <p>Selecione os tipos de produtos que costuma divulgar.</p>
    <div className="welcome-niches">{niches.filter(([name])=>name!=='Outros'||answers.niches.includes(name)).map(([name,path])=><button type="button" key={name} aria-pressed={answers.niches.includes(name)} onClick={()=>toggle(name)}>
     <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path}/></svg>
     <span>{name}</span>{answers.niches.includes(name)&&<span className="welcome-choice-mark"><Icon name="check" size={11}/></span>}
    </button>)}</div>
    {answers.niches.length>1&&<label className="welcome-field">Nicho principal<select value={answers.primary||''} onChange={e=>update('primary',e.target.value)}>{answers.niches.map(name=><option key={name}>{name}</option>)}</select></label>}
   </>}
   {step===4&&<>
    <p>Conheça os estilos de mensagem. A personalização é um recurso Pro.</p>
    <RadioChoices items={styleOptions} value={answers.style} change={value=>{update('style',value);setUsePreset(false)}} name="style"/>
    {style==='custom'||usePreset?<MessagePreferences key={style} workspace={workspace} preset={usePreset?presets[style]:undefined}/>:<>
     <aside className="welcome-message" aria-label="Prévia demonstrativa no WhatsApp"><p>Prévia demonstrativa no WhatsApp</p><div className="message-chat-bubble"><WhatsAppText message={preview}/></div></aside>
     {pro&&<button type="button" className="welcome-back" onClick={()=>setUsePreset(true)}>Editar e salvar este estilo</button>}
    </>}
   </>}
   {step===5&&<RadioChoices items={goals} value={answers.goal} change={value=>update('goal',value)} name="goal"/>}
   {step===6&&<p>Agora você pode começar a aproveitar o Filiauto.</p>}
  </div>
  {error&&<p className="error" role="alert">{error}</p>}
  <footer className="welcome-actions">
   <button type="button" className="welcome-back" disabled={step===1||busy} onClick={()=>void move('progress',step===6?5:step-1)}>Voltar</button>
   <button type="button" className="welcome-next" disabled={busy} onClick={()=>void move(step===6?'complete':'progress',step===6?5:step+1)}>
    {step===1?'Vamos começar':step===6?'Acessar Filiauto':'Continuar'} <Icon name="arrow" size={15}/>
   </button>
  </footer>
  <p className="welcome-privacy">As respostas são opcionais e ajudam a melhorar sua experiência no Filiauto.</p>
 </article></main>
}

type Profile = {started:number;completed:number;skipped:number}&Record<'niches'|'experience'|'style'|'goal'|'plan'|'abandonment',Record<string,number>>
const percent=(n:number,total:number)=>total?Math.round(n*100/total):0

export function AffiliateProfile(){
 const [data,setData]=useState<Profile|null>(null),[error,setError]=useState('')
 useEffect(()=>{
  let active=true
  api<Profile>('/platform/affiliate-profile').then(value=>{if(active)setData(value)}).catch(e=>{if(active)setError(errorMessage(e))})
  return()=>{active=false}
 },[])
 if(!data)return <p role={error?'alert':'status'}>{error||'Carregando perfil dos afiliados…'}</p>
 const total=(values:Record<string,number>)=>Object.values(values).reduce((a,b)=>a+b,0)
 const charts=[
  {title:'Nichos mais populares',values:data.niches,labels:[],denominator:data.started},
  {title:'Estilos de mensagem preferidos',values:data.style,labels:[['promotional','Promocional'],['direct','Objetiva'],['detailed','Detalhada'],['custom','Personalizada']],denominator:total(data.style)},
  {title:'Experiência dos afiliados',values:data.experience,labels:experiences,denominator:total(data.experience)},
  {title:'Objetivos dos clientes',values:data.goal,labels:goals,denominator:total(data.goal)},
  {title:'Plano ao iniciar as boas-vindas',values:data.plan,labels:[['free','Gratuito'],['pro','Pro'],['other','Outros acessos']],denominator:data.started},
  {title:'Etapas com abandono',values:data.abandonment,labels:[1,2,3,4,5].map(i=>[String(i),'Etapa '+i]),denominator:total(data.abandonment)},
 ]
 return <section className="affiliate-profile"><h2>Perfil dos afiliados</h2>
  {data.started===0?<p>Ainda não há respostas nas boas-vindas.</p>:<>
   <p>Respostas agregadas de {data.started} {data.started===1?'participante':'participantes'}</p>
   <div className="affiliate-indicators">
    <div>Clientes iniciantes<strong>{total(data.experience)?percent(data.experience.beginner||0,total(data.experience))+'%':'—'}</strong></div>
    <div>Buscam automação<strong>{total(data.goal)?percent(data.goal.automation||0,total(data.goal))+'%':'—'}</strong></div>
    <div>Concluíram as boas-vindas<strong>{data.completed}</strong></div>
    <div>Taxa de conclusão<strong>{percent(data.completed,data.started)}%</strong></div>
   </div>
   {charts.map(({title,values,labels,denominator})=><section className="affiliate-chart" key={title}>
    <h3>{title}</h3>
    {Object.entries(values).sort((a,b)=>b[1]-a[1]).map(([id,count])=>{
      const name=labels.find(([key])=>key===id)?.[1]||id,value=percent(count,denominator)
      return <div key={id} className="affiliate-bar"><p><span>{name}</span><span>{value}%</span></p><progress value={value} max={100} aria-label={name}/></div>
    })}
    {!Object.keys(values).length&&<p>{title==='Etapas com abandono'?'Dados insuficientes para exibir abandono.':'Ainda não há respostas.'}</p>}
    {title==='Nichos mais populares'&&Object.keys(values).length>0&&<small>Percentual dos participantes. Cada pessoa pode selecionar vários nichos.</small>}
   </section>)}
  </>}
 </section>
}
