import {useId, useRef, useState} from 'react'
import {Icon} from './ui'
import './tutorials.css'

type Step = {
 title: string
 instructions: string
 scenes: readonly [readonly [string, string], readonly [string, string]]
 link?: {label: string; href: string}
}

const guides = {
 shopee: {
  label: 'Como pegar App ID e App Secret?',
  icon: 'offers',
  steps: [
   {title: 'Abra a área da API da Shopee', instructions: 'Entre com sua conta de afiliado no portal da Shopee e abra Open Affiliate API. Se a área ou as credenciais não aparecerem, confira o acesso com o suporte da Shopee. Você pode continuar preparando ofertas manualmente.',
    scenes: [['offers', 'Portal de afiliados'], ['integrations', 'Open Affiliate API']],
    link: {label: 'Abrir Open Affiliate API da Shopee', href: 'https://affiliate.shopee.com.br/open_api'}},
   {title: 'Copie as duas credenciais', instructions: 'Quando o acesso estiver disponível, copie o App ID e o App Secret emitidos na área da API. A senha da sua conta serve apenas para entrar na Shopee. Guarde o App Secret em privado.',
    scenes: [['integrations', 'App ID'], ['lock', 'App Secret']]},
   {title: 'Salve e confira no Filiauto', instructions: 'Em Integrações → Shopee, cole cada valor no campo correspondente e clique em Salvar Shopee. Na seção Experimentar uma consulta, marque a autorização e clique em Consultar Shopee agora.',
    scenes: [['check', 'Salvar Shopee'], ['scout', 'Testar a consulta']]},
  ],
 },
 whatsapp: {
  label: 'Como conectar o WhatsApp?',
  icon: 'whatsapp',
  steps: [
   {title: 'Escolha como conectar', instructions: 'Em Integrações → WhatsApp, clique em Conectar WhatsApp. Se estiver no computador, escolha Escanear QR Code. No mesmo celular, escolha Conectar por telefone, informe seu número com DDI e DDD e clique em Gerar código.',
    scenes: [['image', 'QR Code'], ['lock', 'Conectar por telefone']]},
   {title: 'Vincule no celular', instructions: 'No WhatsApp, abra Aparelhos conectados → Conectar aparelho. Escaneie o QR Code ou escolha conectar usando número de telefone e digite o código exibido no Filiauto.',
    scenes: [['whatsapp', 'Aparelhos conectados'], ['check', 'Conectar aparelho']]},
   {title: 'Escolha seu grupo', instructions: 'Depois de ver o número conectado, abra Meus grupos → Adicionar grupo e selecione um grupo disponível. Se quiser publicar pelo WhatsApp Web local, marque a autorização de publicação desse grupo antes de salvar.',
    scenes: [['destinations', 'Meus grupos'], ['check', 'Autorizar envios']]},
  ],
 },
 automation: {
  label: 'Como funciona a automação?',
  icon: 'automations',
  steps: [
   {title: 'Prepare as conexões e o grupo', instructions: 'Com o Pro ou um teste ativo do Pro, conecte a Shopee e o WhatsApp em Integrações. Em Meus grupos, adicione o grupo de destino e autorize os envios nele.',
    scenes: [['integrations', 'Conectar contas'], ['destinations', 'Autorizar o grupo']]},
   {title: 'Defina o que divulgar e quando', instructions: 'Em Automações, clique em Adicionar automação. Escolha o grupo, o nicho e os filtros. Defina os horários permitidos e o intervalo entre publicações. Ao criar, a automação fica pausada.',
    scenes: [['scout', 'Nicho e filtros'], ['settings', 'Horário e intervalo']]},
   {title: 'Inicie e acompanhe a fila', instructions: 'Clique em Iniciar automação quando estiver pronto. O Filiauto procura produtos elegíveis, prepara as ofertas com foto e link de afiliado e publica na janela permitida. Acompanhe as próximas ofertas e pause a rotina quando precisar.',
    scenes: [['scout', 'Buscar e preparar'], ['whatsapp', 'Publicar pela fila']]},
  ],
 },
} satisfies Record<string, {label: string; icon: string; steps: Step[]}>

type Guide = keyof typeof guides

function StepImage({scenes}: {scenes: Step['scenes']}) {
 return <svg className="tutorial-image" viewBox="0 0 440 124" role="img" aria-label={scenes.map(([, label]) => label).join(' → ')}>
  <rect width="440" height="124" rx="14" className="tutorial-image-bg"/>
  {scenes.map(([icon, label], index) => <g key={label} transform={`translate(${index === 0 ? 12 : 246} 12)`}>
   <rect width="182" height="100" rx="12" className="tutorial-image-card"/>
   <rect x="70" y="12" width="42" height="42" rx="10" className="tutorial-image-icon"/>
   <g transform="translate(79 21)"><Icon name={icon} size={24}/></g>
   <text x="91" y="79" textAnchor="middle">{label}</text>
  </g>)}
  <g transform="translate(208 50)"><Icon name="arrow" size={24}/></g>
 </svg>
}

export function TutorialButton({guide}: {guide: Guide}) {
 const {label, icon, steps} = guides[guide]
 const heading = useId()
 const dialog = useRef<HTMLDialogElement>(null)
 const [index, setIndex] = useState(0)
 const [open, setOpen] = useState(false)
 const step: Step = steps[index]
 const lastStep = index === steps.length - 1

 return <>
  <button type="button" className="tutorial-trigger" aria-haspopup="dialog" onClick={() => {
   setIndex(0)
   setOpen(true)
   dialog.current?.showModal()
  }}><Icon name={icon} size={18}/><span>{label}</span><Icon name="arrow" size={16}/></button>
  <dialog ref={dialog} className="tutorial-dialog" aria-labelledby={heading} onClose={() => setOpen(false)}>
   <header>
    <h2 id={heading}>{label}</h2>
    <button type="button" aria-label="Fechar tutorial" className="tutorial-close" onClick={() => dialog.current?.close()}>×</button>
   </header>
   {open && <div className="tutorial-step">
    <p className="tutorial-progress" role="status">Passo {index + 1} de {steps.length}</p>
    <StepImage scenes={step.scenes}/>
    <h3>{step.title}</h3>
    <p>{step.instructions}</p>
    {step.link && <a href={step.link.href} target="_blank" rel="noreferrer">{step.link.label} ↗</a>}
   </div>}
   <footer>
    <button type="button" className="secondary" disabled={index === 0} onClick={() => setIndex(index - 1)}>Voltar</button>
    <button type="button" className="primary" onClick={() => lastStep ? dialog.current?.close() : setIndex(index + 1)}>
     {lastStep ? 'Concluir' : 'Próximo'}
    </button>
   </footer>
  </dialog>
 </>
}

export function TutorialLibrary() {
 return <section className="panel">
  <h2>Mini tutoriais</h2>
  <div className="tutorial-library">
   <TutorialButton guide="shopee"/>
   <TutorialButton guide="whatsapp"/>
   <TutorialButton guide="automation"/>
  </div>
 </section>
}
