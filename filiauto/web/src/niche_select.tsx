import {useEffect,useId,useState} from 'react'
import {api} from './api'

type Preset = {label:string;aliases:string[];guide:string}

export function NicheSelect({value,change,label='Nicho',placeholder='Selecione um nicho',required=false,showGuide=false}:{
 value:string;change:(value:string)=>void;label?:string;placeholder?:string;required?:boolean;showGuide?:boolean
}){
 const [presets,setPresets]=useState<Preset[]>([])
 const [failed,setFailed]=useState(false)
 const [attempt,setAttempt]=useState(0)
 const guideId=useId()
 useEffect(()=>{
  const request=new AbortController()
  api<Preset[]>('/scout/niches','GET',undefined,request.signal).then(setPresets).catch(()=>{
   if(!request.signal.aborted)setFailed(true)
  })
  return ()=>request.abort()
 },[attempt])
 const alias=value.normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim()
 const selected=presets.find(preset=>preset.aliases.includes(alias))
 const guide=showGuide&&selected?.guide
 return <div><label>{label}
  <select value={selected?.label||value} onChange={e=>change(e.target.value)} required={required} aria-describedby={guide?guideId:undefined}>
   <option value="">{failed?'Nichos indisponíveis':presets.length?placeholder:'Carregando nichos…'}</option>
   {value&&!selected&&<option value={value} disabled={presets.length>0}>{value}{presets.length>0?' · cadastro anterior':''}</option>}
   {presets.map(preset=><option key={preset.label} value={preset.label}>{preset.label}</option>)}
  </select>
 </label>
  {guide&&<small className="muted" id={guideId}>{guide}</small>}
  {failed&&<button type="button" className="text-button" onClick={()=>{setFailed(false);setAttempt(attempt+1)}}>Carregar nichos novamente</button>}
 </div>
}
