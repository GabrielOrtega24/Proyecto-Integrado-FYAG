import {Meta} from './ui/base'
import React,{useState,useRef,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import 'ui-theme'
import LiveApp from './live/LiveApp'
import './ui/styles.css'
import {B,Panel,Head,Dialog,Detail,Empty} from './ui/base'
import {Frame,Search,Roles,nameFor} from './ui/Shell'
import {Public} from './features/Public'
import {Works, Dashboard} from './features/Works'
import {Action,isFullPage} from './features/Actions'
import {Lists} from './features/Lists'
import {Masters} from './features/maestros/Masters'
import {FieldApp,Requests} from './features/Field'
import {Purchases} from './features/Purchases'
import {initialDocuments,purchaseMovements} from './domain/purchases.mjs'
import {roles,person,home,allowed,rows,visibleWorks,stock,makeAlerts,active,spent} from './domain/model.mjs'
import './ui/shell.css'
import {ThemeProvider} from './ui/Theme'
import {ViewScope,resetTarget} from './ui/ViewState'
import {useHistory} from './ui/useHistory'
import {sections} from './domain/model.mjs'
import './ui/tokens.css'

const plan=rows.map((w,i)=>({...w,hours:[24,40,18,12,0,0,5,0][i],hasCosts:!!w.cost,
 hasDispatches:[0,1,2,3,6].includes(i),materialValue:[420000,105000,320000,80000,0,0,120000,0][i]}))
function App({initialRole,onExit}){
 const [r,role]=useState(initialRole || 'A'),[path,route]=useState(initialRole ? home(initialRole) : 'home'),[modal,show]=useState(null)
 const [overlay,layer]=useState(''),[toast,say]=useState(''),[ask,confirm]=useState(null)
 const [works,setWorks]=useState(plan),[queue,setQueue]=useState([]),[offline,setOffline]=useState(false)
 const [quotes,setQuotes]=useState([]),[documents,setDocuments]=useState(initialDocuments)
 const [pastCounts,archive]=useState([]),[count,updateCount]=useState({id:'IF-012',expected:4,qty:3,closed:true})
 const [adjusted,setAdjusted]=useState(false),[reads,read]=useState([]),[prefs,configure]=useState({})
 const [revision,refresh]=useState(0)
 const dirty=useRef(false),guard=b=>{dirty.current=b}
 const [page,sub]=path.split('/'),pub=['home','login'].includes(page),full=modal&&isFullPage(modal.t)
 const list=visibleWorks(r,works),pref=prefs[r]||{}
 function safe(fn){
   if(dirty.current)confirm(()=>()=>{guard(false);confirm(null);fn()})
   else fn()
 }
 function close(){safe(()=>show(null))}
 function open(t,a){safe(()=>{if(isFullPage(t))remember();show({t,a});layer('')})}
 function notify(message){guard(false);show(null);say(message)}
 function change(to,restore=false){
   if(!restore&&resetTarget(r,to))refresh(n=>n+1)
   route(to);layer('');show(null);say('')}
 const {go,back,reset,remember}=useHistory({path,dirty,safe,change,full})
 function choose(k){layer('');safe(()=>{role(k);reset(home(k))})}
 const selectRoles=()=>layer('roles')
 const command=()=>layer('search')
 function setCount(next){
   if(count.closed&&!next.closed){
     archive(prev=>[{...count,adjusted},...prev])
     updateCount({...next,id:'IF-'+String(13+pastCounts.length).padStart(3,'0')})
   }else updateCount({...count,...next})
 }
 const movements=[...[{...count,adjusted},...pastCounts].filter(c=>c.adjusted).map(c=>({
   id:'AJ-'+c.id,type:'Ajuste',item:stock[0][1],folio:c.id,qty:c.qty-c.expected
 })),...purchaseMovements(documents)]
 const stockList=stock.map(row=>row.map((v,i)=>i===4?Number(movements.filter(m=>m.item===row[1]).reduce((a,m)=>a+m.qty,v).toFixed(2)):v))
 const alerts=[...works.filter(w=>active(w)&&w.budget>0&&w.cost>w.budget).map(w=>['triangle-alert','red','Presupuesto excedido',w.name+' | '+spent(w.cost,w.budget),'obras/'+w.id,'Obras']),...makeAlerts(stockList).slice(1)]
 const markRead=id=>read(s=>[...new Set([...s,r+id])])
 const notifications=alerts.map(([, ,title,detail,to],i)=>({title,detail,to,id:to,date:['13 dic | 10:45','13 dic | 09:20','12 dic | 17:03'][i]||'12 dic',read:reads.includes(r+to)}))
 const ctx={signOut:onExit ? ()=>safe(onExit) : undefined,r,page,sub,list,go,back,open,notify,guard,selectRoles,command,works,setWorks,queue,setQueue,offline,setOffline,quotes,setQuotes,documents,setDocuments,stockList,movements,count,setCount,pastCounts,adjusted,setAdjusted,alerts,notifications,markRead,onRead:markRead}
 useEffect(()=>{if(toast){const id=setTimeout(()=>say(''),4800);return ()=>clearTimeout(id)}},[toast])
 useEffect(()=>{
  const keys=e=>{if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'&&!pub&&r!=='T'&&!overlay&&!modal&&!document.querySelector('dialog[open]')){e.preventDefault();command()}}
  const leave=e=>{if(dirty.current){e.preventDefault();e.returnValue=''}}
  window.addEventListener('keydown',keys);window.addEventListener('beforeunload',leave)
  return ()=>{window.removeEventListener('keydown',keys);window.removeEventListener('beforeunload',leave)}
 })
 useEffect(()=>{
   document.title='FYAG | '+(page==='home'?'Frío y Agroindustria':page==='login'?'Iniciar sesión':full?modal.t:nameFor(page))
   const h=document.querySelector('main h1')||document.querySelector('h1')
   if(h){h.tabIndex=-1;h.focus({preventScroll:true})}
 },[path,r,full])
 function account(){
  const config=page==='config'
  return <><Head title={config?'Configuración':'Mi perfil'} sub={roles[r]}/>
   <Panel className="p-6 accountcard">
   {config?<><h2>Accesibilidad</h2><p>Estos ajustes se aplican al perfil actual durante la sesión.</p>
    {[['big','Texto ampliado'],['motion','Reducir movimiento'],['contrast','Reforzar contraste']].map(([id,label])=><label className="prefrow" key={id}><input type="checkbox" checked={!!pref[id]} onChange={e=>configure({...prefs,[r]:{...pref,[id]:e.target.checked}})}/>{label}</label>)}</>:
    <><div className="profile-title"><span className="avatar">{person[r].split(' ').map(v=>v[0]).join('')}</span><div><h2>{person[r]}</h2><p>{roles[r]}</p></div></div>
    <h3>Accesos de este perfil</h3>
    <div className="profile-access">{sections.filter(([,p])=>p!=='perfil'&&allowed(r,p)).map(([,p,label,icon])=><B key={p} i={icon} onClick={()=>go(p)}>{label}</B>)}</div>
    {r==='T'&&<><h3>Mi actividad</h3><p><Meta>{list.filter(active).length} obras activas | {queue.length} envíos en esta sesión</Meta></p>{list.filter(w=>w.hours>0).map(w=><p key={w.id}>HS-{w.id} | {w.name} | {w.signed?'Firmada':'Pendiente de firma'}</p>)}</>}
    <div className="flex flex-wrap gap-3 mt-4"><B i="settings" onClick={()=>go('config')}>Configuración</B><B i="layers" onClick={selectRoles}>Cambiar perfil</B></div></>}
    <B className="mt-4" i="arrow-left" onClick={()=>back(home(r))}>Volver</B>
   </Panel></>
 }
 function body(){
   if(full)return <Action key={modal.t} ctx={ctx} modal={modal} close={close}/>
   if(page==='config'||page==='perfil')return account()
   if(r==='T')return <FieldApp key={path} ctx={ctx}/>
   if(!allowed(r,page))return <Empty title="Sin acceso a esta vista"/>
   if(page==='resumen')return <Dashboard key={path+r} ctx={ctx}/>
   if(page==='obras')return <Works key={path+r} ctx={ctx}/>
   if(page==='compras')return <Purchases key={path+r} ctx={ctx}/>
   if(page==='solicitudes')return <Requests ctx={ctx}/>
   if(page==='maestros'||page==='usuarios'||page==='inventario'&&['catalogo','categorías'].includes(sub?.split('~')[0]))return <Masters key={path+r} ctx={ctx}/>
   return <Lists key={path+r} ctx={ctx}/>
 }
 return <div className={pub?'':Object.keys(pref).filter(k=>pref[k]).join(' ')}>
 {pub?<Public page={page} go={go} selectRoles={selectRoles} login={()=>choose('A')}/>:<>
 <a className="skip" href="#principal" onClick={e=>{e.preventDefault();document.getElementById('principal')?.focus()}}>Saltar al contenido</a>
 <Frame title={full?modal.t:''} ctx={ctx}><ViewScope key={revision} role={r} path={path}>{body()}</ViewScope></Frame>
 {modal&&!full&&<Action key={modal.t} ctx={ctx} modal={modal} close={close}/>}</>}
 {overlay==='roles'&&<Roles choose={choose} close={()=>layer('')}/>}
 {overlay==='search'&&<Search ctx={ctx} close={()=>layer('')}/>}
 {ask&&<Dialog title="Hay cambios sin guardar" close={()=>confirm(null)}><p>Al salir se perderán los cambios que aún no hayas guardado.</p><div className="flex gap-3 flex-wrap mt-4"><B onClick={()=>confirm(null)}>Seguir editando</B><B kind="danger" onClick={ask}>Descartar y salir</B></div></Dialog>}
 <div role="status" aria-live="polite">{toast&&<button className="toast" onClick={()=>say('')}><Meta>{toast}</Meta> ×</button>}</div>
 </div>
}
createRoot(document.getElementById('root')).render(<ThemeProvider>{import.meta.env.VITE_FYAG_M05_API ? <LiveApp Demo={App}/> : <App/>}</ThemeProvider>)
