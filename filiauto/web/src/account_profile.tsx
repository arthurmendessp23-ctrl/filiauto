import {useEffect,useState} from 'react'
import {api,errorMessage} from './api'

type Profile={display_name:string;email:string;created_at:string|null;revision:number}
export function AccountProfile(){
  const [profile,setProfile]=useState<Profile|null>(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState('')
  async function load(){setBusy(true);try{setProfile(await api('/account/profile'));setNotice('')}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}
  useEffect(()=>{load()},[])
  return <div className="account-profile"><div className="section-heading"><h3>Dados pessoais</h3><button className="text-button" disabled={busy} onClick={load}>Recarregar perfil</button></div><p className="hint">Seu nome pessoal é independente do nome da operação. Nenhuma alteração aqui concede acesso a outros clientes.</p>
    {profile&&<><form onSubmit={async e=>{e.preventDefault();setBusy(true);try{setProfile(await api('/account/profile','PATCH',{display_name:profile.display_name,expected_revision:profile.revision}));setNotice('Dados pessoais salvos.')}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}}><label>Seu nome<input autoComplete="name" required minLength={2} maxLength={80} value={profile.display_name} onChange={e=>setProfile({...profile,display_name:e.target.value})}/></label><label>E-mail da conta<input type="email" autoComplete="email" readOnly value={profile.email}/></label><p className="hint">A alteração de e-mail exige um procedimento de verificação próprio e não está disponível neste ambiente.</p><button className="secondary" disabled={busy}>Salvar dados pessoais</button></form><button className="text-button" disabled={busy} onClick={async()=>{setBusy(true);try{await api('/auth/recover','POST',{email:profile.email});setNotice('Solicitação registrada. No sandbox, use o link de recuperação do emulador local; nenhum e-mail real é enviado.')}catch(e){setNotice(errorMessage(e))}finally{setBusy(false)}}}>Solicitar redefinição de senha</button></>}
    {notice&&<p role="status" className="feedback">{notice}</p>}
  </div>
}
