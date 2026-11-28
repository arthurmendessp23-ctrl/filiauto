import {useEffect,useState} from 'react'
import {api,errorMessage,money,type Workspace,type Offer,type ArtConfig} from './api'
import {defaultArt} from './templates'
import './studio_editor.css'

const kits={
 impacto:{label:'Oferta Imperdível',colors:['#8B37F7','#B846FD','#FFD540','#11071D','#FFFFFF','#FFD540','#FFD540','#C26EFF']},
 premium:{label:'Premium',colors:['#804071','#A76287','#F1CB9F','#190D19','#FFF6ED','#FFE3C4','#EBC79C','#CB9E79']},
 relampago:{label:'Promo Relâmpago',colors:['#5E24E4','#AB33FF','#FFDA34','#120822','#FFFFFF','#FFDA34','#FFDA34','#B378FF']},
 moderno:{label:'Moderno',colors:['#524DCF','#7954AB','#D6C0FF','#13162D','#F7F4FF','#E9D7FF','#D6C0FF','#9DA1EE']},
} as const
const colorFields={primary:'Principal',secondary:'Secundária',accent:'Destaque',background:'Fundo',title:'Títulos',price:'Preços',button:'Botão',border:'Bordas'} as const
type Colors=Record<keyof typeof colorFields,string>
type Model=keyof typeof kits
type Format='story'|'portrait'|'square'
type LinkMode='cta'|'visible'|'qr'
type Look={model:Model;colors:Colors;font:'padrao'|'serif'|'condensada';price_style:'destaque'|'cartao';cta:string;link_mode:LinkMode;
 show_previous:boolean;badge:boolean;decoration:boolean;shadow:boolean;glow:boolean;show_brand:boolean;price_from:boolean}
type Config=ArtConfig&{studio:Look}
type Palette={id:string;name:string;colors:Colors}
type Palettes={items:Palette[];default:string|null;revision:number}
type SavedModel={id:string;name:string;version:number;config:Config;headline:string;identity?:{brand:string;logo_asset:string|null}}
type PhotoFields={name:string;description:string;headline:string;price:string;previous:string;confirmed:boolean;url:string;brand:string;photo_asset:string|null;logo_asset:string|null;priceFrom:boolean}
const allowedFormats={story:{label:'Stories e Status',size:'1080 × 1920'},portrait:{label:'Feed vertical',size:'1080 × 1350'},square:{label:'Post quadrado',size:'1080 × 1080'}}
const blank=(brand:string):PhotoFields=>({name:'',description:'',headline:'',price:'',previous:'',confirmed:false,url:'',brand,photo_asset:null,logo_asset:null,priceFrom:false})
const numberFormat=new Intl.NumberFormat('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2})
const priceField=(cents?:number|null)=>cents?numberFormat.format(cents/100):''
function parsePrice(input:string){
 const clean=input.trim().replace(/^R\$\s*/,'')
 if(!/^(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?$/.test(clean))return 0
 const value=Math.round(Number(clean.replace(/\./g,'').replace(',','.'))*100)
 return value>0&&value<=100000000?value:0
}
const validColor=(value:string)=>/^#[a-f\d]{6}$/i.test(value)
function kit(model:Model):Look {
 const colors=Object.fromEntries(Object.keys(colorFields).map((name,index)=>[name,kits[model].colors[index]])) as Colors
 return {model,colors,font:model==='premium'?'serif':'padrao',price_style:model==='premium'?'cartao':'destaque',cta:'Confira a oferta',
  link_mode:'cta',show_previous:true,badge:model!=='premium'&&model!=='moderno',decoration:true,shadow:true,glow:true,show_brand:true,price_from:false}
}
const validLink=(value:string)=>{
 try{const parsed=new URL(value);return /^https:\/\//i.test(value)&&!/[\s\\\x00-\x1f\x7f]/.test(value)&&!parsed.username&&!parsed.password}catch{return false}
}
const photoFields=(offer:Offer,previous:PhotoFields):PhotoFields=>({...previous,name:offer.name,description:(offer.description||'').slice(0,140),
 price:priceField(offer.price_cents),photo_asset:offer.photo_asset,url:offer.url,
 previous:offer.conditions?.confirmed?priceField(offer.conditions.previous_price_cents):'',
 confirmed:Boolean(offer.conditions?.confirmed&&offer.conditions.previous_price_cents),
 priceFrom:Boolean(offer.maximum_price_cents&&offer.maximum_price_cents>offer.price_cents)})

function StudioColor({label,value,change}:{label:string;value:string;change:(value:string)=>void}){
 const [text,setText]=useState(value)
 useEffect(()=>setText(value),[value])
 return <label className="studio-color">{label}<span>
  <input type="color" aria-label={'Selecionar cor '+label.toLowerCase()} value={value} onChange={e=>change(e.target.value)}/>
  <input aria-label={'HEX '+label.toLowerCase()} maxLength={7} value={text} onChange={e=>{const next=e.target.value;setText(next);if(validColor(next))change(next)}}
   onBlur={()=>setText(value)} spellCheck={false}/>
 </span></label>
}

export function StudioSimple({workspace,initialOffer}:{workspace:Workspace;initialOffer?:Offer|null}){
 const root='/workspaces/'+workspace.tenant_id
 const writable=workspace.role!=='reader'
 const [product,setProduct]=useState(()=>initialOffer?photoFields(initialOffer,blank(workspace.display_name.slice(0,45))):blank(workspace.display_name.slice(0,45)))
 const [config,setConfig]=useState<Config>({...defaultArt(),studio:kit('impacto')})
 const [format,setFormat]=useState<Format>('story'),[remove,setRemove]=useState(false),[tab,setTab]=useState<'edit'|'preview'>('edit')
 const [notice,setNotice]=useState(''),[busy,setBusy]=useState(false)
 const [job,setJob]=useState<{id:string;signature:string}|null>(null)
 const [file,setFile]=useState<{id:string;signature:string}|null>(null)
 const [shareFile,setShareFile]=useState<{source:string;image:File}|null>(null)
 const [preview,setPreview]=useState<{url:string;signature:string;warning:string}|null>(null)
 const [previewError,setPreviewError]=useState(''),[retry,setRetry]=useState(0)
 const [palettes,setPalettes]=useState<Palettes|null>(null),[paletteId,setPaletteId]=useState(''),[paletteName,setPaletteName]=useState('')
 const [models,setModels]=useState<SavedModel[]|null>(null),[modelId,setModelId]=useState(''),[modelName,setModelName]=useState('')
 const style=config.studio, price=parsePrice(product.price), previous=parsePrice(product.previous)
 const linkValid=validLink(product.url), oldPriceValid=previous>price&&price>0&&product.confirmed
 const artwork={name:product.name,description:product.description,headline:product.headline,brand:product.brand,photo_asset:product.photo_asset,logo_asset:product.logo_asset,
  price_cents:price,previous_price_cents:oldPriceValid?previous:null,url:linkValid?product.url:'',format,remove_background:remove,
  config:{...config,studio:{...style,cta:style.cta.trim()||'Confira a oferta',price_from:product.priceFrom}}}
 const signature=JSON.stringify(artwork)
 const downloadable=file?.signature===signature?'/api/v1'+root+'/media/'+file.id:''
 const locked=busy||!!job
 const ready=Boolean(product.name.trim().length>=2&&price&&product.photo_asset&&linkValid&&(!product.previous.trim()||oldPriceValid))

 useEffect(()=>{
  const request=new AbortController()
  api<Palettes>(root+'/studio/palettes','GET',undefined,request.signal).then(value=>{
   setPalettes(value)
   const preferred=value.items.find(row=>row.id===value.default)
   if(preferred){
    setConfig(current=>({...current,studio:{...current.studio,colors:preferred.colors}}))
    setPaletteId(preferred.id);setPaletteName(preferred.name)
   }
  }).catch(error=>{if(!request.signal.aborted)setNotice(errorMessage(error))})
  api<{brand?:string;logo_asset?:string|null}>(root+'/brand','GET',undefined,request.signal).then(brand=>{
   setProduct(current=>({...current,brand:brand.brand||current.brand,logo_asset:brand.logo_asset||current.logo_asset}))
  }).catch(()=>{})
  async function loadModels(){
   const rows:SavedModel[]=[]
   let after=''
   do{
    const page=await api<{items:SavedModel[];next_cursor:string|null}>(root+'/templates/arts?'+new URLSearchParams({before:after}),'GET',undefined,request.signal)
    rows.push(...page.items.filter(item=>item.config.studio));after=page.next_cursor||''
   }while(after&&rows.length<100)
   setModels(rows)
  }
  void loadModels().catch(()=>{})
  return()=>request.abort()
 },[root])

 useEffect(()=>{
  const controller=new AbortController()
  let timer:number, attempts=0
  async function renderPreview(){
   setPreviewError('')
   try{
    const response=await fetch('/api/v1'+root+'/studio/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:signature,signal:controller.signal})
    if(response.status===429){
     if(!controller.signal.aborted&&attempts++<2)timer=window.setTimeout(renderPreview,800)
     else if(!controller.signal.aborted)setPreviewError('A prévia está ocupada. Tente atualizar em instantes.')
     return
    }
    if(!response.ok)throw new Error('Confira a foto e os dados da arte.')
    const blob=await response.blob()
    if(!controller.signal.aborted)setPreview({url:URL.createObjectURL(blob),signature,warning:response.headers.get('X-Studio-Link-Warning')||''})
   }catch(error){if(!controller.signal.aborted)setPreviewError(error instanceof Error?error.message:'Prévia indisponível.')}
  }
  timer=window.setTimeout(renderPreview,330)
  return()=>{clearTimeout(timer);controller.abort()}
 },[root,signature,retry])
 useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview.url)},[preview])

 useEffect(()=>{
  if(!downloadable||typeof navigator.share!=='function'||typeof navigator.canShare!=='function')return
  const request=new AbortController()
  fetch(downloadable,{signal:request.signal}).then(async response=>{
   if(!response.ok)return
   const image=new File([await response.blob()],'filiauto-oferta.png',{type:'image/png'})
   if(!request.signal.aborted&&navigator.canShare({files:[image]}))setShareFile({source:downloadable,image})
  }).catch(()=>{})
  return()=>request.abort()
 },[downloadable])

 useEffect(()=>{
  if(!job)return
  const request=new AbortController()
  let timer:number
  async function poll(){
   try{
    const status=await api<{state:string;mediaId?:string;error?:string}>(root+'/jobs/'+job!.id,'GET',undefined,request.signal)
    if(request.signal.aborted)return
    if(status.state==='completed'&&status.mediaId){setFile({id:status.mediaId,signature:job!.signature});setJob(null);setNotice('PNG pronto para baixar.');return}
    if(['failed','cancelled'].includes(status.state)){setNotice(status.error||'A geração foi encerrada.');setJob(null);return}
   }catch(error){if(!request.signal.aborted)setNotice(errorMessage(error))}
   if(!request.signal.aborted)timer=window.setTimeout(poll,1200)
  }
  void poll()
  return()=>{request.abort();clearTimeout(timer)}
 },[root,job])

 const look=(value:Partial<Look>)=>setConfig(current=>({...current,studio:{...current.studio,...value}}))
 const fields=(value:Partial<PhotoFields>)=>setProduct(current=>({...current,...value}))
 async function run(action:()=>Promise<unknown>){
  setBusy(true);setNotice('')
  try{await action()}catch(error){setNotice(error instanceof Error&&!(error.name==='TypeError')?error.message:errorMessage(error))}
  finally{setBusy(false)}
 }
 async function upload(image:File,slot:'photo_asset'|'logo_asset'){
  if(image.size>5000000)throw Error('Envie uma imagem de até 5 MB.')
  const response=await fetch('/api/v1'+root+'/media',{method:'POST',body:image,signal:AbortSignal.timeout(25000)})
  const value=await response.json()
  if(!response.ok)throw Error(typeof value.detail==='string'?value.detail:'Não foi possível carregar a imagem.')
  fields({[slot]:value.id})
 }
 async function paletteAction(action:'save'|'remove'|'default',id?:string){
  if(!palettes)return
  const saved=await api<Palettes>(root+'/studio/palettes','POST',{action,id:id||null,revision:palettes.revision,...(action==='save'?{name:paletteName.trim(),colors:style.colors}:{})})
  setPalettes(saved)
  if(action==='save')setPaletteId(id||saved.items.at(-1)?.id||'')
  if(action==='remove'){setPaletteId('');setPaletteName('')}
  setNotice(action==='save'?'Paleta salva.':action==='default'?'Paleta padrão definida.':'Paleta excluída.')
 }
 async function saveModel(update:boolean){
  const current=models?.find(item=>item.id===modelId)
  const response=await api<SavedModel>(root+'/templates/arts'+(update&&current?'/'+current.id+'?version='+current.version:''),update?'PUT':'POST',{
   name:modelName.trim(),config:{...config,studio:{...style,price_from:false}},headline:product.headline,
   identity:product.brand.trim()||product.logo_asset?{brand:product.brand.trim()||'Minha vitrine',logo_asset:product.logo_asset}:null,
  })
  setModels(previous=>[...(previous||[]).filter(row=>row.id!==response.id),response]);setModelId(response.id)
  setNotice(update?'Modelo atualizado.':'Modelo salvo.')
 }
 async function copy(value:string){
  if(!navigator.clipboard){setNotice('Selecione e copie o texto no campo do link.');return}
  await navigator.clipboard.writeText(value);setNotice('Copiado.')
 }
 const uploadControl=(slot:'photo_asset'|'logo_asset',label:string)=><label className="studio-upload secondary">{label}
  <input type="file" accept="image/png,image/jpeg,image/webp" disabled={!writable||locked} onChange={e=>{
   const selected=e.target.files?.[0];e.target.value='';if(selected)void run(()=>upload(selected,slot))
  }}/></label>
 const check=(key:'show_previous'|'shadow'|'glow'|'badge'|'decoration',label:string)=><label className="check">
  <input type="checkbox" checked={style[key]} onChange={e=>look({[key]:e.target.checked})}/>{label}</label>

 return <div className="studio-editor" data-tab={tab}>
  <nav className="studio-mobile" aria-label="Modo do editor">
   <button type="button" className="secondary" aria-pressed={tab==='edit'} onClick={()=>setTab('edit')}>Editar</button>
   <button type="button" className="secondary" aria-pressed={tab==='preview'} onClick={()=>setTab('preview')}>Ver prévia</button>
  </nav>
  {notice&&<p className="feedback studio-notice" role="status">{notice}</p>}
  <div className="studio-fields">
   <fieldset disabled={locked||!writable}>
    <section className="panel">
     <h2>Modelo da arte</h2>
     <div className="studio-kits">{(Object.keys(kits) as Model[]).map(id=><button type="button" key={id} className="studio-kit" aria-pressed={style.model===id} onClick={()=>{
      setPaletteId('');setModelId('');look({...kit(id),cta:style.cta,link_mode:style.link_mode})
     }} style={{'--kit-background':kits[id].colors[3],'--kit-glow':kits[id].colors[0],'--kit-price':kits[id].colors[2]} as React.CSSProperties}>
      <span aria-hidden="true">Aa</span>{kits[id].label}
     </button>)}</div>
    </section>
    <section className="panel">
     <h2>Produto e divulgação</h2>
     <label>Link de afiliado<input type="url" value={product.url} maxLength={2000} onChange={e=>fields({url:e.target.value})} placeholder="https://s.shopee.com.br/…"/></label>
     {product.url&&!linkValid&&<small className="studio-warning">Informe um link HTTPS válido, sem espaços.</small>}
     <div className="row-actions">
      <button type="button" className="secondary" disabled={!linkValid} onClick={()=>void run(async()=>{
       const result=await api<Offer>(root+'/lookup','POST',{url:product.url},AbortSignal.timeout(45000))
       setProduct(current=>photoFields({...result,url:product.url},current))
       setNotice(result.photo_asset?'Produto e foto carregados.':'Produto carregado. Adicione uma foto.')
      })}>Buscar produto na Shopee</button>
     </div>
     <div className="studio-photo-row">
      <div className="studio-photo">{product.photo_asset?<img alt="Foto do produto" src={'/api/v1'+root+'/media/'+product.photo_asset}/>:<span>Foto do produto</span>}</div>
      <div><h3>Foto do produto</h3><p className="hint">PNG transparente, JPG ou WebP de até 5 MB.</p>
       {uploadControl('photo_asset',product.photo_asset?'Trocar foto':'Enviar foto')}
       {product.photo_asset&&<button type="button" className="text-button" onClick={()=>fields({photo_asset:null})}>Remover foto</button>}
      </div>
     </div>
     <label>Nome do produto<input maxLength={180} value={product.name} onChange={e=>fields({name:e.target.value})}/></label>
     <label>Descrição curta<textarea rows={2} maxLength={140} value={product.description} onChange={e=>fields({description:e.target.value})}/></label>
     <div className="studio-pair">
      <label>Preço atual (R$)<input inputMode="decimal" placeholder="299,90" maxLength={18} value={product.price} onChange={e=>fields({price:e.target.value,priceFrom:false})} onBlur={()=>{if(price)fields({price:priceField(price)})}}/></label>
      <label>Preço anterior (R$)<input inputMode="decimal" placeholder="Opcional" maxLength={18} value={product.previous} onChange={e=>fields({previous:e.target.value,confirmed:false})} onBlur={()=>{if(previous)fields({previous:priceField(previous)})}}/></label>
     </div>
     {product.price&&!price&&<small className="studio-warning">Use o formato 299,90 para informar o preço atual.</small>}
     {product.previous&&(!previous||previous<=price)&&<small className="studio-warning">Informe um preço anterior maior que o atual.</small>}
     {previous>price&&price>0&&<label className="check"><input type="checkbox" checked={product.confirmed} onChange={e=>fields({confirmed:e.target.checked})}/>Conferi o preço anterior</label>}
     <div className="studio-pair">
      <label>Texto de chamada<input maxLength={70} placeholder="Padrão do modelo" value={product.headline} onChange={e=>fields({headline:e.target.value})}/></label>
      <label>Texto do botão (CTA)<input maxLength={42} value={style.cta} onChange={e=>look({cta:e.target.value})}/></label>
     </div>
     <label>Como mostrar o link<select aria-label="Como mostrar o link" value={style.link_mode} onChange={e=>look({link_mode:e.target.value as LinkMode})}>
      <option value="cta">CTA com link separado</option><option value="visible">Endereço visível</option><option value="qr">QR Code</option>
     </select></label>
     <details><summary>Marca e enquadramento</summary>
      <label>Nome da marca<input maxLength={45} value={product.brand} onChange={e=>fields({brand:e.target.value})}/></label>
      <div className="row-actions">{uploadControl('logo_asset',product.logo_asset?'Trocar logomarca':'Enviar logomarca')}
       {product.logo_asset&&<button type="button" className="text-button" onClick={()=>fields({logo_asset:null})}>Remover logomarca</button>}</div>
      {([['product_scale','Tamanho',.5,1],['product_x','Posição horizontal',0,1],['product_y','Posição vertical',0,1]] as const).map(([key,label,min,max])=>
       <label key={key}>{label}<input type="range" min={min} max={max} step=".01" value={config[key]} onChange={e=>setConfig(current=>({...current,[key]:Number(e.target.value)}))}/></label>)}
      <button type="button" className="secondary" onClick={()=>setConfig(current=>({...current,product_x:.5,product_y:.5}))}>Centralizar foto</button>
      <label className="check"><input type="checkbox" checked={remove} onChange={e=>setRemove(e.target.checked)}/>Recortar branco conectado às bordas</label>
      <p className="hint">Recorte conservador. Confira a prévia antes de exportar.</p>
     </details>
    </section>
    <section className="panel">
     <h2>Cores da arte</h2>
     <div className="studio-colors">{(Object.keys(colorFields) as (keyof Colors)[]).map(key=><StudioColor key={key} label={colorFields[key]} value={style.colors[key]}
      change={value=>look({colors:{...style.colors,[key]:value}})}/>)}</div>
     {palettes&&<details><summary>Paletas salvas</summary>
      <label>Paleta<select value={paletteId} onChange={e=>{
       const palette=palettes.items.find(item=>item.id===e.target.value)
       setPaletteId(e.target.value);setPaletteName(palette?.name||'');if(palette)look({colors:palette.colors})
      }}><option value="">Escolha uma paleta</option>{palettes.items.map(item=><option value={item.id} key={item.id}>{item.name}{item.id===palettes.default?' (padrão)':''}</option>)}</select></label>
      <label>Nome da paleta<input maxLength={45} value={paletteName} onChange={e=>setPaletteName(e.target.value)}/></label>
      <div className="row-actions">
       <button type="button" className="secondary" disabled={!paletteName.trim()} onClick={()=>void run(()=>paletteAction('save'))}>Salvar nova paleta</button>
       {paletteId&&<><button type="button" className="secondary" disabled={!paletteName.trim()} onClick={()=>void run(()=>paletteAction('save',paletteId))}>Atualizar paleta</button>
        <button type="button" className="secondary" disabled={palettes.default===paletteId} onClick={()=>void run(()=>paletteAction('default',paletteId))}>Definir como padrão</button>
        <button type="button" className="text-button" onClick={()=>{if(confirm('Excluir esta paleta salva?'))void run(()=>paletteAction('remove',paletteId))}}>Excluir paleta</button></>}
      </div>
     </details>}
     <details><summary>Tipografia, preço e efeitos</summary>
      <div className="studio-pair">
       <label>Fonte<select value={style.font} onChange={e=>look({font:e.target.value as Look['font']})}>
        <option value="padrao">Sem serifa</option><option value="serif">Com serifa</option><option value="condensada">Monoespaçada</option>
       </select></label>
       <label>Estilo de preço<select value={style.price_style} onChange={e=>look({price_style:e.target.value as Look['price_style']})}>
        <option value="destaque">Destaque</option><option value="cartao">Cartão com borda</option>
       </select></label>
      </div>
      <div className="studio-options">{check('show_previous','Mostrar preço anterior')}{check('badge','Selo do modelo')}{check('decoration','Elementos decorativos')}{check('shadow','Sombra da foto')}{check('glow','Iluminação')}</div>
     </details>
    </section>
    {models&&<section className="panel">
     <h2>Meus modelos</h2>
     <label>Modelo salvo<select value={modelId} onChange={e=>{
      const model=models.find(row=>row.id===e.target.value)
      setModelId(e.target.value);setModelName(model?.name||'')
      if(model){setConfig(model.config);fields({headline:model.headline,brand:model.identity?.brand||'',logo_asset:model.identity?.logo_asset||null});setPaletteId('')}
     }}><option value="">Selecione um modelo</option>{models.map(row=><option value={row.id} key={row.id}>{row.name}</option>)}</select></label>
     <label>Nome do modelo<input maxLength={120} value={modelName} onChange={e=>setModelName(e.target.value)}/></label>
     <div className="row-actions">
      <button type="button" className="secondary" disabled={!modelName.trim()} onClick={()=>void run(()=>saveModel(false))}>{modelId?'Duplicar modelo':'Salvar como modelo'}</button>
      {modelId&&<button type="button" className="secondary" disabled={!modelName.trim()} onClick={()=>void run(()=>saveModel(true))}>Atualizar modelo</button>}
     </div>
    </section>}
   </fieldset>
  </div>
  <aside className="panel studio-preview-panel">
   <div className="studio-preview-heading"><div><h2>Prévia da arte</h2><small role="status">{previewError?'Prévia indisponível':preview?.signature===signature?'Prévia atualizada':'Atualizando prévia…'}</small></div>
    <label>Formato<select aria-label="Formato" value={format} disabled={locked} onChange={e=>setFormat(e.target.value as Format)}>
     {(Object.keys(allowedFormats) as Format[]).map(id=><option key={id} value={id}>{allowedFormats[id].label}</option>)}
    </select></label>
   </div>
   <div className="studio-render" data-format={format}>{preview&&<img src={preview.url} alt="Prévia da arte promocional"/>}</div>
   {previewError&&<p className="studio-warning" role="status">{previewError} <button type="button" className="text-button" onClick={()=>setRetry(n=>n+1)}>Atualizar prévia</button></p>}
   {preview?.signature===signature&&preview.warning&&<p className="studio-warning" role="status">{preview.warning}</p>}
   <div className="studio-export">
    {downloadable?<a className="primary full inline" href={downloadable} download="filiauto-oferta.png">Baixar PNG</a>:
     <button type="button" className="primary full" disabled={!writable||locked||!ready} onClick={()=>void run(async()=>{
      const value=await api<{id:string}>(root+'/studio/export','POST',artwork,AbortSignal.timeout(25000))
      setJob({id:value.id,signature});setNotice('Preparando o PNG.')
     })}>{job?'Preparando PNG…':'Preparar PNG'}</button>}
    {!ready&&writable&&<small className="hint">Para exportar, confira o nome, a foto, os preços e o link.</small>}
    {job&&<button type="button" className="text-button" disabled={busy} onClick={()=>void run(async()=>{
     await api(root+'/jobs/'+job.id+'/cancel','POST',{});setJob(null);setNotice('Geração cancelada.')
    })}>Cancelar geração</button>}
    <div className="row-actions">
     <button type="button" className="secondary" disabled={!linkValid} onClick={()=>void run(()=>copy(product.url))}>Copiar link</button>
     <button type="button" className="secondary" disabled={!ready} onClick={()=>void run(()=>copy(
      [product.name,money(price),artwork.config.studio.cta,product.url,'Preço e disponibilidade podem mudar.'].join('\n')
     ))}>Copiar mensagem</button>
     {linkValid&&typeof navigator.share==='function'&&<button type="button" className="secondary" onClick={()=>void navigator.share({url:product.url}).catch(()=>{})}>Compartilhar link</button>}
     {shareFile&&shareFile.source===downloadable&&
      <button type="button" className="secondary" onClick={()=>void navigator.share({files:[shareFile.image]}).catch(error=>{
       if(error.name!=='AbortError')setNotice('Não foi possível compartilhar. Baixe o PNG para enviar pelo seu aplicativo.')
      })}>Compartilhar PNG</button>}
    </div>
   </div>
   <small className="hint">{allowedFormats[format].size}. Use o link separadamente ou no adesivo dos Stories. O PNG não é clicável.</small>
  </aside>
 </div>
}
