import {useState} from 'react'
import {api, errorMessage, type Workspace} from './api'
import {AccountProfile} from './account_profile'

export type PlatformStatus = {owner: boolean; mfa_required: boolean; bootstrap_available: boolean}
export function Security({status, refresh, workspace}: {status: PlatformStatus; refresh: () => void; workspace?: Workspace}) {
  const [token, setToken] = useState('')
  const [code, setCode] = useState('')
  const [secret, setSecret] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [name, setName] = useState(workspace?.display_name || '')
  async function perform(action: string) {
    setBusy(true); setNotice('')
    try {
      if (action === 'enroll') {
        const result = await api<{secret: string}>('/platform/enroll', 'POST', {token})
        setSecret(result.secret)
      } else {
        await api('/platform/' + action, 'POST', action === 'claim' ? {token, code} : {code})
        setSecret(''); setCode(''); setToken(''); refresh()
        setNotice(action === 'claim' ? 'Autenticador cadastrado. Administração liberada por 15 minutos.' : 'Administração desbloqueada por 15 minutos.')
      }
    } catch (e) {setNotice(errorMessage(e))} finally {setBusy(false)}
  }
  return <section className="panel narrow"><h2>Sua conta e operação</h2>
    <AccountProfile/>
    {workspace?.can_rename && <form onSubmit={async e => {
      e.preventDefault(); setBusy(true)
      try {await api('/workspaces/' + workspace.tenant_id, 'PATCH', {display_name: name}); refresh(); setNotice('Nome salvo.')}
      catch (error) {setNotice(errorMessage(error))} finally {setBusy(false)}
    }}><label>Nome da operação<input required minLength={2} maxLength={80} value={name} onChange={e => setName(e.target.value)}/></label>
      <button className="secondary" disabled={busy}>Salvar nome</button></form>}
    <h3 className="section-divider">Segurança da conta</h3>
    <p>Encerre os acessos quando precisar proteger sua conta.</p>
    <button className="secondary" onClick={async () => {
      if (window.confirm('Encerrar todas as suas sessões?')) {
        try {await api('/auth/revoke', 'POST', {}); location.reload()} catch (e) {setNotice(errorMessage(e))}
      }
    }}>Encerrar todas as sessões</button>
    {status.bootstrap_available && <div className="section-divider">
      <h3>Ativação administrativa de Mendes</h3>
      <p className="muted">O código é emitido pelo comando de bootstrap no Docker e está vinculado ao e-mail indicado.</p>
      <label>Código de bootstrap<input type="password" value={token} onChange={e => setToken(e.target.value)}/></label>
      {!secret && <button className="primary" disabled={busy || token.length < 32} onClick={() => perform('enroll')}>Cadastrar autenticador</button>}
      {secret && <><p>Adicione esta chave ao aplicativo autenticador. Ela aparece somente durante a configuração.</p>
        <code className="secret">{secret}</code>
        <label>Código de seis dígitos<input inputMode="numeric" maxLength={6} value={code} onChange={e => setCode(e.target.value)}/></label>
        <button className="primary" disabled={busy || code.length !== 6} onClick={() => perform('claim')}>Confirmar ativação</button></>}
    </div>}
    {status.owner && <div className="section-divider"><h3>Autenticação multifator</h3>
      <p>Informe o código atual do autenticador para acessar o painel administrativo.</p>
      <label>Código do autenticador<input inputMode="numeric" maxLength={6} value={code} onChange={e => setCode(e.target.value)}/></label>
      <button className="primary" disabled={busy || code.length !== 6} onClick={() => perform('mfa')}>Validar código</button>
    </div>}
    {notice && <p role="status" className="feedback">{notice}</p>}
  </section>
}
