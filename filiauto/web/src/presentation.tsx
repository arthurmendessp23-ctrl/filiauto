import {useEffect, useState} from 'react'
import {api, ApiError, errorMessage, money, type Offer, type Workspace} from './api'

type LibraryPage = {items: Offer[]; total: number; all_total: number; favorite_total: number; pages: number; niches: string[]}
const empty: LibraryPage = {items: [], total: 0, all_total: 0, favorite_total: 0, pages: 1, niches: []}
export function Library({workspace, open, onChanged,initialFavorite=false}: {workspace: Workspace; open: (item: Offer) => void; onChanged: () => void;initialFavorite?:boolean}) {
  const root = '/workspaces/' + workspace.tenant_id
  const defaults=()=>({search:'',source:'',niche:'',status:'',favorite:initialFavorite,minimum:'',maximum:'',since:'',order:'recent'})
  const [filters, setFilters] = useState(defaults)
  const [page, setPage] = useState(1)
  const [view, setView] = useState('cards')
  const [result, setResult] = useState(empty)
  const [busy, setBusy] = useState(true)
  const [notice, setNotice] = useState('')
  const [version, setVersion] = useState(0)
  const [selected,setSelected] = useState<string[]>([])
  const [acting,setActing] = useState(false)
  const [actionNotice,setActionNotice] = useState('')
  useEffect(() => {
    let active = true; let retry: ReturnType<typeof setTimeout>; setBusy(true); setNotice('')
    const timer = setTimeout(() => {
      const values = {...filters, minimum: filters.minimum ? String(Math.round(Number(filters.minimum)*100)) : '0',
        maximum: filters.maximum ? String(Math.round(Number(filters.maximum)*100)) : '100000000', favorite: String(filters.favorite), page: String(page)}
      api<LibraryPage>(root + '/library?' + new URLSearchParams(values)).then(data => {if(active) {setResult(data);setPage(p=>Math.min(p,data.pages))}})
        .catch(e => {if(active) {setNotice(errorMessage(e));if(e instanceof ApiError && e.status===503)retry=setTimeout(()=>setVersion(v=>v+1),2500)}}).finally(() => {if(active) setBusy(false)})
    }, 220)
    return () => {active = false; clearTimeout(timer);clearTimeout(retry)}
  }, [root, filters, page, version])
  const change = (key: string, value: string | boolean) => {setFilters(f => ({...f, [key]: value})); setPage(1);setSelected([])}
  const select = (ids:string[],enabled:boolean) => setSelected(old=>{
    const next=enabled?[...new Set([...old,...ids])]:old.filter(id=>!ids.includes(id))
    if(next.length>50){setActionNotice('Selecione até 50 ofertas por ação.');return old}return next
  })
  async function bulk(action:string) {
    setActing(true)
    try {
      const response=await api<{results:{id:string;status:string;error?:string}[]}>(root+'/offers/bulk','POST',{ids:selected,action})
      const done=response.results.filter(row=>row.status==='done')
      setSelected(old=>old.filter(id=>!done.some(row=>row.id===id)))
      setActionNotice(done.length+' oferta(s) processada(s). '+response.results.filter(row=>row.status!=='done').map(row=>row.error).join(' '))
      setVersion(v=>v+1);onChanged()
    } catch(error){setActionNotice(errorMessage(error))}finally{setActing(false)}
  }
  return <section className="library-surface">
    <div className="context-tabs" role="group" aria-label="Situação das ofertas">{[['','Todas'],['draft','Rascunhos'],['review','Aguardando revisão'],['archived','Arquivadas']].map(([value,label])=><button key={value} aria-pressed={filters.status===value} className={filters.status===value?'primary':'secondary'} onClick={()=>change('status',value)}>{label}</button>)}<button className="text-button" onClick={()=>{setFilters(defaults());setSelected([]);setPage(1)}}>Limpar filtros</button></div>
    <div className="library-toolbar"><label className="search-field">Pesquisar ofertas<input type="search" placeholder="Nome do produto…" value={filters.search} onChange={e => change('search', e.target.value)}/></label>
      <label>Ordenar<select aria-label="Ordenar" value={filters.order} onChange={e => change('order', e.target.value)}><option value="recent">Mais recentes</option><option value="oldest">Mais antigas</option><option value="price_asc">Menor preço</option><option value="price_desc">Maior preço</option><option value="name">Nome A–Z</option></select></label>
      <div className="segmented" aria-label="Visualização"><button aria-pressed={view==='cards'} onClick={() => setView('cards')}>Cards</button><button aria-pressed={view==='list'} onClick={() => setView('list')}>Lista</button></div></div>
    <details className="filter-drawer"><summary>Filtros da biblioteca</summary><div className="filter-grid">
      <label>Nicho<select aria-label="Nicho" value={filters.niche} onChange={e=>change('niche',e.target.value)}><option value="">Todos os nichos</option>{result.niches.map(n=><option key={n}>{n}</option>)}</select></label>
      <label>Origem<select aria-label="Origem" value={filters.source} onChange={e=>change('source',e.target.value)}><option value="">Todas</option><option value="manual">Preenchimento manual</option><option value="shopee">Shopee API</option></select></label>
      <label>Status<select aria-label="Status" value={filters.status} onChange={e=>change('status',e.target.value)}><option value="">Todos</option><option value="draft">Rascunho</option><option value="review">Aguardando revisão</option><option value="archived">Arquivadas</option></select></label>
      <label>Preço mínimo (R$)<input type="number" min="0" step="0.01" value={filters.minimum} onChange={e=>change('minimum',e.target.value)}/></label>
      <label>Preço máximo (R$)<input type="number" min="0" step="0.01" value={filters.maximum} onChange={e=>change('maximum',e.target.value)}/></label>
      <label>Atualizadas desde<input type="date" value={filters.since} onChange={e=>change('since',e.target.value)}/></label>
    </div></details>
    <div className="section-heading"><p className="muted">{result.total} {result.total===1?'oferta encontrada':'ofertas encontradas'}</p><label className="check"><input type="checkbox" checked={filters.favorite} onChange={e=>change('favorite',e.target.checked)}/>Só favoritos</label></div>
    {notice && <p role="alert" className="error">{notice}</p>}
    {actionNotice && <p role="status" className="feedback">{actionNotice}</p>}
    {workspace.role!=='reader' && <div className="bulk-toolbar"><label className="check"><input type="checkbox" disabled={busy||acting||!result.items.length} checked={!!result.items.length&&result.items.every(item=>selected.includes(item.id))} onChange={e=>select(result.items.map(item=>item.id),e.target.checked)}/>Selecionar página</label><span aria-live="polite">{selected.length} selecionada(s)</span>
      <button className="secondary" disabled={!selected.length||busy||acting} onClick={()=>bulk('duplicate')}>Duplicar</button><button className="secondary" disabled={!selected.length||busy||acting} onClick={()=>bulk(filters.status==='archived'?'restore':'archive')}>{filters.status==='archived'?'Restaurar':'Arquivar'}</button></div>}
    {busy ? <div className="skeleton-grid" aria-label="Carregando ofertas">{[1,2,3].map(v=><div key={v} className="skeleton tile"/>)}</div> :
      !result.items.length ? <div className="empty-illustration"><span aria-hidden="true">◇</span><h2>{filters.search ? 'Nenhuma oferta com esse nome.' : 'Sua biblioteca está pronta para começar.'}</h2><p>Cadastre uma oferta ou ajuste os filtros para encontrar seus produtos.</p></div> :
      <div className={view === 'cards' ? 'offer-grid upgraded' : 'offer-list'}>{result.items.map(item=><article className="offer-card" key={item.id}>
        <div className="offer-photo">{item.photo_asset ? <img loading="lazy" src={'/api/v1'+root+'/media/'+item.photo_asset} alt={item.name}/> : <span>Sem foto</span>}<span className="tag">{item.status==='archived'?'Arquivada':item.commercial?.review_required?'Aguardando revisão':'Rascunho'}</span>{workspace.role!=='reader'&&<label className="offer-select"><input type="checkbox" aria-label={'Selecionar '+item.name} checked={selected.includes(item.id)} disabled={acting||busy} onChange={e=>select([item.id],e.target.checked)}/></label>}</div>
        <div className="offer-info"><small>{item.source === 'shopee' ? 'Consultado na Shopee' : 'Preço informado manualmente'}</small><h3 title={item.name}>{item.name}</h3>
          <strong>{money(item.price_cents)}</strong><p className="hint">Salvo em {item.updatedAt ? new Date(item.updatedAt).toLocaleDateString('pt-BR') : '—'} · {item.niche || 'Sem nicho'}</p>
          <div className="row-actions"><button className="secondary" onClick={()=>open(item)}>Abrir oferta</button><button className="text-button" aria-pressed={item.favorite} onClick={async()=>{
            try{await api(root+'/offers/'+item.id+'/favorite','PUT',{enabled:!item.favorite});setVersion(v=>v+1);onChanged()}catch(e){setNotice(errorMessage(e))}
          }}>{item.favorite?'Remover favorito':'Favoritar'}</button></div></div>
      </article>)}</div>}
    <div className="pagination"><button className="secondary" disabled={busy || page===1} onClick={()=>setPage(p=>p-1)}>Anterior</button><span>Página {page} de {result.pages}</span><button className="secondary" disabled={busy || page>=result.pages} onClick={()=>setPage(p=>p+1)}>Próxima</button></div>
    <OfferHistory workspace={workspace}/>
  </section>
}

export function OfferHistory({workspace,offerId}:{workspace:Workspace;offerId?:string}) {
  type Entry={id:string;at:string;action?:string;snapshot?:{name:string;price_cents:number;message:string}}
  const [rows,setRows]=useState<Entry[]>([])
  const [cursor,setCursor]=useState<string|null>(null)
  const [loaded,setLoaded]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  async function load(more=false){setBusy(true);try{
    const path='/workspaces/'+workspace.tenant_id+(offerId?'/offers/'+offerId+'/versions':'/history-page')
    const data=await api<{items:Entry[];next_cursor:string|null}>(path+(more&&cursor?'?before='+encodeURIComponent(cursor):''))
    setRows(old=>more?[...old,...data.items]:data.items);setCursor(data.next_cursor);setLoaded(true);setError('')
  }catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
  return <details className="history-panel" onToggle={e=>{if(e.currentTarget.open&&!loaded&&!busy)load()}}><summary>{offerId?'Histórico de versões':'Histórico da operação'}</summary>
    <p className="hint">O versionamento detalhado começa neste incremento; os eventos anteriores disponíveis continuam preservados.</p>
    {error&&<p role="alert" className="error">{error}</p>}{rows.map(row=><div className="list-row" key={row.id}><div><strong>{row.snapshot?.name||({'draft.saved':'Rascunho salvo','draft.archive':'Oferta arquivada','draft.restore':'Oferta restaurada','draft.duplicated':'Oferta duplicada','art.requested':'Arte solicitada','brand.saved':'Identidade visual salva'} as Record<string,string>)[row.action||'']||'Alteração registrada'}</strong>{row.snapshot&&<><p>{money(row.snapshot.price_cents)}</p><p className="preserve">{row.snapshot.message}</p></>}</div><time>{new Date(row.at).toLocaleString('pt-BR')}</time></div>)}
    {loaded&&!rows.length&&<p className="hint">Nenhum registro disponível neste histórico.</p>}{(cursor||!loaded)&&<button type="button" className="secondary" disabled={busy} onClick={()=>load(loaded)}>{busy?'Carregando…':'Carregar histórico'}</button>}</details>
}

export type Brand = {brand: string; color: string; secondary_color: string; logo_asset: string | null}
function inkFor(color: string) {return [1,3,5].reduce((sum,index,i)=>sum+parseInt(color.slice(index,index+2),16)*[.2126,.7152,.0722][i],0)>150?'#123525':'#ffffff'}
export function BrandEditor({workspace}: {workspace: Workspace}) {
  const root = '/workspaces/'+workspace.tenant_id
  const [brand,setBrand]=useState<Brand | null>(null)
  const [notice,setNotice]=useState('')
  const [busy,setBusy]=useState(false)
  useEffect(()=>{api<Brand>(root+'/brand').then(setBrand).catch(e=>setNotice(errorMessage(e)))},[root])
  if(!brand) return notice ? <p role="alert" className="error">{notice}</p> : <div role="status" className="skeleton tile">Carregando identidade…</div>
  return <div className="brand-editor"><section className="panel"><p className="eyebrow">IDENTIDADE DA SUA OPERAÇÃO</p><h2>Uma marca reconhecível em cada oferta.</h2>
    <form onSubmit={async e=>{e.preventDefault();setBusy(true);try{await api(root+'/brand','PUT',brand);setNotice('Identidade visual salva. Será aplicada às novas ofertas.')}catch(error){setNotice(errorMessage(error))}finally{setBusy(false)}}}>
      <label>Nome da marca<input required maxLength={45} value={brand.brand} onChange={e=>setBrand({...brand,brand:e.target.value})}/></label>
      <div className="form-grid"><label>Cor principal<input type="color" value={brand.color} onChange={e=>setBrand({...brand,color:e.target.value})}/></label>
        <label>Cor secundária<input type="color" value={brand.secondary_color} onChange={e=>setBrand({...brand,secondary_color:e.target.value})}/></label></div>
      <label>Logomarca<input type="file" accept="image/png,image/jpeg,image/webp" disabled={busy || workspace.role!=='owner'} onChange={async e=>{
        const file=e.target.files?.[0];if(!file)return;setBusy(true)
        try{const response=await fetch('/api/v1'+root+'/media',{method:'POST',body:file});const data=await response.json();if(!response.ok)throw new Error(data.detail);setBrand({...brand,logo_asset:data.id});setNotice('Logomarca carregada. Salve a identidade para concluir.')}catch(error){setNotice(error instanceof Error?error.message:'Falha no upload.')}finally{setBusy(false)}
      }}/></label>
      {brand.logo_asset && workspace.role==='owner' && <button type="button" className="text-button" onClick={()=>setBrand({...brand,logo_asset:null})}>Remover logomarca</button>}
      <button className="primary" disabled={busy || workspace.role!=='owner'}>Salvar identidade</button>
    </form>{notice && <p role="status" className="feedback">{notice}</p>}</section>
    <aside className="brand-swatch" style={{background:brand.color,color:inkFor(brand.color)}}>{brand.logo_asset && <img alt="Logomarca da operação" src={'/api/v1'+root+'/media/'+brand.logo_asset}/>}<p>SUA PRÓXIMA<br/>GRANDE OFERTA.</p><span style={{background:brand.secondary_color,color:inkFor(brand.secondary_color)}}>{brand.brand}</span></aside></div>
}
