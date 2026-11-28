import {Component,Suspense,lazy,type ReactNode} from 'react'
import {createRoot} from 'react-dom/client'
import {PublicSite2 as PublicSite} from './marketing'
import './style.css'
import './visual.css'
import './commercial.css'
import './v2.css'
import './sidebar-reference.css'
import './operating2.css'
import './marketing2.css'
import './definitive.css'
import './premium.css'
const Application=lazy(()=>import('./application'))
class Boundary extends Component<{children:ReactNode},{failed:boolean}>{
  state={failed:false}
  static getDerivedStateFromError(){return {failed:true}}
  render(){return this.state.failed?<main className="public-section"><h1>Não conseguimos abrir esta página.</h1><p>Recarregue para tentar novamente. Seus registros continuam no servidor.</p><button className="primary" onClick={()=>location.reload()}>Tentar novamente</button><a href="/">Voltar ao início</a></main>:this.props.children}
}
const appPath=['/app','/admin','/conta/assinatura','/conta/cancelar','/conta/recuperar'].includes(location.pathname)||location.pathname==='/'&&new URLSearchParams(location.search).has('invite')
document.documentElement.dataset.theme='dark'
createRoot(document.getElementById('root')!).render(<Boundary><Suspense fallback={<main className="loading" role="status">Abrindo o Filiauto…</main>}>{appPath?<Application/>:<PublicSite/>}</Suspense></Boundary>)
