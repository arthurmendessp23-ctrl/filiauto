export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}
export async function api<T>(path: string, method = 'GET', body?: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    method, signal, headers: body ? {'Content-Type': 'application/json'} : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await response.json()
  if (!response.ok) throw new ApiError(response.status, data.detail || 'Não foi possível concluir.')
  return data
}
export function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : 'Não foi possível conectar. Tente novamente.'
}
export type Workspace = {tenant_id: string; display_name: string; role: string; can_rename: boolean}
export type Account = {email: string; workspaces: Workspace[]}
export const money = (cents: number) => (cents / 100).toLocaleString('pt-BR', {style: 'currency', currency: 'BRL'})
export type Offer = {
 maximum_price_cents?:number|null;
 description?:string|null;
 pending_id?:string|null;
  art_config?:ArtConfig;conditions?:{confirmed:boolean;previous_price_cents:number|null;coupon_code:string};art_template_id?:string|null;message_template_id?:string|null;
  commission_cents?:number|null;rate_percent?:number|null;rating?:number|null;sales?:number|null;discount_percent?:number|null;
  manual_reviewed?:boolean;commercial?:{state:string;review_required:boolean;checkedAt?:string;proposed?:{name:string;price_cents:number}};
  original_url?:string;resolved_url?:string;
  headline?: string; niche?: string; secondary_color?: string; logo_asset?: string | null; updatedAt?: string;
  id: string; name: string; price_cents: number; url: string; message: string;
  photo_asset: string | null; brand: string; color: string; source: 'manual' | 'shopee';
  favorite?: boolean; verification_id?: string;
  status?: 'draft' | 'archived';
}
export type ArtConfig={family:string;product_scale:number;product_x:number;product_y:number;price_position:string;background:string}
