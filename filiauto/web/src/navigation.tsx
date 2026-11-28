import {SupportContact} from './support_contact'
import {useEffect,useState} from 'react'
import {api} from './api'
import {Icon} from './ui'
import {NavigationCards} from './navigation_cards'
import {Library} from './presentation'
import type {Offer,Workspace} from './api'
export type Area={id:string;label:string;items:{id:string;label:string}[]}
const groups:Area[]=[
 {id:'home',label:'Início',items:[{id:'home',label:'Visão geral'},{id:'onboarding',label:'Primeiros passos'}]},
 {id:'destinations',label:'Meus grupos',items:[{id:'destinations',label:'Grupos e regras'}]},
 {id:'offers',label:'Ofertas manuais',items:[{id:'offers',label:'Ofertas manuais'}]},
 {id:'scout',label:'Garimpo',items:[{id:'scout',label:'Encontrar produtos'}]},
 {id:'automations',label:'Automações',items:[{id:'automations',label:'Automações'}]},
 {id:'studio',label:'Criar arte',items:[{id:'studio',label:'Criar arte'}]},
 {id:'results',label:'Resultados',items:[{id:'results',label:'Vendas e comissões'}]},
 {id:'ai',label:'Inteligência artificial',items:[{id:'ai',label:'Inteligência artificial'}]},
 {id:'settings',label:'Configurações',items:[{id:'integrations',label:'Integrações'},{id:'private_bot',label:'Bot e operadores autorizados'},{id:'brand',label:'Minha marca'},{id:'security',label:'Conta e segurança'}]},
];
export function areasFor(allowed:string[],canWrite:boolean):Area[]{return groups.map(g=>({...g,items:g.items.filter(i=>allowed.includes(i.id)||i.id==='composer'&&canWrite)})).filter(g=>g.items.length>0)}
export function NavigationAreas({areas,section,navigate}:{areas:Area[];section:string;navigate:(id:string)=>void}){return <nav aria-label="Áreas de trabalho">{[['',areas.filter(a=>['home','destinations'].includes(a.id))],['Divulgação',areas.filter(a=>['offers','scout','automations'].includes(a.id))],['Ferramentas',areas.filter(a=>['studio','results','ai'].includes(a.id))],['',areas.filter(a=>a.id==='settings')]].map(([label,entries])=><div className="nav-category" key={String(label)}><p className="nav-category-label">{String(label)}</p>{(entries as Area[]).map(area=><button key={area.id} aria-label={area.label} title={area.label} aria-current={area.items.some(item=>item.id===section)?'page':undefined} onClick={()=>navigate(area.id==='automations'?area.items[0].id:area.items.find(item=>item.id===area.id)?.id||area.items[0].id)}><Icon name={area.id} size={18}/><span className="nav-label">{area.label}</span></button>)}</div>)}</nav>}
const contextDetails: Record<string, [string, string]> = {
  home: ['Acompanhar a operação', 'home'],
  onboarding: ['Configurar a operação', 'settings'],
  integrations: ['Gerenciar conexões', 'integrations'],
  private_bot: ['Controlar o atendimento', 'whatsapp'],
  brand: ['Personalizar suas artes', 'studio'],
  security: ['Gerenciar senha e sessões', 'lock'],
}

export function ContextTabs({areas,section,navigate}:{areas:Area[];section:string;navigate:(id:string)=>void}) {
  const area=areas.find(candidate=>candidate.items.some(item=>item.id===section))
  if(!area || area.items.length<2)return null
  return <NavigationCards label={area.label} selected={section} select={navigate} route items={area.items.map(item=>{
    const [description,icon]=contextDetails[item.id]||['',area.id]
    return {id:item.id,title:item.label,description,icon}
  })}/>
}
export function ProfileMenu({navigate,admin,logout,workspace}:{navigate:(id:string)=>void;admin:boolean;logout:()=>void;workspace?:Workspace}){const [plan,setPlan]=useState('Plano e assinatura');useEffect(()=>{if(workspace?.role==='owner')api<{free_fallback?:{name:string};subscription?:{plan_snapshot:{name:string}}}>('/workspaces/'+workspace.tenant_id+'/billing').then(p=>setPlan(p.free_fallback?.name||p.subscription?.plan_snapshot?.name||'Plano e assinatura')).catch(()=>{});else setPlan('Plano e assinatura')},[workspace?.tenant_id]);return <details className="profile-menu"><summary aria-label="Abrir Minha conta"><span className="profile-avatar"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><circle cx="12" cy="8" r="3"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/></svg></span><span><strong>Minha conta</strong><small>{plan}</small></span><span className="profile-chevron">⌃</span></summary><div><button onClick={()=>navigate('security')}>Dados pessoais e segurança</button><a href="/conta/assinatura">Minha assinatura e plano atual</a><a href="/conta/assinatura">Limites, pagamentos e faturas</a><a href="/conta/assinatura">Alterar plano</a><a href="/conta/cancelar">Cancelar assinatura</a><a href="/conta/recuperar">Recuperar assinatura</a>{admin&&<a href="/admin">Administração global ↗</a>}<a href="/app?area=support">Mini tutoriais</a><SupportContact/><button onClick={logout}>Sair</button></div></details>}
export function StudioStart({workspace,open,create}:{workspace:Workspace;open:(offer:Offer)=>void;create:()=>void}){return <><section className="panel"><p className="eyebrow">ESTÚDIO DE ARTES</p><h2>Comece pelo seu produto.</h2><p>Escolha uma oferta para abrir a foto, o preço, a mensagem e o compositor no mesmo contexto. Os modelos e a identidade visual ficam nas abas acima.</p>{workspace.role!=='reader'&&<button className="primary" onClick={create}>Preparar produto e arte</button>}</section><Library workspace={workspace} open={open} onChanged={()=>{}}/></>}
