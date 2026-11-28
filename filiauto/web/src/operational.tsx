import {FieldFlow} from './ui'
import {NicheSelect} from './niche_select'
import {OfferTargets} from './offer_targets'
import {useEffect, useRef, useState} from 'react'
import type {Brand} from './presentation'
import {OfferHistory} from './presentation'
import {defaultArt,families} from './templates'
import {api, errorMessage, money, type Offer, type Workspace} from './api'

const blank = (): Offer => ({id: '', name: '', price_cents: 0, url: '', message: '', photo_asset: null,
  brand: 'Minha vitrine', color: '#164b3b', source: 'manual'})

export function draftPayload(data: Offer) {
  return {description:data.description||null,pending_id:data.pending_id||null,name: data.name, price_cents: data.price_cents, url: data.url, message: data.message,
    art_config:data.art_config||defaultArt(),conditions:data.conditions||{confirmed:false,previous_price_cents:null,coupon_code:''},art_template_id:data.art_template_id||null,message_template_id:data.message_template_id||null,
    commission_cents:data.commission_cents??null,rate_percent:data.rate_percent??null,rating:data.rating??null,sales:data.sales??null,discount_percent:data.discount_percent??null,
    manual_reviewed:data.manual_reviewed||false,
    original_url:data.original_url || data.url,resolved_url:data.resolved_url || '',
    photo_asset: data.photo_asset, brand: data.brand, color: data.color, source: data.source,
    verification_id: data.verification_id || null, headline: data.headline || '', niche: data.niche || '', secondary_color: data.secondary_color || '#d8ef9a', logo_asset: data.logo_asset || null}
}

export function Composer({workspace, existing, onSaved, artsEnabled,templatesEnabled=true, initialLink = ''}: {workspace: Workspace; existing: Offer | null; onSaved: () => void; artsEnabled: boolean;templatesEnabled?:boolean; initialLink?: string}) {
  const root = '/workspaces/' + workspace.tenant_id
  const [data, setData] = useState<Offer>(() => existing ? {...existing,art_config:defaultArt(),art_template_id:null} : {...blank(), brand: workspace.display_name,pending_id:new URLSearchParams(location.search).get('pending')})
  const [lookup, setLookup] = useState(existing?.url || initialLink)
  const [format, setFormat] = useState('square')
  const [remove, setRemove] = useState(false)
  const [art, setArt] = useState('')
  const [artSignature, setArtSignature] = useState('')
  const signature = JSON.stringify([data.name,data.headline || '',data.price_cents,data.brand,data.color,data.secondary_color || '#d8ef9a',data.logo_asset || null,data.photo_asset,format,remove,data.art_config||defaultArt(),data.conditions||{confirmed:false,previous_price_cents:null,coupon_code:''}])
  const showArt = !!art && artSignature === signature && !data.commercial?.review_required
  const [job, setJob] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (existing) return
    let active = true
    api<Brand>(root+'/brand').then(brand => {if(active)setData(value=>({...value,...brand,url:initialLink}))}).catch(()=>{})
    return ()=>{active=false}
  },[root])
  const [savedId, setSavedId] = useState(existing?.id || '')
  useEffect(() => {
    if (!job) return
    let active = true
    const timer = window.setInterval(async () => {
      try {
        const state = await api<{state: string; mediaId?: string; error?: string}>(root + '/jobs/' + job)
        if (!active) return
        if (state.state === 'completed') {setArt(root + '/media/' + state.mediaId); setJob(''); setNotice('Arte gerada. Você pode baixar a imagem.')}
        if (state.state === 'failed') {setNotice(state.error || 'Não foi possível gerar.'); setJob('')}
        if (state.state === 'cancelled') {setNotice('Geração cancelada.'); setJob('')}
      } catch (e) {if (active) {setNotice(errorMessage(e)); setJob('')}}
    }, 1600)
    return () => {active = false; clearInterval(timer)}
  }, [job, root])
  async function query() {
    setBusy(true); setNotice('')
    try {
      const result = await api<Offer>(root + '/lookup', 'POST', {url: lookup})
      const identity = await api<Brand>(root + '/brand').catch(()=>({brand:data.brand,color:data.color,secondary_color:data.secondary_color || '#d8ef9a',logo_asset:data.logo_asset || null}))
      setData({...blank(), ...result, ...identity,art_config:data.art_config||defaultArt(),art_template_id:data.art_template_id}); setSavedId(''); setArt('')
      setNotice('Produto consultado na API da Shopee.')
    } catch (e) {setNotice(errorMessage(e))} finally {setBusy(false)}
  }
  async function upload(file: File | undefined) {
    if (!file) return
    setBusy(true)
    try {
      const response = await fetch('/api/v1' + root + '/media', {method: 'POST', body: file, headers: {'Content-Type': file.type}})
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail)
      setData(current => ({...current, photo_asset: result.id, source: 'manual', verification_id: undefined})); setArt('')
    } catch (e) {setNotice(e instanceof Error ? e.message : 'Falha na imagem.')} finally {setBusy(false)}
  }
  async function save() {
    const result = await api<Offer>(root + '/offers' + (savedId ? '/' + savedId : ''), savedId ? 'PUT' : 'POST', draftPayload(data))
    setData(result); setSavedId(result.id); onSaved()
    return result.id
  }
  const message = () => setData({...data, message: data.name + '\n\n' + money(data.price_cents) + '\n\nConfira as condições no anúncio.\n' + data.url})
  if (workspace.role === 'reader') return <section className="panel narrow"><span className="tag">Somente leitura</span>
    <h2>{data.name}</h2><strong className="preview-price">{money(data.price_cents)}</strong>
    {data.photo_asset && <img className="art-preview" src={'/api/v1' + root + '/media/' + data.photo_asset} alt={data.name}/>}
    <label>Mensagem promocional<textarea readOnly rows={8} value={data.message}/></label></section>
  return <><div className="composer-grid"><section className="panel"><h2>Preparar oferta</h2>
      <div className="link-entry"><label>Link completo do produto<input type="url" disabled={busy || !!job} placeholder="https://shopee.com.br/product/…" value={lookup}
        onChange={e => {setLookup(e.target.value); setData({...data,url:e.target.value,original_url:e.target.value,resolved_url:'',verification_id:undefined,source:'manual'})}}/></label>
        <button className="secondary" disabled={busy || !lookup} onClick={query}>Consultar produto</button><button className="text-button" disabled={busy||!lookup} onClick={async()=>{try{await api(root+'/pending-links','POST',{url:lookup});setNotice('Link salvo como pendente, sem inventar dados do produto.')}catch(e){setNotice(errorMessage(e))}}}>Salvar link para completar depois</button></div>
      <p className="hint">Você também pode preencher os dados manualmente, com valores conferidos no anúncio.</p>
      {savedId&&<section className="commercial-review"><button type="button" className="secondary" disabled={busy||!!job||!data.url} onClick={async()=>{setBusy(true);try{
        const id=await save();const result=await api<Offer>(root+'/offers/'+id+'/revalidate','POST',{});setData(result);setNotice(result.commercial?.review_required?'A consulta exige revisão. Os dados anteriores foram preservados.':'Dados conferidos na API.');onSaved()
      }catch(error){setNotice(errorMessage(error))}finally{setBusy(false)}}}>Revalidar na Shopee</button>
      {data.commercial?.review_required&&<div className="callout"><strong>Revise antes de usar a oferta</strong><p>{data.commercial.state==='not_returned'?'A API não retornou o produto. Isso não confirma falta de estoque.':'Os dados comerciais mudaram ou foram editados.'}</p>
        {data.commercial.proposed&&<><p>Preço salvo: {money(data.price_cents)} · Preço consultado: {money(data.commercial.proposed.price_cents)}</p><button type="button" className="primary" disabled={busy} onClick={async()=>{setBusy(true);try{setData(await api<Offer>(root+'/offers/'+savedId+'/review','POST',{accept:true}));setArt('');setNotice('Dados aprovados; mensagem regenerada com o preço atual. Gere uma nova arte.');onSaved()}catch(error){setNotice(errorMessage(error))}finally{setBusy(false)}}}>Aprovar dados consultados</button></>}
        <p className="hint">Confira também os valores escritos na mensagem e no título da arte.</p><label className="check"><input type="checkbox" checked={data.manual_reviewed||false} onChange={e=>setData({...data,manual_reviewed:e.target.checked})}/>Conferi as condições no anúncio e quero salvar como dados manuais</label></div>}
      </section>}
      <form onSubmit={async e => {e.preventDefault(); setBusy(true); try {await save(); setNotice('Rascunho salvo.')} catch (failure) {setNotice(errorMessage(failure))} finally {setBusy(false)}}}>
        <fieldset className="composer-fields" disabled={busy || !!job}><FieldFlow labels={['Produto e foto','Mensagem','Revisar e salvar']} cuts={[4,7]}>
        <label>Nome do produto<input required minLength={2} maxLength={180} value={data.name} onChange={e => setData({...data, name: e.target.value, source: 'manual'})}/></label>
        <div className="form-grid"><label>Título na arte<input maxLength={90} placeholder="Título comercial curto" value={data.headline || ''} onChange={e=>setData({...data,headline:e.target.value})}/></label><NicheSelect placeholder="Sem nicho" value={data.niche || ''} change={niche=>setData({...data,niche})}/></div>
        <div className="form-grid"><label>Preço em reais<input type="number" required min={0.01} step={0.01} value={data.price_cents ? data.price_cents / 100 : ''}
          onChange={e => setData({...data, price_cents: Math.round(Number(e.target.value) * 100), source: 'manual'})}/></label>
          <label>Nome da sua marca<input required maxLength={45} value={data.brand} onChange={e => setData({...data, brand: e.target.value})}/></label></div>
        <label>Foto do produto<input type="file" accept="image/png,image/jpeg,image/webp" onChange={e => upload(e.target.files?.[0])}/></label>
        <div className="section-heading"><label htmlFor="copy">Mensagem promocional</label><button type="button" className="text-button" disabled={!data.name || !data.price_cents} onClick={message}>Gerar texto</button></div>
        <button type="button" className="secondary" disabled={!data.name||!data.price_cents||busy} onClick={async()=>{
          setBusy(true);try{
            const result=await api<{mode:string;message:string;headline:string;niche:string;category:string;reason?:string}>(root+'/ai/generate','POST',{product:draftPayload(data),tone:'direto'})
            setData(current=>({...current,message:result.message,headline:result.headline.slice(0,90),niche:current.niche||result.niche}))
            setNotice(result.mode==='deterministic'?'Texto sem IA. '+(result.reason||''):'Sugestão de IA · categoria: '+result.category+' · nicho: '+result.niche+'. Revise antes de salvar.')
          }catch(error){setNotice(errorMessage(error))}finally{setBusy(false)}
        }}>Sugerir chamada e nicho com IA</button>
        <textarea id="copy" rows={7} maxLength={3000} value={data.message} onChange={e => setData({...data, message: e.target.value})}/>
        <div className="row-actions"><button className="primary" disabled={busy}>{busy ? 'Salvando…' : 'Salvar rascunho'}</button>
          <button type="button" className="secondary" disabled={!data.message} onClick={async () => {
            try {await navigator.clipboard.writeText(data.message); setNotice('Mensagem copiada.')} catch {setNotice('Selecione o texto para copiar neste navegador.')}
          }}>Copiar texto</button></div>
        <OfferTargets workspace={workspace} save={save} disabled={busy||!!job||!data.name||!data.price_cents}/>
        </FieldFlow></fieldset>
        {savedId&&<OfferHistory key={savedId} workspace={workspace} offerId={savedId}/>}
      </form>{notice && <p className="feedback preserve" role="status">{notice}</p>}
    </section><aside className="preview-column"><section className="panel"><div className="section-heading"><h2>{families[data.art_config?.family||'vitrine_moderna']}</h2><span className="tag">{showArt ? 'Arte gerada' : 'Dados do produto'}</span></div>
      {showArt ? <img className="art-preview" src={'/api/v1' + art} alt="Arte promocional gerada"/> :
        <div className="product-preview">{data.photo_asset ? <img src={'/api/v1' + root + '/media/' + data.photo_asset} alt={data.name || 'Produto'}/> :
          <div className="image-empty">Adicione a foto para compor sua vitrine</div>}
          <div><small>{data.brand}</small><h3>{data.name || 'Nome do produto'}</h3>
            {data.price_cents > 0 && <strong className="preview-price">{money(data.price_cents)}</strong>}</div></div>}
      <div className="form-grid"><label>Formato<select value={format} onChange={e => setFormat(e.target.value)}>
        <option value="square">Quadrado · 1080 × 1080</option><option value="portrait">Vertical · 1080 × 1350</option><option value="story">Story · 1080 × 1920</option></select></label>
        <label>Cor da marca<input type="color" value={data.color} onChange={e => setData({...data, color: e.target.value})}/></label></div>
      <label className="check"><input type="checkbox" checked={remove} onChange={e => setRemove(e.target.checked)}/>Remover fundo branco nas bordas</label>
      <p className="hint">Revise bordas e produtos brancos. O original é preservado e você pode gerar sem recorte.</p>
      {!showArt && <p className="hint">{art ? 'Os dados mudaram. Gere novamente para atualizar a arte.' : 'Gere a arte para ver a composição final com sua identidade visual.'}</p>}
      {!artsEnabled && <p className="hint">O Estúdio não está habilitado para esta operação.</p>}
        <button className="primary full" disabled={!artsEnabled || busy || !!job || !!data.commercial?.review_required || !data.photo_asset || !data.name || !data.price_cents} onClick={async () => {
          setBusy(true); setArt('')
        try {const id = await save(); const task = await api<{id: string}>(root + '/offers/' + id + '/art', 'POST', {format, remove_background: remove}); setArtSignature(signature); setJob(task.id); setNotice('Arte na fila de geração.')}
        catch (e) {setNotice(errorMessage(e))} finally {setBusy(false)}
      }}>{job ? 'Gerando arte…' : 'Gerar arte'}</button>
      {job && <button className="secondary full" onClick={async () => {
        try {const result = await api<{state: string}>(root + '/jobs/' + job + '/cancel', 'POST', {});
          if (result.state === 'cancelled') {setJob(''); setNotice('Geração cancelada. Você pode gerar novamente.')}
          else setNotice('A geração já terminou. Aguarde a atualização da prévia.')
        } catch (e) {setNotice(errorMessage(e))}
      }}>Cancelar geração</button>}
      {data.url&&<button type="button" className="secondary full" onClick={async()=>{try{await navigator.clipboard.writeText(data.url);setNotice('Link de afiliado copiado. O PNG não tem link clicável; adicione-o no recurso de link do canal quando disponível.')}catch{setNotice('Selecione o link da oferta para copiar neste navegador.')}}}>Copiar link de afiliado para acompanhar a arte</button>}
      {showArt && <a className="download" href={'/api/v1' + art} download="filiauto-oferta.png">Baixar PNG</a>}
    </section></aside></div>
  </>
}
