import React,{useEffect,useId,useMemo,useRef,useState} from 'react'
import {B,Badge,Data,Detail,Dialog,Empty,Find,Head,Notice,Panel,Tabs,match} from '../../ui/base'
import {resources,choices,formPayload,permitted,statusKey,visibleFields} from './contracts.mjs'
import {connect,demoService,restService} from './service.mjs'
import './masters.css'

const groups={maestros:['clientes','proveedores','contactos'],inventario:['articulos','categorias'],usuarios:['usuarios','roles']}
const singular={clientes:'cliente',proveedores:'proveedor',contactos:'contacto',articulos:'artículo',categorias:'categoría',usuarios:'usuario'}
const label=kind=>resources[kind]?.label||'Roles y permisos'
const message=e=>e.message||'No se pudo completar la operación.'
const apiEnabled=import.meta.env.VITE_FYAG_M05_API==='true' && location.protocol!=='file:'
const exists=(row,spec)=>row?.[spec.id]!=null

export function Masters({ctx}){
 const {r,page,sub='',go,guard,masterService}=ctx
 const initial=page==='inventario'?(sub==='categorías'?'categorias':'articulos'):page==='usuarios'?'usuarios':sub.split('~')[0]
 const group=groups[page].filter(k=>k==='roles'?r==='A':permitted(k,r))
 const [kind,setKind]=useState(group.includes(initial)?initial:group[0])
 const [token,setToken]=useState(null)
 const service=useMemo(()=>masterService||(token?restService(r,token):demoService(r)),[r,token,masterService])
 const [rows,setRows]=useState([])
 const [lists,setLists]=useState({})
 const [pending,setPending]=useState(true)
 const [failure,setFailure]=useState('')
 const [feedback,setFeedback]=useState('')
 const [query,setQuery]=useState(()=>{try{return decodeURIComponent(sub.split('~buscar-')[1]||'')}catch{return ''}})
 const [status,setStatus]=useState('Todos')
 const [view,setView]=useState(page==='usuarios'&&sub==='nuevo'&&r==='A'?'edit':null)
 const [record,setRecord]=useState(null)
 const [busy,setBusy]=useState(false)
 const [version,refresh]=useState(0)
 const spec=resources[kind], writable=permitted(kind,r,'write')
 const working=useRef(false)
 useEffect(()=>{
  let current=true
  setPending(true);setFailure('')
  const related=kind==='contactos'?['clientes','proveedores']:kind==='articulos'?['categorias']:kind==='usuarios'?['roles']:[]
  Promise.all([service.list(kind),...related.map(k=>service.list(k))]).then(([data,...options])=>{
   if(!current)return
   setRows(data);setLists(Object.fromEntries(related.map((k,i)=>[k,options[i]])))
  }).catch(e=>{if(current){setRows([]);setFailure(message(e))}})
   .finally(()=>{if(current)setPending(false)})
  return ()=>{current=false}
 },[kind,service,version])
 function pick(name){setKind(group.find(k=>label(k)===name));setQuery('');setStatus('Todos');setFeedback('')}
 async function show(id){
  if(working.current)return
  working.current=true;setBusy(true);setFailure('')
  try{setRecord(await service.detail(kind,id));setView('detail')}
  catch(e){setFailure(message(e))}
  finally{working.current=false;setBusy(false)}
 }
 function dismiss(){if(!working.current){guard(false);setView(null)}}
 async function save(data,id){
  const saved=await service.save(kind,id,data)
  setRecord(saved);setView('detail');setFeedback('Cambios guardados.');guard(false);refresh(n=>n+1)
 }
 async function flip(){
  if(!writable||working.current)return
  working.current=true;setBusy(true);setFailure('')
  try{await save({[statusKey(spec)]:!record[statusKey(spec)]},record[spec.id])}
  catch(e){setFailure(message(e))}
  finally{working.current=false;setBusy(false)}
 }
 function entity(row){
  const k=row.id_cliente?'clientes':'proveedores'
  return lists[k]?.find(x=>String(x[resources[k].id])===String(row[resources[k].id]))?.razon_social||'—'
 }
 const visible=rows.filter(row=>kind==='roles'?match([row.nombre_rol],query):
  match([row[spec.name],row.rut,row.sku,row.codigoPrefijo,row.email,row.rol,String(row[spec.id])],query)&&
  (status==='Todos'||Boolean(row[statusKey(spec)])===(status==='Activos')))
 const heading=page==='maestros'?'Directorio':page==='inventario'?'Mantención de catálogo':'Usuarios y roles'
 return <div className="m05">
  <Head title={heading} sub={masterService||token?'Conectado a Django':'Revisión con datos ficticios guardados en este navegador'}>
   {page==='inventario'&&<B onClick={()=>go('inventario')} i="arrow-left">Volver a Bodega</B>}
   {!masterService&&apiEnabled&&<B onClick={()=>{if(token)setToken(null);else setView('connect')}}>{token?'Volver a demostración':'Conectar Django'}</B>}
   {writable&&<B kind="primary" i="plus" disabled={pending} onClick={()=>{setRecord(null);setView('edit')}}>{kind==='categorias'?'Nueva categoría':'Nuevo '+singular[kind]}</B>}
  </Head>
  {r==='F'&&page==='inventario'&&<Notice>Tu perfil puede consultar el catálogo.</Notice>}
  <Tabs label="Secciones de mantención" values={group.map(label)} current={label(kind)} onPick={pick}/>
  <Panel className="mt-4">
   <div className="toolbar">
    <Find value={query} change={setQuery} label="Buscar registro"/>
    {spec&&<label>Estado <select aria-label="Estado del registro" value={status} onChange={e=>setStatus(e.target.value)}>{['Todos','Activos','Inactivos'].map(s=><option key={s}>{s}</option>)}</select></label>}
    {(masterService||token)&&page==='inventario'&&<B onClick={()=>setView('recover')}>Buscar ficha por ID</B>}
   </div>
   {feedback&&<p className="m05-message" role="status">{feedback}</p>}
   {failure&&<div className="m05-message" role="alert"><Notice tone="red">{failure}</Notice><B onClick={()=>refresh(n=>n+1)}>Actualizar lista</B></div>}
   {pending?<p className="m05-message" role="status">Cargando registros…</p>:visible.length===0?<Empty title="Sin registros">Revisa la búsqueda o el estado seleccionado.</Empty>:kind==='roles'?
    <Data caption="Roles y permisos" heads={['Rol','Descripción','Acciones']} rows={visible.map(row=>[row.nombre_rol,row.descripcion,<B kind="link" onClick={()=>{setRecord(row);setView('role')}}>Ver permisos</B>])}/>:
    <Data caption={label(kind)} stateKey={JSON.stringify([query,status])} heads={['Registro','Referencia','Estado','Acciones']} rows={visible.map(row=>[
     row[spec.name],kind==='contactos'?entity(row):row.rut||row.sku||row.codigoPrefijo||row.rol||'—',
     <Badge tone={row[statusKey(spec)]?'green':'neutral'}>{row[statusKey(spec)]?'Activo':'Inactivo'}</Badge>,
     <B kind="link" disabled={busy} onClick={()=>show(row[spec.id])} aria-label={'Consultar '+row[spec.name]}>Consultar</B>
    ])}/>}
  </Panel>
  {view==='detail'&&exists(record,spec)&&<Dialog drawer title={record[spec.name]} close={dismiss}>
   <Badge tone={record[statusKey(spec)]?'green':'neutral'}>{record[statusKey(spec)]?'Activo':'Inactivo'}</Badge>
   <Detail items={[[ 'ID',record[spec.id]],...spec.fields.filter(f=>!['password','categoryId','entidad'].includes(f.key)).map(f=>[f.label,f.type==='checkbox'?(record[f.key]?'Sí':'No'):record[f.key]||record[f.key]===0?String(record[f.key]):'—']),...(kind==='articulos'?[['Categoría',record.category],['Stock físico',record.stock]]:[]),...(kind==='contactos'?[['Entidad asociada',entity(record)]]:[])]}/>
   {feedback&&<p role="status">{feedback}</p>}
   {writable&&<div className="m05-actions"><B kind="primary" onClick={()=>setView('edit')}>Editar</B><B onClick={()=>setView('confirm')}>{record[statusKey(spec)]?'Inactivar':'Reactivar'}</B></div>}
  </Dialog>}
  {view==='edit'&&writable&&<Editor kind={kind} record={record} lists={lists} close={dismiss} guard={guard} save={save} live={Boolean(masterService||token)}/>}
  {view==='confirm'&&writable&&<Dialog title={record[statusKey(spec)]?'Inactivar registro':'Reactivar registro'} close={()=>{if(!busy)setView('detail')}}>
   <p>{record[spec.name]}</p>
   <p>{record[statusKey(spec)]?'El registro conservará su historial.':'El registro volverá a estar activo.'}</p>
   {failure&&<div role="alert"><Notice tone="red">{failure}</Notice></div>}
   <div className="m05-actions"><B disabled={busy} onClick={()=>setView('detail')}>Cancelar</B><B disabled={busy} kind="primary" onClick={flip}>Confirmar cambio</B></div>
  </Dialog>}
  {view==='role'&&<Dialog drawer title={record.nombre_rol} close={dismiss}><p>{record.descripcion}</p><Permissions data={record.permisos_rbac_json}/></Dialog>}
  {view==='recover'&&<Dialog title="Buscar ficha por ID" close={dismiss}><p>El catálogo activo excluye los inactivos. Usa el ID guardado en la ficha para recuperarla.</p>
   <form onSubmit={e=>{e.preventDefault();show(new FormData(e.currentTarget).get('id'))}}><label className="field">ID<input name="id" required inputMode="numeric" pattern="[0-9]+"/></label>
   {failure&&<p role="alert">{failure}</p>}<B disabled={busy} type="submit" kind="primary">Buscar ficha</B></form>
  </Dialog>}
  {view==='connect'&&<Connection role={r} close={dismiss} onConnect={value=>{setToken(value);setFeedback('');dismiss()}}/>}
 </div>
}

function Permissions({data}){
 if(Array.isArray(data))return <ul>{data.map((v,i)=><li key={i}>{typeof v==='object'&&v?<Permissions data={v}/>:String(v)}</li>)}</ul>
 if(data&&typeof data==='object')return <dl className="m05-perms">{Object.entries(data).map(([k,v])=><div key={k}><dt>{k.replaceAll('_',' ')}</dt><dd><Permissions data={v}/></dd></div>)}</dl>
 return <span>{typeof data==='boolean'?(data?'Permitido':'No permitido'):data??'—'}</span>
}
function Editor({kind,record,lists,close,guard,save,live}){
 const spec=resources[kind],id=useId()
 const fields=visibleFields(spec,record)
 const [values,update]=useState(()=>Object.fromEntries(fields.map(f=>[f.key,
  f.type==='category'&&record?'':f.type==='password'?'':record?.[f.key]??f.initial??(f.type==='checkbox'?false:'')])))
 const [errors,setErrors]=useState({})
 const [status,setStatus]=useState('')
 const [dirty,setDirty]=useState(false)
 const [ask,setAsk]=useState(false)
 const [busy,setBusy]=useState(false)
 const sending=useRef(false),form=useRef()
 useEffect(()=>{if(Object.keys(errors).length)form.current?.querySelector('[aria-invalid="true"]')?.focus()},[errors])
 function changed(key,value){guard(true);setDirty(true);update(old=>({...old,[key]:value}));setErrors(old=>({...old,[key]:undefined}));setStatus('')}
 async function submit(e){
  e.preventDefault()
  if(sending.current)return
  setStatus('')
  const {data,errors:validation}=formPayload(kind,values,record)
  if(Object.keys(validation).length){setErrors(validation);setStatus('Revisa los campos indicados.');return}
  sending.current=true;setBusy(true)
  try{await save(data,record?.[spec.id])}
  catch(e){setErrors(e.fields||{});setStatus(message(e))}
  finally{sending.current=false;setBusy(false)}
 }
 const requestClose=()=>{if(!sending.current){if(dirty)setAsk(true);else close()}}
 return <Dialog drawer title={(record?'Editar ':kind==='categorias'?'Nueva ':'Nuevo ')+singular[kind]} close={requestClose}>
  <form ref={form} noValidate onSubmit={submit} className="m05-form">
   {kind==='usuarios'&&!live&&<Notice>Usa una contraseña ficticia. La demostración solo comprueba el formato y no la almacena.</Notice>}
   {fields.map(f=>{
    const inputId=id+f.key, val=values[f.key], options=choices(f,lists)
    const attrs={id:inputId,'aria-invalid':Boolean(errors[f.key]),'aria-describedby':errors[f.key]?inputId+'-error':undefined,
      required:(!record&&f.type==='password')||(f.required&&!(record&&f.change))}
    return <div className="field" key={f.key}>
     <label htmlFor={inputId}>{f.label}{attrs.required?' *':''}</label>
     {f.type==='checkbox'?<input {...attrs} type="checkbox" checked={val} onChange={e=>changed(f.key,e.target.checked)}/>:
      ['select','category','role','entity'].includes(f.type)?<select {...attrs} value={val} onChange={e=>changed(f.key,e.target.value)}><option value="">{record&&f.change?'Mantener '+record.category:'Selecciona una opción'}</option>{options.map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>:
      <input {...attrs} type={['email','password'].includes(f.type)?f.type:'text'} autoComplete={f.type==='password'?'new-password':'off'} inputMode={['decimal','integer'].includes(f.type)?'decimal':undefined} value={val} onChange={e=>changed(f.key,e.target.value)}/>}
     {errors[f.key]&&<small id={inputId+'-error'} className="m05-error">{errors[f.key]}</small>}
    </div>
   })}
   {status&&<div role="alert"><Notice tone="red">{status}</Notice></div>}
   {ask?<Notice tone="amber">Hay datos sin guardar. <B onClick={()=>setAsk(false)}>Seguir editando</B> <B onClick={close}>Descartar cambios</B></Notice>:
    <div className="m05-actions"><B disabled={busy} onClick={requestClose}>Cancelar</B><B disabled={busy} type="submit" kind="primary">{busy?'Guardando…':'Guardar cambios'}</B></div>}
  </form>
 </Dialog>
}
function Connection({role,close,onConnect}){
 const [error,setError]=useState(''),[busy,setBusy]=useState(false)
 const id=useId()
 async function submit(e){
  e.preventDefault();if(busy)return
  const form=new FormData(e.currentTarget)
  setBusy(true);setError('')
  try{onConnect(await connect(role,form.get('rut'),form.get('password')))}
  catch(e){setError(message(e))}
  finally{setBusy(false)}
 }
 return <Dialog title="Conectar Django local" close={close}>
  <p>Ingresa con una cuenta de prueba cuyo rol coincida con el perfil seleccionado.</p>
  <form className="m05-form" onSubmit={submit}>
   <label className="field" htmlFor={id+'-rut'}>RUT<input id={id+'-rut'} name="rut" required/></label>
   <label className="field" htmlFor={id+'-pass'}>Contraseña<input id={id+'-pass'} name="password" type="password" required/></label>
   {error&&<div role="alert"><Notice tone="red">{error}</Notice></div>}
   <B type="submit" disabled={busy} kind="primary">{busy?'Conectando…':'Conectar'}</B>
  </form>
 </Dialog>
}