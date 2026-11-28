import {useEffect,useState} from 'react'
import {api} from './api'
export function SupportContact(){const [number,setNumber]=useState('');useEffect(()=>{api<{support_whatsapp:string}>('/public/commercial').then(c=>setNumber(c.support_whatsapp||'')).catch(()=>{})},[]);return number?<a href={'https://wa.me/'+number} target="_blank" rel="noreferrer">Suporte pelo WhatsApp</a>:<span className="hint">Suporte: contato ainda não configurado</span>}
