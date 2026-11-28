import {useEffect, useState} from 'react'
import './queue_forecast.css'

export type Schedule = {
  server_time: string
  timezone: string
  status: string
  interval_minutes: number
  slots: Record<string, string>
  next_id: string | null
  advance_ids: string[]
  advance_blockers?: Record<string,string>
  expedited_id?: string|null
  reservation_until?: string
  previous_uncertain?: boolean
  retry_at?: string
}

const states: Record<string,string> = {
  paused: 'Envio pausado',
  preparing: 'Preparando a fila deste grupo…',
  disconnected: 'WhatsApp desconectado ou envio sem autorização',
  transport_unavailable: 'Aguardando o transporte WhatsApp ficar pronto.',
  inventory_unavailable: 'Aguardando o WhatsApp atualizar a lista de grupos.',
  no_group: 'O grupo não está disponível nesta conexão WhatsApp.',
  read_only: 'A conta vinculada está sem permissão para publicar neste grupo no WhatsApp Web.',
  permission_unverified: 'Aguardando confirmação da permissão de publicação no WhatsApp Web.',
  sending: 'Enviando oferta…',
  waiting_transport: 'Aguardando liberação da tentativa anterior',
  empty: 'Aguardando produtos',
  approval: 'Aguardando aprovação',
  review: 'Nenhuma oferta elegível agora. Confira os motivos na fila.',
  price_verification: 'Confirmando preço e disponibilidade na Shopee…',
  photo_unavailable: 'Imagem indisponível — publicação adiada',
  shopee_rate: 'A Shopee limitou as consultas. A fila aguarda a próxima tentativa.',
  shopee_busy: 'Aguardando disponibilidade para consultar a Shopee.',
  plan_quota: 'Limite de consultas da operação atingido.',
  window: 'Aguardando o próximo horário permitido',
  no_slot: 'Nenhuma oferta tem horário disponível antes de vencer.',
}

export function predictedTime(slot:string, timezone:string, serverTime:string) {
  const time=new Date(slot)
  const dateFormat=new Intl.DateTimeFormat('pt-BR',{timeZone:timezone,day:'2-digit',month:'2-digit'})
  const day=dateFormat.format(time)
  const hour=time.toLocaleTimeString('pt-BR',{timeZone:timezone,hour:'2-digit',minute:'2-digit',second:'2-digit'})
  return day===dateFormat.format(new Date(serverTime))?`às ${hour}`:`${day} às ${hour}`
}

export function QueueForecast({schedule, offset}:{schedule:Schedule;offset:number}){
  const [clock,setClock]=useState(Date.now)
  const next=schedule.next_id && schedule.slots[schedule.next_id]
  useEffect(()=>{
    if(!next||schedule.status!=='scheduled')return
    setClock(Date.now())
    const ticker=window.setInterval(()=>setClock(Date.now()),1000)
    return()=>window.clearInterval(ticker)
  },[next,schedule.status])
  const remaining=next?Math.max(0,Math.ceil((Date.parse(next)-clock-offset)/1000)):0
  if(schedule.status!=='scheduled'||!next) {
    return <div className="queue-forecast"><p role="status">
      {schedule.previous_uncertain?'A tentativa anterior ficou sem confirmação. Confira o histórico e o grupo.':states[schedule.status]||states.empty}</p>
      {schedule.reservation_until&&<small>Reserva do envio até {predictedTime(schedule.reservation_until,schedule.timezone,schedule.server_time)}</small>}
      {schedule.retry_at&&<small>Nova consulta prevista {predictedTime(schedule.retry_at,schedule.timezone,schedule.server_time)}</small>}
      {schedule.status==='window'&&next&&<small>Próxima publicação prevista {predictedTime(next,schedule.timezone,schedule.server_time)} · {schedule.timezone}</small>}
    </div>
  }
  const display=[Math.floor(remaining/3600),Math.floor(remaining/60)%60,remaining%60]
    .map(value=>String(value).padStart(2,'0')).join(':')
  return <div className="queue-forecast">
    {remaining>0 ? <>
      <span>Próxima oferta em</span>
      <strong role="timer">{display}</strong>
      <progress aria-label="Intervalo até a próxima oferta" max={schedule.interval_minutes*60}
        value={Math.max(0,schedule.interval_minutes*60-remaining)}/>
    </>:<p role="status">Aguardando execução da próxima oferta…</p>}
    <small>Envio previsto {predictedTime(next,schedule.timezone,schedule.server_time)} · Intervalo de {schedule.interval_minutes} minutos</small>
  </div>
}
