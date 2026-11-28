import {useState} from 'react'
import type {FormEvent} from 'react'
import {api, errorMessage} from './api'
import type {PublicPlan} from './commercial'
import {Brand,Icon} from './ui'

type Mode = 'login' | 'register' | 'recover' | 'verify'
export function Access({onLogin,initialMode='login',registrationOpen=true,plans=[]}: {onLogin: () => Promise<void>;initialMode?:Mode;registrationOpen?:boolean;plans?:PublicPlan[]}) {
  const [mode, setMode] = useState<Mode>(initialMode)
  const [planId,setPlanId]=useState(new URLSearchParams(location.search).get('plano')||'')
  const [period,setPeriod]=useState(new URLSearchParams(location.search).get('periodo')==='annual'?'annual':'monthly')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name,setName]=useState(''),[confirmation,setConfirmation]=useState(''),[accepted,setAccepted]=useState(false),[show,setShow]=useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const titles = {login: 'Entre no Filiauto', register: 'Crie sua conta', recover: 'Recupere o acesso', verify: 'Reenvie a confirmação'}
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    try {
      if(mode==='register'&&(password!==confirmation||!accepted)){setError('Confirme a senha e o aceite para continuar.');return}
      await api('/auth/' + mode, 'POST', mode === 'recover' ? {email} : mode==='register'?{email,password,display_name:name,password_confirmation:confirmation,terms_accepted:accepted,plan_id:planId||null,interval:period}:{email, password})
      if (mode === 'login') await onLogin()
      else {setNotice('Solicitação recebida. No sandbox, a confirmação é feita pelo link de teste disponibilizado pelo responsável pelo ambiente. Depois entre com sua conta.'); setMode('login'); setPassword('');setConfirmation('')}
    } catch (e) {setError(errorMessage(e))} finally {setBusy(false)}
  }
  return <section className="access v2-access" aria-label="Acesso à conta">
    <section className="intro"><Brand/><div><p className="eyebrow">UMA OPERAÇÃO. MUITAS POSSIBILIDADES.</p>
      <h1>O próximo achado<br/>merece uma boa<br/><em>apresentação.</em></h1>
      <p>Do link à mensagem. Da foto à arte. Sua operação de afiliado organizada, com a sua marca.</p><div className="access-proof"><Icon name="lock"/> Operações independentes · acesso protegido</div></div>
      <a href="/demo">Conhecer o Filiauto antes de começar →</a></section>
    <section className="form-panel"><h2>{titles[mode]}</h2>
      <p className="muted">Um espaço independente para cada operação.</p>
      <p className="hint">Acesso com Google aguarda configuração OAuth oficial. Por enquanto, use e-mail e senha; nenhuma autenticação Google é simulada.</p><form onSubmit={submit}>
        {mode==='register'&&<label>Seu nome<input required minLength={2} maxLength={80} autoComplete="name" value={name} onChange={e=>setName(e.target.value)}/></label>}
        <label>E-mail<input type="email" required autoComplete="email" value={email} onChange={e => setEmail(e.target.value)}/></label>
        {mode !== 'recover' && <><label>Senha<input type={show?'text':'password'} required minLength={mode === 'register' ? 10 : 1}
          autoComplete={mode === 'register' ? 'new-password' : 'current-password'} value={password} onChange={e => setPassword(e.target.value)}/></label><button type="button" className="text-button password-toggle" aria-pressed={show} onClick={()=>setShow(!show)}>{show?'Ocultar senha':'Mostrar senha'}</button></>}
        {mode==='register'&&<><label>Confirme sua senha<input type={show?'text':'password'} required autoComplete="new-password" value={confirmation} onChange={e=>setConfirmation(e.target.value)}/></label><ul className="password-requirements"><li data-valid={password.length>=10}>Pelo menos 10 caracteres</li><li data-valid={!!confirmation&&password===confirmation}>Senhas iguais</li></ul><label className="check"><input required type="checkbox" checked={accepted} onChange={e=>setAccepted(e.target.checked)}/>Li e aceito os termos e a privacidade preliminares deste sandbox.</label></>}
        {mode==='register'&&<><label>Seu plano<select aria-label="Plano escolhido no cadastro" required={plans.length>0} value={planId} onChange={e=>setPlanId(e.target.value)}><option value="">{plans.length?'Escolha seu plano':'Gratuito permanente'}</option>{plans.map(plan=><option key={plan.id} value={plan.id}>{plan.name}</option>)}</select></label><label>Período<select value={period} onChange={e=>setPeriod(e.target.value)}><option value="monthly">Mensal</option><option value="annual">Anual</option></select></label><p>Após confirmar o e-mail, o Gratuito permite começar sem pagar. Se escolher Pro, ative o teste ou checkout sandbox pela sua assinatura. Nenhuma cobrança real.</p><p><a href="/termos">Termos preliminares</a> e <a href="/privacidade">privacidade preliminar</a> aguardam revisão jurídica antes de lançamento real.</p></>}
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="feedback" role="status">{notice}</p>}
        <button className="primary" disabled={busy||mode==='register'&&!registrationOpen}>{busy ? 'Aguarde…' : mode === 'login' ? 'Entrar' : mode === 'register' ? 'Criar conta' : 'Enviar instruções'}</button>
      </form>
      <div className="access-links">
        {(Object.keys(titles) as Mode[]).filter(item => item !== mode&&(item!=='register'||registrationOpen)).map(item =>
          <button key={item} className="text-button" onClick={() => {setMode(item); setError('')}}>{item === 'login' ? 'Voltar para entrar' : item === 'recover' ? 'Esqueci a senha' : item === 'verify' ? 'Reenviar confirmação' : 'Criar conta'}</button>)}
      </div></section></section>
}
