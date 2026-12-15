import {Meta} from './base'
import React,{useState,useEffect,useRef,useId} from 'react'
import {I,Brand,B,Dialog,match,Empty} from './base'
import {ThemePicker} from './Theme'
import {sections,roles,person,home,allowed,code} from '../domain/model.mjs'

export const palette={
 A:['#164ab0','Dirección','shield-check'], F:['#006450','Finanzas','wallet'],
 B:['#934109','Bodega','warehouse'], S:['#6341a4','Supervisión','hard-hat'],
 T:['#005469','Terreno','wrench'], C:['#42516b','Consulta','eye']
}
const groups=[
 ['Operación',['resumen','obras','hojas']],
 ['Logística',['inventario','cardex','cuadraturas','incidencias','compras']],
 ['Gestión',['solicitudes','presupuestos','finanzas','maestros']],
 ['Control',['reportes','bitacora','usuarios']]
]
const alias={inventario:'Bodega',solicitudes:'Comercial',maestros:'Directorio',bitacora:'Auditoría'}
const section=k=>sections.find(s=>s[1]===k)
export const nameFor=k=>section(k)?.[2]||({config:'Configuración',solicitar:'Requerimiento'}[k]||k)
const groupFor=page=>groups.find(([,keys])=>keys.includes(page))?.[0]
export function Roles({choose,close}){
 return <Dialog title="Seleccionar perfil" close={close}>
 <p>Modo demostración | Todos los datos son ficticios. Los cambios se conservan hasta recargar.</p>
 <div className="roles grid gap-2 mt-4">{Object.entries(roles).map(([key,label])=>
 <button className="flex items-center gap-3" style={{'--role-color':palette[key][0],'--blue':palette[key][0]}} key={key} onClick={()=>choose(key)}>
 <span className="rolemark"><I n={palette[key][2]}/></span>{label}<I n="chevron-right"/></button>)}</div>
 </Dialog>
}

function Rail({ctx,mobile=false}){
 const {r,page,go}=ctx
 const canOpen=k=>ctx.canOpen?ctx.canOpen(k):allowed(r,k)
 const nav=useRef(), [filter,setFilter]=useState('')
 const visible=groups.map(([label,keys])=>[label,keys.filter(k=>
   canOpen(k)&&match([nameFor(k),alias[k],label],filter.trim())
 )]).filter(([,keys])=>keys.length)
 useEffect(()=>{
   const el=nav.current
   const active=el.querySelector('[aria-current]')
   if(active&&!mobile){
     const y=active.getBoundingClientRect().top-el.getBoundingClientRect().top
     if(y<0||y+active.offsetHeight>el.clientHeight)el.scrollTop+=y-el.clientHeight/2
   }
 },[page,mobile])
 function navigate(e){
   const items=[...nav.current.querySelectorAll('button')]
   const index=items.indexOf(e.target)
   if(!items.length)return
   if(index<0){
     if(e.key==='ArrowDown'){e.preventDefault();items[0].focus()}
     if(e.key==='Enter'&&filter.trim()){e.preventDefault();items[0].click()}
     return
   }
   const dest={Home:0,End:items.length-1,ArrowUp:(index+items.length-1)%items.length,ArrowDown:(index+1)%items.length}[e.key]
   if(dest!=null){e.preventDefault();items[dest].focus()}
 }
 return <nav ref={nav} aria-label="Navegación principal" className="railnav" onKeyDown={navigate}>
   {mobile&&<label className="railfilter"><I n="search"/><input type="text" inputMode="search" placeholder="Filtrar secciones" aria-label="Filtrar secciones" value={filter} onChange={e=>setFilter(e.target.value)}/></label>}
   {visible.map(([group,keys])=><div key={group} role="group" aria-label={group}>
     <div className="group" aria-hidden="true">{group}</div>
     {keys.map(k=>{
       const label=alias[k]||nameFor(k)
       const title=alias[k]?label+' | '+nameFor(k):label
       return <button key={k} type="button" title={title} aria-label={label} aria-description={alias[k]?nameFor(k):undefined}
         aria-current={k===page?'page':undefined} onClick={()=>go(k)}>
         <I n={section(k)[3]} s={18}/><span>{label}</span>
       </button>
     })}
   </div>)}
   {!visible.length&&<p role="status">No hay secciones con ese nombre. Prueba con otra palabra.</p>}
 </nav>
}

export function Bread({ctx,title}){
 const {page,sub,r,go,list,documents}=ctx
 const current=nameFor(page)
 const purchase=page==='compras'&&sub&&(sub.startsWith('nuevo')?'Nuevo documento':
     sub.startsWith('editar-')?'Editar borrador':sub.startsWith('conciliar-')?'Conciliar guía':
     documents.find(d=>d.id===sub&&(r!=='B'||d.owner==='B'))?.folio)
 const extra=title||(page==='obras'&&list.find(w=>w.id===sub)?.name)||purchase
 if(page===(ctx.startPage??home(r))&&!extra)return null
 return <nav aria-label="Ruta de navegación" className="bread flex items-center gap-2 flex-wrap">
   <button onClick={()=>go(home(r))}>Inicio</button><I n="chevron-right" s={14}/>
   {extra&&<><button onClick={()=>go(page)}>{current}</button><I n="chevron-right" s={14}/></>}
   <b aria-current="page">{extra||current}</b>
 </nav>
}

function Account({ctx}){
 const {r,go,notifications,markRead,selectRoles,offline,setOffline,user,signOut}=ctx
 const userName=user?.name||person[r]
 const [pop,toggle]=useState(null)
 const anchor=useRef(),trigger=useRef(),panel=useRef(),id=useId()
 const n=notifications.filter(x=>!x.read).length
 useEffect(()=>{
   if(!pop)return
   const outside=e=>{if(!anchor.current?.contains(e.target))toggle(null)}
   const key=e=>{
     if(e.key==='Escape'){e.preventDefault();toggle(null);trigger.current?.focus()}
   }
   document.addEventListener('pointerdown',outside)
   document.addEventListener('focusin',outside)
   document.addEventListener('keydown',key)
   return ()=>{
     document.removeEventListener('pointerdown',outside)
     document.removeEventListener('focusin',outside)
     document.removeEventListener('keydown',key)
   }
 },[pop])
 const disclosure=type=>({
   'aria-expanded':pop===type,'aria-controls':pop===type?id:undefined,
   onClick:e=>{trigger.current=e.currentTarget;toggle(pop===type?null:type)},
   onKeyDown:e=>{
     if(e.key!=='ArrowDown')return
     e.preventDefault()
     trigger.current=e.currentTarget
     toggle(type)
     requestAnimationFrame(()=>panel.current?.querySelector('button')?.focus())
   }
 })
 const act=fn=>()=>{trigger.current?.focus();toggle(null);fn()}
 return <div className="account flex items-center gap-3" ref={anchor}>
   {allowed(r,'alertas')&&<div className="anchor">
     <button className="ring" aria-label="Notificaciones" aria-description={n+' sin leer'} {...disclosure('bell')}><I n="bell" s={21}/>{n>0&&<span>{n}</span>}</button>
     {pop==='bell'&&<section id={id} ref={panel} className="flyout notes" aria-label="Notificaciones recientes"><h2>Notificaciones</h2>
       {notifications.slice(0,4).map(x=><button key={x.id} onClick={act(()=>{markRead(x.id);go(x.to)})}><strong>{x.title}</strong><small><Meta>{x.detail}</Meta></small><span><Meta>{x.date} | {x.read?'Leída':'Sin leer'}</Meta></span></button>)}
       {!notifications.length&&<p>Sin avisos recientes.</p>}<B kind="link" onClick={act(()=>go('alertas'))}>Ver todas <I n="arrow-right"/></B>
     </section>}
   </div>}
   <div className="anchor">
     <button className="person flex items-center gap-2" aria-label={'Cuenta de '+userName} {...disclosure('account')}>
       <span className="avatar">{userName.split(' ').map(x=>x[0]).join('')}</span><span className="who">{userName}<small><Meta>{palette[r][1]}</Meta></small></span><I n="chevron-down" s={15}/>
     </button>
     {pop==='account'&&<section id={id} ref={panel} className="flyout profilebox" aria-label="Cuenta y preferencias"><b>{userName}</b><small><Meta>{roles[r]}</Meta></small>
       <ThemePicker compact/>
       <B i="user-round" onClick={act(()=>go('perfil'))}>Mi perfil</B>
       <B i="settings" onClick={act(()=>go('config'))}>Configuración</B>
       {selectRoles&&<B i="layers" onClick={act(selectRoles)}>Cambiar perfil</B>}
       {!user&&r==='T'&&<B i="wifi" onClick={act(()=>setOffline(!offline))}>Simular {offline?'conexión':'desconexión'}</B>}
       <B i="log-out" onClick={act(signOut||(()=>go('login')))}>Cerrar sesión</B>
     </section>}
   </div>
 </div>
}
export function Frame({ctx,title,children}){
 const {page,r,go,command,offline,queue}=ctx
 const [menu,setMenu]=useState(false)
 useEffect(()=>setMenu(false),[page,r,title])
 const acct=<Account ctx={ctx} key={r+page+title}/>
 const style={'--role-color':palette[r][0],'--blue':palette[r][0]}
 if(r==='T')return <div className="fieldapp rolebase" style={style}>
   <header className="mobilehead flex items-center justify-between"><Brand/>{acct}</header>
   <main id="principal" tabIndex="-1"><div className={'connection '+(offline?'amber':'green')} role="status"><I n={offline?'wifi-off':'wifi'} s={16}/>{offline?'Sin conexión | Los envíos quedan pendientes':'En línea'}</div>{children}</main>
   <footer role="navigation" aria-label="Navegación de terreno">
    {sections.filter(x=>ctx.canOpen?ctx.canOpen(x[1]):allowed(r,x[1])).map(([,k,label,i])=><button key={k}
     aria-current={k===page||(k==='terreno'&&page==='solicitar')?'page':undefined} onClick={()=>go(k)}>
     <I n={i} s={21}/>{label}{k==='cola'&&!ctx.user?' ('+queue.filter(x=>x.phase<2).length+')':''}
    </button>)}
   </footer>
 </div>
 return <div className="desktop rolebase" style={style}>
   <aside className="rail"><Brand/><Rail ctx={ctx}/><div className="railfoot"><span className="roleflag"><I n={palette[r][2]}/>{palette[r][1]}</span><small><Meta>{ctx.user?"FYAG":"Entorno de demostración"}</Meta></small></div></aside>
   <div className="workspace"><header className="deskhead flex items-center gap-3">
     <B i="menu" kind="plain menu" aria-haspopup="dialog" aria-expanded={menu} aria-label="Menú" onClick={()=>setMenu(true)}/><span className="compactlogo">FYAG</span>
     <button className="finder flex gap-2 items-center" onClick={command} aria-label="Buscar" title="Buscar o ejecutar una acción" aria-haspopup="dialog" aria-keyshortcuts="Control+k Meta+k">
       <I n="search"/><span>Buscar o ejecutar una acción</span><kbd>Ctrl K</kbd>
     </button>
     {acct}
   </header><main id="principal" tabIndex="-1"><Bread ctx={ctx} title={title}/>{children}</main></div>
   {menu&&<Dialog title="Menú" drawer close={()=>setMenu(false)}>
    <Rail mobile ctx={{...ctx,go:k=>{setMenu(false);go(k)}}}/>
   </Dialog>}
 </div>
}

const shortcuts=[
 ['cardex/reversas','Reversas','correcciones'],
 ['inventario/critico','Stock crítico','disponible mínimo'],
 ['inventario/catalogo','Mantención de catálogo','artículos'],
 ['inventario/categorías','Categorías','catálogo'],
 ['finanzas/pagar','Cuentas por pagar','abono proveedores'],
 ['finanzas/por cobrar','Cuentas por cobrar','cobros clientes'],
 ['maestros/proveedores','Proveedores','contactos'],
 ['maestros/contactos','Contactos','directorio']
]
export function Search({ctx,close}){
 const {list,r,go,open,stockList,documents,page}=ctx
 const [q,set]=useState(''),[at,focus]=useState(0)
 const input=useRef()
 const permissions=path=>allowed(r,path.split('/')[0])
 const contextual=path=>groupFor(path.split('/')[0])===groupFor(page)
 const entries=[
   ...('AS'.includes(r)?[['Nueva obra','Acción',()=>open('Nueva obra')]]:[]),
   ...(allowed(r,'compras')?[['Nuevo documento','Acción','compras/nuevo']]:[]),
   ...(allowed(r,'usuarios')?[['Nuevo usuario','Acción','usuarios/nuevo']]:[]),
   ...shortcuts.filter(([path])=>permissions(path)).map(([path,label,words])=>[label,'Acceso',path,words]),
   ...sections.filter(s=>allowed(r,s[1])).map(s=>[s[2],'Sección',s[1],alias[s[1]]]),
   ['Configuración','Cuenta','config','tema oscuro claro preferencias'],
   ...list.map(w=>[code(w)+' | '+w.name+' | '+w.client,'Obra','obras/'+w.id,w.city]),
   ...(allowed(r,'inventario')?stockList.map(a=>[a[0]+' | '+a[1],'Artículo','inventario/sku-'+a[0],a[3]]):[]),
   ...(allowed(r,'compras')?documents.filter(d=>r!=='B'||d.owner==='B').map(d=>[d.folio+' | '+d.supplier,'Compra','compras/'+d.id]):[]),
   ...(allowed(r,'maestros')?['Frutícola Las Palmas','Agrícola El Roble','Frío Sur','Repuestos Ñuble'].map((v,i)=>[v,i<2?'Cliente':'Proveedor',(i<2?'maestros/clientes':'maestros/proveedores')+'~buscar-'+encodeURIComponent(v)]):[])
 ]
 const terms=q.trim().split(/\s+/)
 const rank=([label,type,to])=>q.trim()&&match([label],q.trim())?3:typeof to==='string'&&contextual(to)?2:type==='Acción'?1:0
 const results=entries.filter(([label,type,,words])=>terms.every(word=>match([label,type,words],word))).sort((a,b)=>rank(b)-rank(a))
 function pick(i){const to=results[i]?.[2];if(to){close();typeof to==='string'?go(to):to()}}
 useEffect(()=>{input.current?.focus()},[])
 useEffect(()=>{document.getElementById('hit'+at)?.scrollIntoView({block:'nearest'})},[at,q])
 return <Dialog title="Buscar y ejecutar" close={close}>
   <input className="cmdinput" ref={input} autoFocus value={q} placeholder="Obra, SKU, folio o sección" role="combobox" aria-autocomplete="list"
     aria-expanded="true" aria-controls="results" aria-label="Búsqueda global" aria-activedescendant={results.length?'hit'+at:undefined}
     onChange={e=>{set(e.target.value);focus(0)}} onKeyDown={e=>{
      if(e.nativeEvent.isComposing)return
      if(e.key==='Enter'){e.preventDefault();pick(at)}
      if(results.length&&['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();focus((at+results.length+(e.key==='ArrowUp'?-1:1))%results.length)}
     }}/>
   <div className="search-help"><span role="status">{results.length} {results.length===1?'resultado':'resultados'}</span><span>↑ ↓ Elegir | Intro Abrir</span></div>
   <div id="results" role="listbox" aria-label="Resultados">
     {results.map(([label,type],i)=><button role="option" aria-selected={at===i} tabIndex="-1" id={'hit'+i} key={i} onClick={()=>pick(i)}><small><Meta>{type}</Meta></small><Meta>{label}</Meta></button>)}
   </div>
   {!results.length&&<Empty>Prueba con otra sección o con parte del nombre.</Empty>}
 </Dialog>
}
