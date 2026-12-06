export interface User { id:number; username:string; role:'ADMIN'|'USER'; balance:string }
export interface Station { id:number; name:string; address:string; region:string }
export type Status='IDLE'|'RESERVED'|'CHARGING'|'FAULT'
export interface Pile { id:number; pile_code:string; power_kw:string; status:Status }
export interface Reservation { id:number; pile_id:number; pile_code:string; expires_at:string; status:string }
export interface Order { id:number; pile_id:number; pile_code:string; start_time:string; status:string; total_amount:string; total_kwh:string }
export interface Detail { period_type:string; segment_start:string; segment_end:string; kwh:string; unit_price:string; service_fee:string; subtotal:string }
export interface Rule { period_type:string; start_minute:number; end_minute:number; elec_price:string; service_fee:string }
export interface Fault { id:number; pile_code:string; description:string; status:string }
export async function api<T>(path:string, method='GET', body?:unknown):Promise<T> {
  const token=sessionStorage.getItem('voltgrid-token')
  const response=await fetch('/api'+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:body===undefined?undefined:JSON.stringify(body)})
  if(response.status===401 && token && sessionStorage.getItem('voltgrid-token')===token){
    sessionStorage.removeItem('voltgrid-token')
    window.location.reload()
    throw new Error('登录已过期')
  }
  if(!response.headers.get('content-type')?.includes('application/json')){
    throw new Error(`服务暂时不可用（HTTP ${response.status}），请稍后重试`)
  }
  const result=await response.json()
  if(!response.ok || result.code!==0) throw new Error(result.message || '请求失败，请重试')
  return result.data as T
}
export const periods:Record<string,string>={PEAK:'峰段',VALLEY:'谷段',FLAT:'平段'}
export const statuses:Record<Status,string>={IDLE:'空闲',RESERVED:'已预约',CHARGING:'充电中',FAULT:'故障'}
export const hhmm=(n:number)=>String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')
export const localTime=(s:string)=>s?.replace('T',' ').slice(0,19)
