import type {ArtConfig} from './api'

// Historic names remain for persisted snapshots; the new studio exposes only Vitrine.
export const families:Record<string,string>={vitrine_moderna:'Vitrine Moderna',oferta_relampago:'Oferta Relâmpago',premium_minimalista:'Premium Minimalista',eletronicos:'Eletrônicos',moda_beleza:'Moda e Beleza'}
export const defaultArt=():ArtConfig=>({family:'vitrine_moderna',product_scale:1,product_x:.5,product_y:.5,price_position:'auto',background:'adaptable'})
