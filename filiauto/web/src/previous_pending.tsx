import {useEffect,useState} from 'react'
import {api,errorMessage,type Workspace} from './api'
export function PreviousPending({workspace}:{workspace:Workspace}){
 const [rows,setRows]=useState<{id:string;url:string}[]>([]),[cursor,setCursor]=useState<string|null>(null),[notice,setNotice]=useState('')
 async function load(before=''){try{const p=await api<{items:typeof rows;next_cursor:string|null}>('/workspaces/'+workspace.tenant_id+'/pending-links?before='+before);setRows(old=>before?[...old,...p.items]:p.items);setCursor(p.next_cursor)}catch(e){setNotice(errorMessage(e))}}
 useEffect(()=>{load()},[workspace.tenant_id])
 return <section><h3>Links pendentes anteriores</h3>{rows.map(r=><div className="list-row" key={r.id}><span className="operating-original">{r.url}</span><a className="secondary inline" href={'/app?area=offers&link='+encodeURIComponent(r.url)}>Retomar na lista de ofertas</a></div>)}{!rows.length&&<p>Nenhum link anterior pendente.</p>}{cursor&&<button className="secondary" onClick={()=>load(cursor)}>Mais pendências anteriores</button>}{notice&&<p role="status">{notice}</p>}</section>
}
