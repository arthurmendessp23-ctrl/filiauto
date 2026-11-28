import {useEffect,useId,useRef,useState} from 'react'
import {money} from './api'
import {LucideIcon} from './navigation_cards'
import {ProductPhoto} from './ui'

export type RemovableOffer={id:string;name:string;price_cents:number;photo_asset?:string|null}
function searchText(text:string){
 return text.normalize('NFD').replace(/\p{Diacritic}/gu,'').toLocaleLowerCase('pt-BR')
}

export function QueueRemovalDialog({items,root,busy,error,onClose,onRemove}:{
 items:RemovableOffer[];root:string;busy:boolean;error:string;onClose:()=>void;onRemove:(ids:string[])=>void
}){
 const dialog=useRef<HTMLDialogElement>(null),title=useId()
 const [search,setSearch]=useState(''),[selection,setSelection]=useState<Set<string>>(()=>new Set())
 useEffect(()=>{const modal=dialog.current;if(modal&&!modal.open)modal.showModal()},[])
 const visible=items.filter(item=>searchText(item.name).includes(searchText(search.trim())))
 const checked=visible.length>0&&visible.every(item=>selection.has(item.id))
 function toggle(ids:string[],selected:boolean){
  setSelection(previous=>{
   const next=new Set(previous)
   for(const id of ids){if(selected)next.add(id);else next.delete(id)}
   return next
  })
 }
 return <dialog ref={dialog} className="queue-removal-dialog" aria-labelledby={title}
  onCancel={event=>{event.preventDefault();if(!busy)onClose()}}>
  <h2 id={title}>Remover ofertas</h2>
  <label>Pesquisar produto<input type="search" value={search} onChange={event=>setSearch(event.target.value)} placeholder="Nome do produto" autoFocus/></label>
  <div className="queue-removal-selection">
   <label className="check"><input type="checkbox" checked={checked} disabled={busy||!visible.length}
    ref={input=>{if(input)input.indeterminate=!checked&&visible.some(item=>selection.has(item.id))}}
    onChange={event=>toggle(visible.map(item=>item.id),event.target.checked)}/>
    {search.trim()?'Selecionar todos os resultados':'Selecionar todos'}</label>
   <small aria-live="polite">{selection.size} {selection.size===1?'selecionada':'selecionadas'}</small>
  </div>
  <div className="queue-removal-list">
   {visible.map(item=><label className="queue-removal-row" key={item.id}>
    <input type="checkbox" checked={selection.has(item.id)} disabled={busy} onChange={event=>toggle([item.id],event.target.checked)}/>
    <ProductPhoto name={item.name} src={item.photo_asset?'/api/v1'+root+'/media/'+item.photo_asset:null}/>
    <span><strong>{item.name}</strong><small>{money(item.price_cents)}</small></span>
   </label>)}
   {!visible.length&&<p>{items.length?'Nenhum produto corresponde à pesquisa.':'Nenhuma oferta disponível para remoção.'}</p>}
  </div>
  {error&&<p role="alert" className="error">{error}</p>}
  <footer>
   <button type="button" className="secondary operation-pill" onClick={onClose} disabled={busy}>Cancelar</button>
   <button type="button" className="queue-remove-confirm operation-pill" disabled={busy||!selection.size}
    onClick={()=>onRemove([...selection])}><LucideIcon name="trash2"/>{busy?'Removendo…':selection.size?'Remover '+selection.size+(selection.size===1?' oferta':' ofertas'):'Remover ofertas'}</button>
  </footer>
 </dialog>
}
