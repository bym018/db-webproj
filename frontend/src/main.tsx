import React,{useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {api,User,Station,Pile,Reservation,Order,Detail,Rule,Fault,statuses,periods,hhmm,localTime} from './api'
import {Operator,Dashboard} from './operator'
import './style.css'

function Brand(){return <div className="brand"><b>ϟ</b> VoltGrid</div>}
function Login({onLogin}:{onLogin:(user:User)=>void}){
 const [register,setRegister]=useState(false),[error,setError]=useState(''),[busy,setBusy]=useState(false)
 return <main className="login"><section className="cover"><Brand/><div><small>VOLTGRID / CHARGING NETWORK</small><h1>城市充电<br/>服务平台</h1><p>预约桩位 · 实时充电 · 分时结算</p></div><div className="powerline" aria-hidden="true"/></section><form onSubmit={async e=>{e.preventDefault();setBusy(true);setError('');const body=Object.fromEntries(new FormData(e.currentTarget));try{if(register)await api('/auth/register','POST',body);const data=await api<{access_token:string,user:User}>('/auth/login','POST',body);sessionStorage.setItem('voltgrid-token',data.access_token);onLogin(data.user)}catch(e){setError(String((e as Error).message))}finally{setBusy(false)}}}>
 <h2>{register?'注册车主账号':'登录 VoltGrid'}</h2><label>用户名<input name="username" required autoComplete="username"/></label><label>密码<input name="password" type="password" required autoComplete={register?'new-password':'current-password'}/></label>{error&&<p role="alert">{error}</p>}<button disabled={busy}>{register?'注册并登录':'登录'}</button><button type="button" className="quiet" onClick={()=>{setRegister(!register);setError('')}}>{register?'返回登录':'注册车主账号'}</button></form></main>
}
type Snapshot={stations:Station[];piles:Pile[];rs:Reservation[];orders:Order[];rules:Rule[];faults:Fault[];stats:Dashboard[]}
const empty:Snapshot={stations:[],piles:[],rs:[],orders:[],rules:[],faults:[],stats:[]}
function Workspace({initial,logout}:{initial:User;logout:()=>void}){
 const [user,setUser]=useState(initial),[station,setStation]=useState(0),[data,setData]=useState(empty),[rev,refresh]=useState(0),[page,setPage]=useState(initial.role==='ADMIN'?'运营大盘':'充电站'),[msg,message]=useState(''),[busy,working]=useState(false),[clock,tick]=useState(Date.now()),[details,bill]=useState<Detail[]|null>(null),[fault,report]=useState<Pile|null>(null)
 const lock=useRef(false)
 useEffect(()=>{const i=setInterval(()=>tick(Date.now()),1000);return()=>clearInterval(i)},[])
 useEffect(()=>{let live=true,timer:ReturnType<typeof setTimeout>;async function poll(){try{
 const [me,stations,rs,orders,rules,faults,stats]=await Promise.all([api<User>('/users/me'),api<Station[]>('/stations'),api<Reservation[]>('/reservations/my'),api<Order[]>('/orders/my'),api<Rule[]>('/tariffs'),initial.role==='ADMIN'?api<Fault[]>('/admin/faults'):[],initial.role==='ADMIN'?api<Dashboard[]>('/admin/dashboard'):[]])
 const active=station||stations[0]?.id||0
 const piles=active?await api<Pile[]>('/stations/'+active+'/piles'):[]
 if(live){setUser(me);setData({stations,rs,orders,rules,faults,stats,piles});if(active!==station)setStation(active)}
 }catch(e){if(live)message((e as Error).message)}finally{if(live)timer=setTimeout(poll,3000)}}poll();return()=>{live=false;clearTimeout(timer)}},[station,rev,initial.role])
 async function action(task:()=>Promise<unknown>,success='操作成功'){if(lock.current)return;lock.current=true;working(true);try{await task();message(success);refresh(n=>n+1)}catch(e){message((e as Error).message)}finally{lock.current=false;working(false)}}
 function mutate(path:string,body?:unknown){return action(()=>api(path,'POST',body))}
 function receipt(id:number){return action(async()=>bill(await api<Detail[]>('/orders/'+id+'/details')),'')}
 function stop(order:Order,simulate=false){return action(async()=>{
 const day=order.start_time.slice(0,10),next=new Date(Date.parse(day+'T00:00:00Z')+86400000).toISOString().slice(0,10)
 await api('/orders/'+order.id+(simulate?'/simulate-stop':'/stop'),'POST',simulate?{mock_start_time:day+'T23:00:00',mock_end_time:next+'T01:00:00'}:undefined);bill(await api<Detail[]>('/orders/'+order.id+'/details'))},'订单已结算')}
 const current=data.stations.find(s=>s.id===station),tabs=initial.role==='ADMIN'?['运营大盘','充电站','我的订单','分时电价']:['充电站','我的订单','分时电价']
 return <><header><Brand/><nav>{tabs.map(tab=><button key={tab} className={page===tab?'active':''} onClick={()=>setPage(tab)}>{tab}</button>)}</nav><button className="quiet" onClick={logout}>{user.username} · 退出</button></header><main className="workspace">
 <div className="heading"><div><small>VOLTGRID / {user.role==='ADMIN'?'OPERATIONS':'DRIVER'}</small><h1>{page}</h1></div><div className="balance">账户余额 <strong>¥ {user.balance}</strong></div></div>
 {msg&&<aside role="status">{msg}<button className="quiet" onClick={()=>message('')}>关闭</button></aside>}
 {page==='充电站'&&<><section className="station"><div><small>{current?.region}</small><h2>{current?.name||'正在加载站点'}</h2><p>{current?.address}</p></div><label>选择站点<select value={station} onChange={e=>{setStation(+e.target.value);setData(d=>({...d,piles:[]}))}}>{data.stations.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label></section><div className="section-title"><h2>实时桩位</h2><small>每 3 秒刷新</small></div><div className="gridcards">{data.piles.map(p=>{
 const r=data.rs.find(r=>r.pile_id===p.id&&r.status==='ACTIVE'),o=data.orders.find(o=>o.pile_id===p.id&&o.status==='CHARGING')
 const remaining=r?Math.max(0,Math.ceil((Date.parse(/[zZ]|[+-]\d\d:\d\d$/.test(r.expires_at)?r.expires_at:r.expires_at+'+08:00')-clock)/1000)):0
 return <article key={p.id}><div className="row"><span className={'badge '+p.status}>{statuses[p.status]}</span><small>{p.power_kw} kW</small></div><h2>{p.pile_code}</h2>{r&&<p>预约剩余 {Math.floor(remaining/60)} 分 {remaining%60} 秒</p>}<div className="actions">{p.status==='IDLE'&&<button disabled={busy} onClick={()=>mutate('/reservations',{pile_id:p.id})}>预约</button>}{(p.status==='IDLE'||r)&&<button disabled={busy} onClick={()=>mutate('/orders/start',{pile_id:p.id,reservation_id:r?.id})}>扫码启充</button>}{r&&<button disabled={busy} onClick={()=>mutate('/reservations/'+r.id+'/cancel')}>取消预约</button>}{o&&<><button disabled={busy} onClick={()=>stop(o)}>停止结算</button><button disabled={busy} onClick={()=>stop(o,true)}>模拟跨零点结算</button></>}{p.status!=='FAULT'&&<button className="quiet" onClick={()=>report(p)}>报修</button>}</div></article>})}</div></>}
 {page==='我的订单'&&<section className="panel"><h2>充电记录</h2>{!data.orders.length&&<p>暂无充电订单。</p>}{data.orders.map(o=><div key={o.id} className="listrow"><div><b>{o.pile_code}</b><p>#{o.id} · {localTime(o.start_time)}</p></div><span>{o.status==='CHARGING'?'充电中':'¥ '+o.total_amount} · {o.total_kwh} kWh</span>{o.status==='CHARGING'?<button disabled={busy} onClick={()=>stop(o)}>停止结算</button>:<button onClick={()=>receipt(o.id)}>查看账单</button>}</div>)}</section>}
 {page==='分时电价'&&<section className="panel"><h2>当日电价</h2><div className="scroll"><table><thead><tr>{['类型','时段','电费（元/kWh）','服务费（元/kWh）'].map(t=><th key={t}>{t}</th>)}</tr></thead><tbody>{data.rules.map(r=><tr key={r.start_minute}><td>{periods[r.period_type]}</td><td>{hhmm(r.start_minute)} – {hhmm(r.end_minute)}</td><td>{r.elec_price}</td><td>{r.service_fee}</td></tr>)}</tbody></table></div></section>}
 {page==='运营大盘'&&<Operator data={data} busy={busy} action={action}/>}
 </main>{details&&<div className="veil"><section role="dialog" aria-modal="true" aria-label="分时账单" className="modal"><div className="row"><h2>分时账单</h2><button className="quiet" onClick={()=>bill(null)}>关闭</button></div>{!details.length&&<p>本次充电尚未产生计费明细。</p>}{details.map((d,i)=><div key={i} className="billrow"><div className="row"><b>{periods[d.period_type]}</b><strong>¥ {d.subtotal}</strong></div><p>{localTime(d.segment_start)} → {localTime(d.segment_end)}</p><p>{d.kwh} kWh · 电价 {d.unit_price} + 服务费 {d.service_fee} 元/kWh</p></div>)}</section></div>}
 {fault&&<div className="veil"><form className="modal" onSubmit={e=>{e.preventDefault();const description=new FormData(e.currentTarget).get('description');action(async()=>{await api('/faults','POST',{pile_id:fault.id,description});report(null)},'报修已提交');}}><h2>{fault.pile_code} 故障报修</h2><label>故障描述<textarea required name="description" maxLength={500}/></label><div className="actions"><button disabled={busy}>提交报修</button><button type="button" className="quiet" onClick={()=>report(null)}>取消</button></div>{msg&&<p role="status">{msg}</p>}</form></div>}</>
}
function App(){const [user,setUser]=useState<User|null>(null),[loading,setLoading]=useState(!!sessionStorage.getItem('voltgrid-token'));useEffect(()=>{if(sessionStorage.getItem('voltgrid-token'))api<User>('/users/me').then(setUser).catch(()=>sessionStorage.removeItem('voltgrid-token')).finally(()=>setLoading(false))},[]);if(loading)return <main className="workspace">正在连接 VoltGrid…</main>;return user?<Workspace initial={user} logout={()=>{sessionStorage.removeItem('voltgrid-token');setUser(null)}}/>:<Login onLogin={setUser}/>}
createRoot(document.getElementById('root')!).render(<App/>)
