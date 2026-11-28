import {NicheSelect} from './niche_select'

export type ScoutCriteria = {
  niche: string
  minimum: string
  maximum: string
  rate: string
  order: string
  discounted: boolean
}

export const emptyScoutCriteria: ScoutCriteria = {
  niche: '', minimum: '', maximum: '', rate: '', order: 'relevance', discounted: false,
}

export function scoutPayload(value: ScoutCriteria) {
  return {
    niche: value.niche.trim(),
    minimum_cents: value.minimum ? Math.round(Number(value.minimum) * 100) : 0,
    maximum_cents: value.maximum ? Math.round(Number(value.maximum) * 100) : 100000000,
    minimum_rate_percent: value.rate ? Number(value.rate) : 0,
    minimum_discount_percent: value.discounted ? .01 : 0,
    order: value.order,
  }
}

const orders = [
  ['relevance', 'Melhores oportunidades'],
  ['commission', 'Maior comissão em reais'],
  ['rate', 'Maior percentual de comissão'],
  ['sales', 'Produtos mais vendidos'],
  ['discount', 'Maiores descontos confirmados'],
  ['price', 'Menores preços'],
  ['rating', 'Melhores avaliações'],
]

export function scoutOrderLabel(order?:string) {
  return orders.find(([id])=>id===(order==='popularity'?'sales':order))?.[1]||orders[0][1]
}

export function ScoutFilters({value, change, requireNiche=false,collapseExtras=false}:{
  value: ScoutCriteria
  change: (value: ScoutCriteria) => void
  requireNiche?: boolean
  collapseExtras?: boolean
}) {
  return <>
    <NicheSelect label="Nicho dos produtos" required={requireNiche} showGuide
      placeholder={requireNiche?'Selecione um nicho':'Todos os produtos'} value={value.niche} change={niche=>change({...value,niche})}/>
    <div className="form-grid">
      <label>Preço mínimo (R$)<input type="number" min="0" max="1000000" step=".01" placeholder="Sem mínimo"
        value={value.minimum} onChange={e=>change({...value, minimum:e.target.value})}/></label>
      <label>Preço máximo (R$)<input type="number" min=".01" max="1000000" step=".01" placeholder="Sem máximo"
        value={value.maximum} onChange={e=>change({...value, maximum:e.target.value})}/></label>
    </div>
    <label>O que deseja priorizar?<select value={value.order==='popularity'?'sales':value.order}
      onChange={e=>change({...value, order:e.target.value})}>{orders.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
    {collapseExtras?<details><summary>Comissão e descontos</summary><ExtraFilters value={value} change={change}/></details>:<ExtraFilters value={value} change={change}/>}
  </>
}

function ExtraFilters({value,change}:{value:ScoutCriteria;change:(value:ScoutCriteria)=>void}) {
 return <>
    <label>Comissão mínima (%)<input type="number" min="0" max="100" step=".01" placeholder="Sem mínimo"
      value={value.rate} onChange={e=>change({...value, rate:e.target.value})}/></label>
    <label className="check"><input type="checkbox" checked={value.discounted}
      onChange={e=>change({...value, discounted:e.target.checked})}/>Somente produtos com desconto informado pela Shopee</label>
 </>
}
