import {Meta} from '../ui/base'
import {exportReport} from '../domain/export'
import React, {useState, useRef, useEffect} from 'react'
import {B, Notice, Data, Dialog, Detail, Head, Panel} from '../ui/base'
import {roles, services, money, transitions, stock, active, person, code} from '../domain/model.mjs'
import '../ui/actions.css'

import {actionFor, fields, isFullPage, isRequired, sectionsFor} from './actionSchema.mjs'
export {isFullPage}
const tips={
 resolveReversal:'Aprobar crea un movimiento compensatorio. Rechazar conserva el saldo original.',
 requestReversal:'El movimiento original se conserva. Solo Administración General puede aprobar esta solicitud.',
 dispatch:'La salida se valora al costo promedio y la obra recibe el cargo a precio de lista.',
 closeCount:'El acta queda cerrada para edición. El cierre por sí solo no modifica el inventario.',
 approveAdjustment:'La diferencia se aplicará al saldo físico y quedará vinculada al acta.',
 issueQuote:'El presupuesto dejará de ser editable y quedará pendiente de resolución.',
 resolveQuote:'El presupuesto aprobado quedará bloqueado para edición.',
 sendSummary:'El resumen iría dirigido a Finanzas. El modo de demostración no envía correo.',
 changeState:'Toda transición requiere un motivo y quedará en el historial de la obra.'
}
import {cleanRut,validRut as rutOK} from '../domain/rut.mjs'
const unique=xs=>[...new Set(xs.filter(Boolean))]
const shortDate=d=>d?new Date(d+'T12:00:00').toLocaleDateString('es-CL',{day:'2-digit',month:'short'}):'—'
const numeric=s=>Number(String(s??'').replaceAll('.','').replace(',','.').replace(/[^\d.]/g,''))

function Report({ctx,type,close}){
 const [filter,set]=useState({})
 const exporting=useRef(false),[pending,setPending]=useState(false),[failure,setFailure]=useState('')
 async function download(){
   if(exporting.current)return
   exporting.current=true
   setPending(true)
   setFailure('')
   try{await exportReport(type,heads,result,filter.Formato)}
   catch{setFailure('No pudimos preparar el informe. Revisa el formato y vuelve a intentarlo.')}
   finally{exporting.current=false;setPending(false)}
 }
 const work=['Operativo','Rentabilidad'].includes(type),cash=type==='Financiero'
 const controls=work?['Obra','Estado','Cliente']:cash?['Tipo','Cliente']:['Artículo']
 const data=work?ctx.list.map(w=>({
   Fecha:w.createdAt||'2026-12-01',Obra:code(w),Cliente:w.client,Estado:w.status,Proyecto:w.name,
   Servicio:w.type,Técnico:w.tech||'Sin asignar',Presupuesto:money(w.budget),Costo:money(w.cost),
   Margen:w.budget&&w.cost!=null?money(w.budget-w.cost):'—'
 })):cash?[
   {Fecha:'2026-12-12',Tipo:'Cobro a cliente',Cliente:'Agrícola Santa Inés',Referencia:'OB-2026-032',Monto:'$250.000'},
   {Fecha:'2026-12-10',Tipo:'Pago a proveedor',Cliente:'',Referencia:'F-4773',Monto:'$500.000'}
 ]:type==='Mermas'?[
 {Fecha:'2026-12-10',Folio:'K-8040',Artículo:'REF-014',Tipo:'Merma',Cantidad:-1},
 ...ctx.movements.filter(m=>m.type==='Ajuste').map(m=>({Fecha:'2026-12-13',Folio:m.id,Artículo:'REF-014',Tipo:m.type,Cantidad:m.qty}))
 ]:[
   ...(ctx.count.closed?[ctx.count]:[]),...(ctx.pastCounts||[]),{id:'IF-011',qty:6,expected:6,sku:'CLI-082'}
 ].filter(c=>type!=='Mermas'||c.qty!==(c.expected??4)).map(c=>({
    Fecha:c.id==='IF-011'?'2026-12-12':'2026-12-13',Acta:c.id||'IF-012',Artículo:c.sku||'REF-014',
    Esperado:c.expected??4,Contado:c.qty,Diferencia:Number((c.qty-(c.expected??4)).toFixed(2))
 }))
 const heads=work?['Obra','Proyecto','Cliente','Estado',...(type==='Operativo'?['Servicio','Técnico']:['Presupuesto','Costo','Margen'])]:cash?['Fecha','Tipo','Cliente','Referencia','Monto']:type==='Mermas'?['Folio','Fecha','Artículo','Tipo','Cantidad']:['Acta','Fecha','Artículo','Esperado','Contado','Diferencia']
 const bad=filter.Desde&&filter.Hasta&&filter.Desde>filter.Hasta
 const result=data.filter(row=>(!filter.Desde||row.Fecha>=filter.Desde)&&(!filter.Hasta||row.Fecha<=filter.Hasta)&&controls.every(k=>!filter[k]||filter[k]===row[k]))
 function update(key,value){set(prev=>({...prev,[key]:value,...(key==='Tipo'&&value==='Pago a proveedor'?{Cliente:''}:{})}))}
 return <div className="actions-page">
  <B kind="link" i="arrow-left" onClick={close}>Reportes</B>
  <Head title={'Informe | '+type} sub="Vista previa sobre datos de demostración"/>
  <Panel className="act-card"><div className="act-title"><h2>Filtros del informe</h2><B kind="link" onClick={()=>set({})}>Limpiar filtros</B></div>
  <div className="act-filters">{['Desde','Hasta',...controls,'Formato'].map(key=>
    <label className="field" key={key}><span>{key}</span>
    {['Desde','Hasta'].includes(key)?<input type="date" value={filter[key]||''} onChange={e=>update(key,e.target.value)} aria-invalid={!!bad} aria-describedby={bad?'date-error':undefined}/>:<select disabled={key==='Cliente'&&filter.Tipo==='Pago a proveedor'} value={filter[key]||(key==='Formato'?'PDF':'')} onChange={e=>update(key,e.target.value)}>{key!=='Formato'&&<option value="">Todos</option>}{(key==='Formato'?['PDF','Excel (.xlsx)']:unique(data.map(x=>x[key]))).map(v=><option key={v}>{v}</option>)}</select>}</label>)}</div>
   {bad&&<p id="date-error" role="alert">El término del periodo no puede ser anterior al inicio.</p>}
   <p>{work?'Se filtra por creación de obra.':cash?'Se filtra por fecha de pago.':'Se filtra por fecha y código de artículo.'}</p>
  </Panel>
  <Panel className="act-preview"><div className="act-title"><h2 aria-live="polite">{bad?'Revisa las fechas':result.length+' registros'}</h2>
  <B kind="primary" i="download" disabled={!!bad||!result.length||pending} aria-busy={pending} onClick={download}>{pending?'Preparando…':filter.Formato==='Excel (.xlsx)'?'Descargar Excel':'Imprimir / guardar PDF'}</B></div>
  {failure&&<div role="alert"><Notice tone="red">{failure}</Notice></div>}
  {!bad&&<Data staticRows heads={heads} rows={result.map(row=>heads.map(k=>k==='Fecha'?shortDate(row[k]):row[k]||row[k]===0?row[k]:'—'))}/>}</Panel></div>
}

function detail(t,a,ctx){
 const {open,r,go,notify}=ctx
 if(t==='itemDetail')return <>
  <h3>{a[1]}</h3><Detail items={[['Código',a[0]],['Categoría',a[2]],['Ubicación',a[3]],['Mínimo',a[6]+' '+a[7]],['Físico',a[4]],['Comprometido',a[5]],['Disponible',Number((a[4]-a[5]).toFixed(2))]]}/>
  {'AF'.includes(r)&&<><h3>Últimos costos confirmados</h3><Data heads={['Fecha','Costo efectivo']} rows={[[ '11 dic','$18.200'],['30 nov','$18.000'],['16 nov','$17.400']]}/></>}
  {'AB'.includes(r)&&<B kind="primary" i="pencil" onClick={()=>go('inventario/catalogo~buscar-'+encodeURIComponent(a[0]))}>Editar artículo</B>}</>
 if(t==='conflictDetail')return <>
  <Notice tone="amber">{a?.folio||'HS-038'} recibida. Consumo pendiente de validación en Bodega.</Notice>
  <Detail items={[[ 'Obra',a?.work||'Cámara de frío N° 3'],['Artículo',a?.name||'Válvula de expansión'],['Declarado',(a?.reported??6)+' '+(a?.unit||'un')],['Disponible al sincronizar',a?.available==null?'—':a.available+' '+(a.unit||'un')],['Stock confirmado','Sin cambios']]}/>
  <p>Contrasta la cantidad informada con los despachos y la existencia física. No vuelvas a registrar el consumo.</p>
  <div className="act-actions">{'AB'.includes(r)&&<B i="warehouse" onClick={()=>go('inventario')}>Revisar existencias</B>}{'ABC'.includes(r)&&<B i="history" onClick={()=>go('cardex')}>Consultar Kardex</B>}</div></>
 if(t==='sheetDetail')return <>
  <h3>HS-{a.id} | {a.name}</h3>
  <Detail items={[[ 'Técnico',a.tech],['Horas de la visita','4 h'],['Equipo','Evaporador'],['Prueba de ventilación','Sí'],['Consumo','Cable EVA | 12 m'],['Fotos','2 archivos WebP'],['Firma',a.signed?'Recibida':'Pendiente']]}/>
  {a.signed?<B i="download" onClick={()=>notify('Comprobante de prueba. El PDF real exige una firma verificada.')}>Comprobante PDF</B>:<Notice tone="amber">El comprobante requiere la firma del cliente.</Notice>}</>
 if(t==='compare')return <Detail items={[[ 'Fecha',a[0]],['Usuario',a[1]],['Acción',a[2]],['Registro',a[3]],['Anterior',a[2]==='Actualizar obra'?'20 h':a[2]==='Cerrar conteo'?'Abierto':'Borrador'],['Nuevo',a[2]==='Actualizar obra'?'24 h':a[2]==='Cerrar conteo'?'Cerrado':'Confirmado'],['Motivo','Verificación del registro'],['IP de ejemplo','192.0.2.1']]}/>
 if(t==='quoteDetail')return <><Detail items={a.map((x,i)=>[['Folio','Cliente','Neto','Margen esperado','Estado'][i],x])}/>{a[4]==='Borrador'&&'AF'.includes(r)&&<B i="pencil" onClick={()=>open('Editar presupuesto',a)}>Editar borrador</B>}</>
 return null
}

export function Action({ctx,modal,close}){
 const action=actionFor(modal.t)
 if(!action)return <Dialog title="Acción no disponible" close={close}><Notice tone="amber">Vuelve al listado y selecciona una operación válida.</Notice></Dialog>
 const {id,title}=action
 if(id==='report')return <Report ctx={ctx} type={modal.a} close={close}/>
 const view=detail(id,modal.a,ctx)
 if(view)return <Dialog title={title} close={close} drawer><div className="act-detail">{view}</div></Dialog>
 return <Editor key={id} ctx={ctx} action={action} a={modal.a} close={close}/>
}

// Las operaciones mutantes solo modifican datos de muestra durante esta sesión.
function Editor({action,a,ctx,close}){
 const {r,list,stockList,notify,guard,count,setCount,setAdjusted}=ctx
 const {id:t,title,kind,surface,editing}=action
 const page=surface==='page',work=kind==='work',state=t==='changeState',payment=t==='pay'||t==='collect'
 const options={
  role:Object.values(roles),customer:a?.request?[a.request.w.client]:unique(list.map(w=>w.client)),
  service:services,supervisor:['Ana Silva','Pablo León'],tech:['Camila Soto','Nicolás Díaz','Tomás Ruiz'],
  movement:['Merma','Devolución a proveedor','Uso interno','Ajuste de inventario'],
  item:stockList.map(x=>x[1]),'activeWork':list.filter(active).map(w=>w.name),
  resolution:['Aprobar','Rechazar'],'method':['Transferencia','Efectivo','Otro'],
  'approvedQuote':['P-112 | Exportadora Andina'],'recordState':['Activo','Inactivo'],
  'nextState':state?transitions(a.status,r):[],
  department:['Comercial','Proyectos','Finanzas','Otro'],entity:unique([...list.map(w=>w.client),'Frío Sur','Repuestos Ñuble']),
  category:kind==='item'?unique(stock.map(x=>x[2])):null
 }
 const [values,setValues]=useState(()=>{
  const selected=Array.isArray(a)?a:[]
  const initial={
   'leadTime':7,'counted':count.qty??'','date':'2026-12-13',
   'creditDays':30,'nextState':options['nextState'][0],
   'activeWork':a?.name,'recordState':'Activo',service:a?.type,
   'workName':a?.name,'site':a?.city,supervisor:a?.supervisor,tech:a?.tech,
   'budget':a?.budget,hours:a?.hours,
   start:a?.startDate===undefined?(a?.end&&a.end!=='—'?'2026-12-02':''):a.startDate,
   'end':a?.estimatedEndDate===undefined?(a?.end&&a.end!=='—'?'2026-12-'+a.end.slice(0,2):''):a.estimatedEndDate,
   'approvedQuote':a?.quote?options['approvedQuote'][0]:'',
   customer:a?.request?.w.client||(a?.quote?'Exportadora Andina':undefined)
  }
  if(editing){
   if(kind==='item')Object.assign(initial,{name:selected[1],'sku':selected[0],category:selected[2],shelf:selected[3],unit:selected[7],'minimum':selected[6]})
   if(kind==='user')Object.assign(initial,{name:selected[0],role:selected[1]})
   if(kind==='category')initial.categoryName=a
   if(kind==='quote')Object.assign(initial,{customer:selected[1],'net':numeric(selected[2]),'margin':numeric(selected[3])})
   if(['customer','vendor'].includes(kind))Object.assign(initial,{'company':selected[0],'taxId':selected[1],city:selected[2]})
   if(kind==='contact')Object.assign(initial,{name:selected[0],entity:selected[1],department:selected[2]==='Ventas'?'Comercial':selected[2]})
  }
  if(kind==='quote'&&a?.request){initial['net']=150000;initial['margin']=20}
  return initial
 })
 const [seen,mark]=useState({}),[review,preview]=useState(surface==='modal')
 const prefix=React.useId(),form=useRef(),summary=useRef(),committed=useRef(false)
 const [attempts,retry]=useState(0),wasReview=useRef(false)
 useEffect(()=>{
   if(review)summary.current?.focus()
   else if(wasReview.current)form.current?.querySelector('input,select,textarea')?.focus()
   wasReview.current=review
 },[review])
 useEffect(()=>{
   if(attempts>0)form.current?.querySelector('[aria-invalid="true"]')?.focus()
 },[attempts])
 const sections=sectionsFor(action,r,values)
 const names=sections.flatMap(g=>g.slice(1)),article=stockList.find(x=>x[1]===values.item)
 const available=article?Number((article[4]-article[5]).toFixed(2)):null
 const expected=count.expected??4,act=count.id??'IF-012'
 const required=f=>isRequired(f,editing)
 const blocked=state&&values['nextState']==='Finalizada'&&(!a.tech||!(a.hours>0)||!a.signed||!a.hasCosts)?
  'Para finalizar se requieren técnico, horas de trabajo, costos imputados y hoja firmada. Consulta los pendientes de la ficha.':
  state&&values['nextState']==='Cancelada'&&a.hasDispatches?'Resuelve los materiales despachados mediante devolución o merma justificada antes de cancelar.':
  t==='approveAdjustment'&&stockList[0][4]!==expected?'El saldo cambió desde la captura. Solicita un nuevo conteo.':
  t==='closeCount'&&count.qty==null?'Registra al menos un artículo antes de cerrar.':''
 function error(f){
  const value=String(values[f]??'').trim()
  if(!value)return required(f)?'Este campo es obligatorio.':''
  if(fields[f].type==='rut'&&!rutOK(value))return 'Revisa el RUT y su dígito verificador.'
  if(fields[f].type==='email'&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value))return 'Ingresa una dirección de correo válida.'
  if(f==='end'&&values.start&&value<values.start)return 'La fecha debe ser igual o posterior al inicio.'
  if(f==='approvedQuote'&&values.customer!=='Exportadora Andina')return 'Selecciona un presupuesto del mismo cliente.'
  if(f==='workCode'&&(!/^[a-zA-Z0-9_-]{1,30}$/.test(value)||value.toUpperCase()==='OB-2026-'))return 'Usa letras, números o guiones, hasta 30 caracteres.'
  if(f==='workCode'&&list.some(w=>code(w)===value.toUpperCase()||w.id===value))return 'El código ya corresponde a otra obra.'
  if(f==='taxId'&&!editing&&((kind==='customer'?['760000019','760000027']:['760000035','760000043']).includes(cleanRut(value))))return 'Ya existe un registro con este RUT.'
  if(f==='sku'&&stockList.some(x=>x[0]===value.toUpperCase()&&(!editing||x[0]!==a[0])))return 'Este código ya está registrado.'
  if(fields[f].type==='number'){
   const n=Number(value),adjust=values.movement==='Ajuste de inventario'&&f==='quantity'
   if(!Number.isFinite(n)||Math.abs(n*100-Math.round(n*100))>.00001)return 'Usa un número con hasta dos decimales.'
   if((n<0&&!adjust)||n===0&&['quantity','amount'].includes(f))return adjust?'El ajuste debe ser distinto de cero.':(['quantity','amount'].includes(f)?'Indica una cantidad positiva.':'Ingresa cero o un número positivo.')
   if(f==='amount'&&n>a[3]-a[4])return 'El importe supera el saldo pendiente.'
   if(f==='quantity'&&article&&(adjust?-n:n)>available)return 'La cantidad supera el stock disponible.'
   if(f==='margin'&&n>fields[f].max)return 'El margen no puede superar el 100 %.'
   if(fields[f].integer&&(!Number.isInteger(n)||n>fields[f].max))return 'Indica días completos dentro del rango permitido.'
  }
  return ''
 }
 const danger=values['recordState']==='Inactivo'||values.resolution==='Rechazar'||values['nextState']==='Cancelada'||['approveAdjustment','requestReversal','resolveReversal','closeCount'].includes(t)
 const critical=danger||payment||state||['issueQuote','resolveQuote','dispatch','special','sendSummary'].includes(t)
 const finalLabel=state?({Finalizada:'Finalizar obra',Cancelada:'Cancelar obra',Suspendida:'Suspender obra','En proceso':'Reactivar obra'})[values['nextState']]:
  values['recordState']==='Inactivo'?'Inactivar registro':values.resolution||({'issueQuote':'Emitir presupuesto','openCount':'Abrir conteo','registerCount':'Guardar conteo','create.quote':'Guardar borrador'})[t]||(critical?title:'Guardar cambios')
 function submit(event){
  event.preventDefault()
  if(blocked||committed.current)return
  const first=names.find(error)
  if(first){
   mark(Object.fromEntries(names.map(f=>[f,true])))
   retry(n=>n+1)
   return
  }
  if(critical&&!review){preview(true);return}
  committed.current=true
  guard(false)
  let saved=false
  const v=values
  if(work||state){
   const status=v['nextState']
   const turn={status,history:[...(a?.history||[]),['13 dic',person[r],status,v['changeReason']]]}
   const w=state?turn:{
    name:v['workName'],city:v.site,type:v.service,tech:v.tech||'',
    supervisor:r==='S'?person.S:v.supervisor,budget:v['budget']==null||v['budget']===''?null:Number(v['budget']),
    ...(editing?{hours:Number(v.hours),startDate:v.start||null,estimatedEndDate:v['end']||null,end:shortDate(v['end'])}:{
      id:v.workCode.trim().toUpperCase().replace(/^OB-2026-/,''),client:v.customer,status:'En proceso',hours:0,hasCosts:false,hasDispatches:false,cost:0,signed:false,materialValue:0,end:'—',createdAt:'2026-12-13',startDate:null,estimatedEndDate:null
    })
   }
   ctx.setWorks(prev=>editing||state?prev.map(x=>x.id===a.id?{...x,...w}:x):[w,...prev])
   saved=true
   if(!editing&&!state)ctx.go('obras')
  }
  if(kind==='quote'&&!editing){
   const folio=a?.request?'P-'+a.request.id:'P-'+(115+ctx.quotes.length)
   ctx.setQuotes(prev=>[...prev,{...(a?.request||{id:folio,w:{client:v.customer}}),folio,net:Number(v['net']),margin:Number(v['margin'])}])
   if(a?.request)ctx.go('presupuestos')
   saved=true
  }
  if(kind==='quote'&&editing&&ctx.quotes.some(x=>x.folio===a[0])){
   ctx.setQuotes(prev=>prev.map(x=>x.folio===a[0]?{...x,w:{...x.w,client:v.customer},net:Number(v['net']),margin:Number(v['margin'])}:x))
   saved=true
  }
  if(t==='registerCount'){setCount({...count,expected:count.qty==null?ctx.stockList[0][4]:expected,qty:Number(v['counted'])});saved=true}
  if(t==='closeCount'){setCount({...count,closed:true});saved=true}
  if(t==='openCount'){setCount({qty:null,expected:stockList[0][4],closed:false});setAdjusted(false);saved=true}
  if(t==='approveAdjustment'){setAdjusted(true);saved=true}
  notify(saved?'Actualizado en esta sesión de demostración.':'Simulación completada. No se modificaron registros.')
 }

 function control(f){
  const id=prefix+'-'+f,warn=seen[f]||attempts?error(f):''
  const help=f==='item'&&article?'Disponible | '+available+' '+article[7]:
    f==='quantity'&&values.movement==='Ajuste de inventario'?'Usa signo negativo para descontar.':
    f==='leadTime'?'Entre 0 y 365 días.':fields[f].type==='rut'?'Ej. 12.345.678-5':''
  const attrs={id,name:f,value:values[f]??'',required:required(f),
   'aria-invalid':!!warn,'aria-describedby':warn||help?id+'-feedback':undefined,
   onBlur:()=>mark(s=>({...s,[f]:true})),
   onChange:e=>{
    const next=e.target.value
    setValues(s=>({...s,[f]:next}));guard(true)
    if(f==='start'&&values['end'])mark(s=>({...s,'end':true}))
    if(options[f])mark(s=>({...s,[f]:true}))
   }
  }
  const type=fields[f].type==='rut'?'text':fields[f].type
  return <div key={id} className={'field act-field'+(fields[f].wide?' act-wide':'')}>
    <label htmlFor={id}>{fields[f].label}{!attrs.required&&<span> (opcional)</span>}</label>
    {type==='select'?<select {...attrs}><option value="">{f==='tech'?'Sin asignar':f==='approvedQuote'?'Sin vincular':'Selecciona una opción'}</option>
      {options[f].map(x=><option key={x}>{x}</option>)}</select>:
     type==='textarea'?<textarea {...attrs} maxLength={500} rows={3}/>:<input {...attrs} type={type} autoComplete={type==='password'?'new-password':'off'} step={type==='number'?(fields[f].integer?1:'any'):undefined} inputMode={type==='number'?(fields[f].integer?'numeric':'decimal'):undefined}/>}
    {(warn||help)&&<small id={id+'-feedback'} role={warn?'alert':undefined}><Meta>{warn||help}</Meta></small>}
  </div>
 }
 const ref=['requestReversal','resolveReversal'].includes(t)?a:['resolveQuote','issueQuote'].includes(t)?a[0]+' | '+a[1]:null
 const stockAct=['registerCount','closeCount','approveAdjustment'].includes(t)
 const invalid=attempts?names.filter(error):[]
 const formBody=<form noValidate onSubmit={submit} ref={form} className={'act-form '+(page?'act-large':'act-small')}>
  {!review&&invalid.length>0&&<div role="alert"><Notice tone="red">
    <strong>{invalid.length===1?'Revisa un campo':`Revisa ${invalid.length} campos`}</strong>
    <div>Antes de guardar, corrige los datos marcados.</div>
    <B kind="link" onClick={()=>form.current?.elements.namedItem(invalid[0])?.focus()}>Ir a {fields[invalid[0]].label.toLocaleLowerCase('es-CL')}</B>
  </Notice></div>}
  {a?.request&&<Notice>{a.request.id} | {a.request.details}</Notice>}
  {ref&&<h3>{ref}</h3>}
  {payment&&<Notice>{a[0]} | Saldo {money(a[3]-a[4])}. El pago confirmado no puede eliminarse.</Notice>}
  {stockAct&&<div className="act-case"><strong>{act} | {stockList[0][1]}</strong>
    <p>Esperado {expected} un{count.qty!=null?' | Contado '+count.qty+' un | Diferencia '+Number((count.qty-expected).toFixed(2))+' un':''}</p></div>}
  {state&&<h3>{a.name} | {a.status}</h3>}
  {tips[t]&&<Notice tone={danger?'amber':'blue'}>{tips[t]}</Notice>}
  {review?<section className="act-confirm" ref={summary} aria-label="Revisa antes de confirmar" tabIndex="-1">
    <h3>Revisa antes de confirmar</h3>
    {names.length>0&&<Detail items={names.filter(f=>values[f]!=null&&values[f]!=='').map(f=>[fields[f].label,fields[f].type==='password'?'••••••':f==='amount'?money(Number(values[f])):values[f]])}/>}
    {values['recordState']==='Inactivo'&&<Notice tone="amber">El registro se inactivará y conservará su historial.</Notice>}
    <p>Modo demostración | No se enviará información al servidor.</p>
  </section>:sections.map(([title,...fields],i)=><section key={title} className="act-section">
    {page&&<div className="act-part"><span>{String(i+1).padStart(2,'0')}</span><h2>{title}</h2></div>}
    <div className="act-fields">{fields.map(control)}</div>
  </section>)}
  {blocked&&<div id={prefix+'-blocked'}><Notice tone="amber">{blocked}</Notice></div>}
  <div className="act-actions">
   <B kind="plain" onClick={()=>review&&names.length?preview(false):close()}>{review&&names.length?'Corregir datos':'Volver'}</B>
   <B type="submit" disabled={!!blocked} aria-describedby={blocked?prefix+'-blocked':undefined} kind={danger&&review?'danger':'primary'}>
    {critical&&!review?'Revisar y confirmar':finalLabel}
   </B>
  </div>
 </form>
 if(!page)return <Dialog drawer={surface==='drawer'} title={title} close={close}>{formBody}</Dialog>
 return <div className="actions-page">
  <B kind="link" i="arrow-left" onClick={close}>Volver</B>
  <Head title={title} sub="Usa datos de prueba. Los campos opcionales están indicados."/>
  {formBody}
 </div>
}
