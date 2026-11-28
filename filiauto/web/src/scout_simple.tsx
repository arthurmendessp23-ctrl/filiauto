import {ScoutFilters,emptyScoutCriteria,scoutPayload} from './scout_filters'
import {useEffect,useState} from 'react'
import {api,errorMessage,money,type Workspace,type Offer} from './api'
import {Empty,Icon,ProductPhoto} from './ui'
import './scout_list.css'
type Candidate={id:string;name:string;price_cents:number;image_url?:string|null;commission_cents?:number|null;discount_percent:number|null;rate_percent:number|null;rating:number|null;product_url:string}
type SearchCursor={page:number;keyword_index:number}
const decimal = new Intl.NumberFormat('pt-BR',{maximumFractionDigits:2})

export function ScoutPanel({workspace,onArt,suggestedNiche=''}:{workspace:Workspace;onArt:(offer:Offer)=>void;suggestedNiche?:string}){
 const root='/workspaces/'+workspace.tenant_id,[criteria,setCriteria]=useState(emptyScoutCriteria),[keyword,setKeyword]=useState(''),[items,setItems]=useState<Candidate[]>([]),[next,setNext]=useState<SearchCursor|null>(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState('')
 const [cachedAt,setCachedAt]=useState<string|null>(null)
 useEffect(()=>{if(suggestedNiche)setCriteria(previous=>previous===emptyScoutCriteria?{...previous,niche:suggestedNiche}:previous)},[suggestedNiche])
 async function search(cursor:SearchCursor={page:1,keyword_index:0}){
  setBusy(true);setNotice('')
  try{
   const p=await api<{items:Candidate[];next:SearchCursor|null;cached:boolean;queried_at:string}>(root+'/scout/discover','POST',{...scoutPayload(criteria),keyword,...cursor})
   setItems(p.items);setNext(p.next);setCachedAt(p.cached?p.queried_at:null)
   if(!p.items.length)setNotice('Nenhum produto retornado para estes critérios. Ajuste o nicho ou palavra-chave.')
  }catch(e){setItems([]);setNext(null);setCachedAt(null);setNotice(errorMessage(e))}
  finally{setBusy(false)}
 }
 async function prepare(id:string, art=false){setBusy(true);setNotice('');try{
  const p=await api<{results:{offer_id?:string;detail?:string}[]}>(root+'/scout/approve','POST',{ids:[id]})
  const oid=p.results[0]?.offer_id
  if(!oid){setNotice(p.results[0]?.detail||'Não foi possível preparar este produto.');return}
  if(art){
   const offer=await api<Offer>(root+'/offers/'+oid)
   onArt(offer)
   return
  }
  await api(root+'/links/from-offer','POST',{offer_id:oid})
  setNotice('Produto adicionado às Ofertas manuais.')
 }catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}

 return <div className="reference-scout">
  <section className="panel">
   <div className="premium-section-title"><span><Icon name="scout"/></span><h2>Pesquisar produtos</h2></div>
   <form onSubmit={e=>{e.preventDefault();search()}}>
    <ScoutFilters collapseExtras value={criteria} change={value=>{setCriteria(value);setNext(null)}}/>
    <label>Produto ou palavra-chave (opcional)<input maxLength={120} placeholder="Ex.: frigideira antiaderente" value={keyword} onChange={e=>{setKeyword(e.target.value);setNext(null)}}/></label>
    <button className="primary" disabled={busy||workspace.role!=='owner'}>{busy?'Buscando ofertas…':'Encontrar ofertas'}</button>
   </form>
  </section>
  {notice&&<p className="feedback" role="status">{notice} {notice.startsWith('Produto adicionado')&&<a href="/app?area=offers">Abrir Ofertas manuais</a>}</p>}
  {cachedAt&&<p className="muted">Resultados em cache · consultados às {new Date(cachedAt).toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'})}</p>}
  {!items.length&&!busy&&!notice&&<Empty title="Pronto para garimpar">Escolha um nicho ou pesquise um produto da Shopee.</Empty>}
  <div className="scout-product-list">{items.map(item=><article className="panel scout-product" key={item.id}>
   <ProductPhoto src={item.image_url?'/api/v1'+root+'/scout/candidates/'+item.id+'/image':null} name={item.name}/>
   <div className="scout-product-copy">
    <h3>{item.name}</h3>
    {item.rating!=null&&<small><span className="scout-star" aria-hidden="true">★</span> {decimal.format(item.rating)}/5</small>}
    <strong className="scout-product-price">{money(item.price_cents)}</strong>
    {item.discount_percent!=null&&item.discount_percent>0&&<small className="scout-benefit">{decimal.format(item.discount_percent)}% de desconto</small>}
    {(item.rate_percent!=null||item.commission_cents!=null)&&<div className="scout-commission">
     {item.rate_percent!=null&&<small>Taxa de comissão: {decimal.format(item.rate_percent)}%</small>}
     {item.commission_cents!=null&&<strong className="scout-benefit">Comissão estimada: {money(item.commission_cents)}</strong>}
    </div>}
   </div>
   <div className="scout-product-actions">
    <a className="secondary" href={item.product_url} target="_blank" rel="noreferrer">Ver produto</a>
    <button className="primary" disabled={busy||workspace.role!=='owner'} onClick={()=>prepare(item.id)}>Adicionar oferta</button>
    <details><summary aria-label="Mais ações">⋯</summary><button className="secondary" disabled={busy||workspace.role!=='owner'} onClick={()=>prepare(item.id,true)}>Criar arte</button></details>
   </div>
  </article>)}</div>
  {next&&<button className="secondary" disabled={busy} onClick={()=>search(next)}>Mais produtos</button>}
 </div>
}
