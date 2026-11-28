import {useEffect,useState} from 'react'
import {api,errorMessage,money} from './api'
import {Access} from './access'
import {LegalPage,type PublicPlan} from './commercial'
import {Brand,Icon,Notice} from './ui'
import {DemoOperating as Demo2} from './demo_operating'
import './landing_showcase.css'
import demoArtwork from './assets/landing-oferta-demo.png'
type Catalogue={platform_name:string;description:string;registration_open:boolean;maintenance:boolean;notice:string;contact_email:string;published_plan_ids?:string[];recommended_plan_id:string|null;plans:(PublicPlan&{description?:string;seed?:string})[];faq:{question:string;answer:string}[];social_links:{label:string;url:string}[];legal_notice:string}
const features=[
 ['automations','SmartFlow','Veja por que a oferta entrou na fila e o que aconteceu no envio.'],
 ['scout','Garimpo','Filtre e selecione os produtos que quer indicar.'],
 ['destinations','Automações','Defina nicho, frequência e horários para cada grupo elegível.'],
 ['studio','Criar arte','Monte um PNG com a foto e o preço da oferta.'],
]
const demoProducts=[
 {id:'appliance',name:'Forno elétrico',price:24990,niche:'Casa e cozinha'},
 {id:'headphones',name:'Fone de ouvido',price:7990,niche:'Tecnologia'},
 {id:'beauty',name:'Óleo capilar',price:4990,niche:'Beleza'},
]
const demoImage=(id:string)=>'/api/v1/public/demo/products/'+id+'/image'
const rolePreviews=[
 <div className="feature-preview feature-stack"><span>✓ Encontrada</span><span>✓ Foto validada</span><strong>→ Pronta para a fila</strong></div>,
 <div className="feature-preview feature-stack">{demoProducts.slice(1).map(item=><div className="feature-product" key={item.id}><img src={demoImage(item.id)} alt={item.name} loading="lazy"/><span>{item.name}<br/><strong>{money(item.price)}</strong></span></div>)}</div>,
 <div className="feature-preview feature-stack"><strong>Grupo Casa e cozinha</strong><span>Janela de publicação 09h–19h</span><small>Intervalo de 15 minutos · exemplo</small></div>,
 <div className="feature-preview feature-art"><img src={demoArtwork} alt="Arte demonstrativa de tênis esportivo gerada pelo Filiauto" loading="lazy"/><div><strong>Vitrine Moderna</strong><p>PNG em formato quadrado</p></div></div>,
]

function LandingFlow(){
 const [step,setStep]=useState(0)
 const [niche,setNiche]=useState(0)
 const stages=[['Produto','Encontrado no nicho','scout'],['SmartFlow','Dados e foto conferidos','automations'],
  ['Fila','Oferta pronta','results'],['WhatsApp','Prévia da mensagem','whatsapp']]
 const product=demoProducts[niche]
 return <section className="landing-showcase" id="demonstracao" aria-label="Demonstração de uma oferta">
  <div className="showcase-chrome"><span><Icon name="automations" size={17}/> SmartFlow</span><small>Demonstração interativa</small></div>
  <div className="showcase-layout">
   <nav aria-label="Etapas da demonstração" className="showcase-steps">
    {stages.map(([label,description,icon],index)=><button key={label} aria-label={label} aria-pressed={step===index} onClick={()=>setStep(index)}>
     <span><Icon name={icon} size={18}/></span><span><strong>{label}</strong><small>{description}</small></span>
    </button>)}
   </nav>
   <div className="showcase-offer">
    <label>Nicho <select value={niche} onChange={event=>{setNiche(Number(event.target.value));setStep(0)}}>{demoProducts.map((item,index)=>
      <option key={item.id} value={index}>{item.niche}</option>)}</select></label>
    <div className="showcase-result" key={step}>
     <img src={demoImage(product.id)} alt={product.name} width="180" height="180"/>
     <div aria-live="polite"><small>{stages[step][1]}</small><h2>{product.name}</h2><strong>{money(product.price)}</strong>
      {step===1&&<p>✓ Nicho compatível<br/>✓ Preço identificado<br/>✓ Foto disponível</p>}
      {step===2&&<p>Grupo {product.niche} · previsão ilustrativa às 14h30</p>}
      {step===3&&<p className="showcase-message">🔥 Olha esse achado da Shopee!<br/>{product.name} por {money(product.price)}<br/>🛒 Link de exemplo · nenhum envio realizado</p>}
     </div>
    </div>
    <small>Produtos, preços e horários fictícios. Nenhum envio.</small>
   </div>
  </div>
 </section>
}

function LandingPlans({data,annual,setAnnual}:{data:Catalogue;annual:boolean;setAnnual:(value:boolean)=>void}){
 const plans=data.plans
 return <section className="landing-plans" id="planos"><div className="landing-section-title"><h2>Seu próximo passo</h2><p>Escolha como quer trabalhar.</p></div>
  {plans.some(plan=>plan.annual_cents!=null)&&<div className="period-toggle" role="group" aria-label="Período dos planos"><button aria-pressed={!annual} onClick={()=>setAnnual(false)}>Mensal</button><button aria-pressed={annual} onClick={()=>setAnnual(true)}>Anual</button></div>}
  {plans.length?<div className="pricing-grid">{plans.map(plan=>{
   const isFree=plan.access_type==='free'
   const price=annual&&!isFree?plan.annual_cents:plan.monthly_cents
   return <article className={'pricing-card '+(plan.id===data.recommended_plan_id?'recommended':'')} key={plan.id}><h3>{plan.name}</h3><div className="plan-price">{price==null?'Indisponível':money(price)}{!isFree&&price!=null&&<small> / {annual?'ano':'mês'}</small>}</div>
    {plan.description&&<p>{plan.description}</p>}
    {!isFree&&!!plan.trial_days&&<strong>{plan.trial_days} dias de teste</strong>}
    {!!plan.benefits.length&&<ul>{plan.benefits.map(benefit=><li key={benefit}><Icon name="check" size={16}/>{benefit}</li>)}</ul>}
    {data.registration_open&&price!=null&&<a className="secondary inline" href={'/cadastro?plano='+encodeURIComponent(plan.id)+'&periodo='+(!isFree&&annual?'annual':'monthly')}>Escolher {plan.name}</a>}
   </article>
  })}</div>:<p>O administrador ainda não publicou os planos.</p>}
 </section>
}

const steps=[
 ['account','Crie sua conta','Escolha um plano disponível.'],
 ['integrations','Configure suas integrações','Conecte a Shopee e confira a disponibilidade do canal.'],
 ['destinations','Escolha os grupos e preferências','Ajuste nicho, horários e intervalo por grupo.'],
 ['automations','Acompanhe pelo SmartFlow','Veja a fila, os motivos de seleção e o resultado de cada tentativa.'],
]
const faq=[
 ['O que é o Filiauto?','Uma plataforma para encontrar produtos da Shopee, preparar ofertas e organizar a divulgação como afiliado.'],
 ['Preciso saber programar?','Você configura integrações, filtros e horários pelo painel.'],
 ['Como funciona o garimpo?','Use os filtros para encontrar produtos do seu nicho. A automação pode procurar ofertas para grupos elegíveis.'],
 ['O que é o SmartFlow?','É o acompanhamento de cada automação, com dados de pesquisa, validação, fila e publicação.'],
 ['Posso utilizar sem IA?','Sim. As regras nativas selecionam e validam ofertas. A IA é opcional.'],
 ['Posso criar artes?','Sim. O Estúdio gera PNGs com foto, preço e os ajustes que você escolhe.'],
 ['Como funcionam os grupos?','Cada grupo elegível tem suas próprias preferências. O WhatsApp Web é experimental no ambiente local. O envio depende do vínculo, da autorização e da disponibilidade da conexão.'],
 ['Quais recursos são gratuitos?','Consulte a seção de planos para conferir os benefícios vigentes publicados pelo Filiauto.'],
 ['O que acontece se uma integração ficar indisponível?','O SmartFlow informa o bloqueio. Conforme o tipo de falha, a fila pode esperar uma nova tentativa ou registrar um resultado incerto.'],
 ['Como acompanho minhas publicações?','Abra o SmartFlow do grupo no painel. A linha do tempo mostra as etapas registradas e distingue simulação de aceite pelo aparelho.'],
]

export function PublicSite2(){
 const [data,setData]=useState<Catalogue|null>(null),[error,setError]=useState(''),[annual,setAnnual]=useState(false)
 const [signedIn,setSignedIn]=useState<boolean|null>(null)
 const path=location.pathname
 const invite=new URLSearchParams(location.search).get('invite')
 const panel=invite?'/app?invite='+encodeURIComponent(invite):'/app'
 const landing=path==='/'||path==='/planos'
 const free=data?.registration_open&&data.plans.find(plan=>plan.access_type==='free'&&plan.monthly_cents===0)
 const signup=free?'/cadastro?plano='+encodeURIComponent(free.id)+'&periodo=monthly':landing?'#planos':'/cadastro'
 const entry=signedIn?panel:data?.registration_open?signup:'/demo'
 useEffect(()=>{let active=true;api('/me').then(()=>{if(active){setSignedIn(true);if(path==='/entrar'||path==='/cadastro')location.replace(panel)}}).catch(()=>{if(active)setSignedIn(false)});return()=>{active=false}},[path,panel])
 const legal=path==='/termos'||path==='/privacidade'
 useEffect(()=>{api<Catalogue>('/public/commercial').then(setData).catch(e=>setError(errorMessage(e)))},[])
 useEffect(()=>{document.title='Filiauto — Automação para afiliados Shopee';if(data&&path==='/planos')document.getElementById('planos')?.scrollIntoView()},[data,path])
 const known=['/','/planos','/demo','/entrar','/cadastro','/termos','/privacidade','/manutencao'].includes(path)
 return <div className="marketing-v2 landing-premium"><a className="skip-link" href="#public-main">Pular para conteúdo</a>
  <header className="landing-header"><Brand/>
   {landing&&data&&!data.maintenance&&<nav className="landing-anchors" aria-label="Seções"><a href="#funcionalidades">Recursos</a>
    <a href="#smartflow">SmartFlow</a><a href="#como-funciona">Como funciona</a><a href="#planos">Planos</a><a href="#faq">FAQ</a></nav>}
   <nav aria-label="Conta">{signedIn===true?<a href={panel}>Minha operação</a>:signedIn===false?<><a href="/entrar">Entrar</a>
    {data?.registration_open&&<a href={signup} className="landing-signup">{free?'Começar grátis':'Cadastrar'}</a>}</>:null}</nav>
  </header><main id="public-main">
{error?<section className="public-section"><h1>Precisamos de um instante.</h1><p role="alert">{error}</p><button className="primary" onClick={()=>location.reload()}>Tentar novamente</button></section>:!known?<section className="public-section"><p className="eyebrow">404</p><h1>Esse caminho ainda não existe.</h1><p>Volte para a sua operação ou conheça o Filiauto.</p><a href="/" className="primary inline">Ir para o início</a></section>:!data?<section className="public-section" role="status"><div className="skeleton" style={{height:250}}/>Preparando sua experiência…</section>:legal?<LegalPage privacy={path==='/privacidade'}/>:path==='/manutencao'||data.maintenance&&path!=='/entrar'?<section className="public-section"><p className="eyebrow">ESTAMOS PREPARANDO O PRÓXIMO PASSO</p><h1>Uma pausa para cuidar da sua experiência.</h1><p>{data.notice}</p><a href="/entrar" className="primary inline">Acessar minha conta</a></section>:['/entrar','/cadastro'].includes(path)?signedIn!==false?<p role="status">Verificando sessão…</p>:<><Notice>Sandbox protegido · sem cobranças reais</Notice>{path==='/cadastro'&&!data.registration_open?<section className="public-section"><h1>Novos cadastros estão pausados.</h1><a href="/entrar">Entrar na conta existente</a></section>:<Access initialMode={path==='/cadastro'?'register':'login'} registrationOpen={data.registration_open} plans={data.plans} onLogin={async()=>{const invite=new URLSearchParams(location.search).get('invite');location.assign(invite?'/app?invite='+encodeURIComponent(invite):'/app')}}/>}</>:path==='/demo'?<Demo2/>:<>
<section className="landing-hero landing-showcase-hero"><div className="landing-glow" aria-hidden="true"/>
 <div className="landing-hero-copy"><p className="landing-kicker">Para afiliados Shopee</p>
 <h1>Seus grupos de ofertas,<br/><span>no controle.</span></h1>
 <p>Garimpe por nicho, prepare ofertas com seu link e acompanhe o que acontece em cada grupo pelo SmartFlow.</p>
 <div className="landing-actions"><a href={entry} className="landing-cta">{signedIn?'Abrir minha operação':free?'Começar gratuitamente':data.registration_open?'Começar com o Filiauto':'Explorar o Filiauto'} <Icon name="arrow" size={19}/></a>
 <a href="#demonstracao" className="secondary inline">Ver demonstração</a></div>
 <small>Publicação depende do canal e da autorização do grupo.</small></div><LandingFlow/></section>
<section className="landing-features" id="funcionalidades"><div className="landing-section-title"><h2>Mais do que publicar ofertas</h2><p>Do garimpo à organização das suas filas.</p></div><div className="showcase-features">{features.map(([icon,title,text],index)=><article key={title}>
 <Icon name={icon}/><h3>{title}</h3><p>{text}</p>
 {rolePreviews[index]}
</article>)}</div></section>
<section className="landing-band landing-smartflow" id="smartflow">
 <div><p className="landing-kicker">SmartFlow</p><h2>Da primeira busca à última publicação. Tudo visível.</h2>
  <p>Acompanhe quais produtos entraram na fila, o motivo da escolha e o resultado do envio.</p>
  <a href="#demonstracao" className="secondary inline">Experimentar SmartFlow</a></div>
 <div className="landing-flow-detail"><small>Exemplo ilustrativo · Grupo Casa e cozinha</small>
  <div className="landing-demo-metrics">{[['8','Encontradas'],['3','Validadas'],['2','Preparadas']].map(([count,label])=>
   <div key={label}><strong>{count}</strong><span>{label}</span></div>)}</div>
  <ol><li>Garimpo concluiu a pesquisa</li><li>Preço e foto validados</li><li>Próxima publicação estimada às 14h30</li></ol>
  <small>Worker em espera · WhatsApp simulado · Nenhum envio</small></div>
</section>
<section className="landing-band" id="como-funciona"><div className="landing-section-title"><h2>Como funciona</h2></div>
 <ol className="landing-setup">{steps.map(([icon,title,description])=><li key={title}><Icon name={icon}/><strong>{title}</strong><span>{description}</span></li>)}</ol></section>
<LandingPlans data={data} annual={annual} setAnnual={setAnnual}/>
<section className="landing-band" id="faq"><div className="landing-section-title"><h2>Perguntas frequentes</h2></div>
 <div className="landing-faq">{faq.map(([question,answer])=><details key={question}><summary>{question}</summary><p>{answer}</p></details>)}</div></section>
<section className="landing-band landing-last"><h2>Menos trabalho manual. Mais controle sobre suas ofertas.</h2>
 <p>Organize sua operação e acompanhe o que acontece do garimpo ao envio.</p>
 <div className="landing-actions"><a href={entry} className="landing-cta">{signedIn?'Abrir minha operação':'Começar com o Filiauto'}</a>
 <a href="/demo" className="secondary inline">Explorar demonstração completa</a></div></section>
</>}</main><footer className="landing-footer"><Brand/><nav aria-label="Informações"><a href="/termos">Termos</a><a href="/privacidade">Privacidade</a>{data?.contact_email&&<a href={'mailto:'+data.contact_email}>Contato</a>}</nav></footer></div>}
