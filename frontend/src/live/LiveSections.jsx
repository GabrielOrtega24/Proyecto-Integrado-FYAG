import { useEffect, useRef, useState } from "react";
import { B, Badge, Data, Detail, Dialog, Empty, Head, Notice, Panel, Tabs } from "../ui/base";
import { money } from "../domain/model.mjs";
import { resources, permitted } from "../features/maestros/contracts.mjs";
import { api, request } from "./services/api";

const write=(path,data={},method="POST")=>request(path,{method,body:JSON.stringify(data)});
const errorText=e=>e?.message||"No se pudo completar la operación.";
const date=value=>value?new Date(value).toLocaleString("es-CL"):"—";
export async function listRows(path,paginate=false) {
 const rows=[];
 let next=path;
 const seen=new Set();
 const initial=new URL("/api/v1"+path,location.origin).pathname;
 while(next){
  if(seen.has(next))throw new Error("La API devolvió una página repetida.");
  seen.add(next);
  const data=await request(next);
  if(Array.isArray(data))return rows.concat(data);
  if(!Array.isArray(data?.results))throw new Error("La API no devolvió una lista de registros.");
  rows.push(...data.results);
  if(!paginate||!data.next)break;
  const url=new URL(data.next,location.origin);
  if(url.pathname!==initial)throw new Error("La siguiente página no corresponde a este recurso.");
  next=url.pathname.slice(7)+url.search;
 }
 return rows;
}

export function createMasterService(role){
 function check(kind,access){
  if(kind==="roles"&&role==="A"&&access==="read")return;
  if(!permitted(kind,role,access))throw new Error("Tu perfil no tiene permiso para esta operación.");
 }
 function base(kind){return kind==="roles"?"/auth/roles/":"/"+resources[kind].path;}
 async function detail(kind,id){
  check(kind,"read");
  if(!/^\d+$/.test(String(id)))throw new Error("Ingresa un ID numérico.");
  return request(base(kind)+id+"/");
 }
 return {
  list:async kind=>{check(kind,"read");return listRows(base(kind),true);},
  detail,
  save:async (kind,id,data)=>{
   check(kind,"write");
   if(id!=null&&!/^\d+$/.test(String(id)))throw new Error("Identificador inválido.");
   const result=await write(id==null?base(kind):base(kind)+id+"/",data,id==null?"POST":"PATCH");
   const recordId=id??result[resources[kind].id];
   return {...result,[resources[kind].id]:recordId};
  }
 };
}

function useLoad(loader,key) {
 const [result,set]=useState({key:null,pending:true,data:null,error:""});
 useEffect(()=>{
  let current=true;
  set({key,pending:true,data:null,error:""});
  Promise.resolve().then(loader).then(data=>{if(current)set({key,pending:false,data,error:""});})
    .catch(error=>{if(current)set({key,pending:false,data:null,error:errorText(error)});});
  return ()=>{current=false;};
 },[key]);
 return result.key===key?result:{pending:true,data:null,error:""};
}

function Load({result,children}){
 if(result.pending)return <p role="status">Cargando datos de Django.</p>;
 if(result.error)return <div role="alert"><Notice tone="red">{result.error}</Notice></div>;
 return children(result.data);
}

function Table({title,columns,rows,action}){
 return <Panel>{rows.length?<Data caption={title} heads={columns.map(([label])=>label).concat(action?["Acciones"]:[])}
  rows={rows.map(row=>columns.map(([,value])=>typeof value==="function"?value(row):(row[value]??"—")).concat(action?[action(row)]:[]))}/>:<Empty title="Sin registros"/>}</Panel>;
}

export function Mutation({title,fields,save,close,done}){
 const [busy,setBusy]=useState(false),[error,setError]=useState("");
 const lock=useRef(false);
 async function submit(event){
  event.preventDefault();
  if(lock.current)return;
  lock.current=true;setBusy(true);setError("");
  const values=Object.fromEntries(new FormData(event.currentTarget));
  try{await save(values);done();}
  catch(e){setError(errorText(e));}finally{lock.current=false;setBusy(false);}
 }
 return <Dialog title={title} close={()=>{if(!busy)close();}} drawer>
  <form className="grid gap-3" onSubmit={submit}>
   {fields.map(([name,label,type="text",options,defaultValue="",rules={}])=><label key={name} className="field">{label}
    {type==="select"?<select name={name} defaultValue={defaultValue} required={rules.required??true}><option value="">{rules.placeholder??"Selecciona"}</option>
      {options.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select>:
    type==="textarea"?<textarea name={name} defaultValue={defaultValue} rows={4} required {...rules}/>:
    <input name={name} type={type} defaultValue={defaultValue} required={name!=="observaciones"&&name!=="comprobante_ref"} step={type==="number"?"0.01":undefined} {...rules}/>}
   </label>)}
   {error&&<p role="alert">{error}</p>}
   <B kind="primary" type="submit" disabled={busy}>{busy?"Guardando…":"Confirmar"}</B>
  </form>
 </Dialog>;
}

export function LiveSections(props){
 const Component={presupuestos:Budgets,finanzas:Finance,cuadraturas:Counts,reportes:Reports,hojas:Sheets,bitacora:Audit,incidencias:Discrepancies,solicitudes:Requirements}[props.page];
 return Component?<Component key={props.page} {...props}/>:<Empty title="Vista no disponible"/>;
}

function Finance({r,sub}){
 const [tab,setTab]=useState(sub==="pagar"?"Por pagar":"Por cobrar");
 const [pick,setPick]=useState(null),[rev,update]=useState(0);
 const payable=tab==="Por pagar";
 const path="/finanzas/cuentas-"+(payable?"por-pagar/":"por-cobrar/");
 const result=useLoad(()=>listRows(path,true),path+rev);
 const id=()=>crypto.randomUUID();
 return <><Head title="Finanzas" sub="Cuentas registradas en Django"/><Tabs current={tab} values={["Por cobrar","Por pagar"]} onPick={setTab}/>
 <Load result={result}>{rows=><Table title={tab} rows={rows} columns={[
   ["Referencia",payable?"folio_documento":"codigo_obra"],[payable?"Proveedor":"Cliente",payable?"proveedor":"cliente"],
   ["Total",x=>money(payable?x.monto_total:x.monto_a_cobrar)],["Saldo",x=>money(x.saldo_pendiente)]
 ]} action={r==="C"?null:row=>Number(row.saldo_pendiente)>0?<B onClick={()=>setPick({id:payable?row.id_documento_compra:row.id_obra,path,key:id(),payable})}>{payable?"Registrar pago":"Registrar cobro"}</B>:"—"}/>}</Load>
 {pick&&<Mutation title={pick.payable?"Registrar pago":"Registrar cobro"} fields={[["monto_pagado","Monto","number"],["medio_pago","Medio de pago"],["comprobante_ref","Comprobante (opcional)"],["observaciones","Observaciones (opcional)"]]}
  save={v=>write(pick.path+pick.id+"/pagos/",{...v,idempotency_key:pick.key})} close={()=>setPick(null)} done={()=>{setPick(null);update(n=>n+1);}}/>}</>;
}

function Budgets({r}){
 const [rev,update]=useState(0),[action,setAction]=useState(null);
 const canWrite=["A","F"].includes(r);
 const result=useLoad(()=>listRows("/presupuestos/",true),rev);
 const customers=useLoad(()=>canWrite?listRows("/maestros/clientes/",true):[],r);
 const done=()=>{setAction(null);update(n=>n+1);};
 return <><Head title="Presupuestos">{canWrite&&<B kind="primary" disabled={!customers.data} onClick={()=>setAction({type:"new"})}>Nuevo presupuesto</B>}</Head>
 <Load result={result}>{rows=><Table title="Presupuestos" rows={rows} columns={[
  ["Folio","codigo_presupuesto"],["Cliente","cliente_razon_social"],["Neto",x=>money(x.monto_estimado_neto)],["Estado","estado"]
 ]} action={x=><div className="flex gap-2 flex-wrap">
  {canWrite&&x.estado==="BORRADOR"&&<><B onClick={()=>setAction({type:"edit",row:x})}>Editar</B><B onClick={()=>setAction({type:"emit",row:x})}>Emitir</B></>}
  {r==="A"&&x.estado==="PENDIENTE"&&<B onClick={()=>setAction({type:"resolve",row:x})}>Resolver</B>}
 </div>}/>}</Load>
 {action&&<Mutation title={{new:"Nuevo presupuesto",edit:"Editar presupuesto",emit:"Emitir presupuesto",resolve:"Resolver presupuesto"}[action.type]}
  fields={action.type==="emit"?[]:action.type==="resolve"?[["estado","Decisión","select",[["APROBADO","Aprobar"],["RECHAZADO","Rechazar"]]],["motivo","Motivo"]]:[
   ["cliente","Cliente","select",(customers.data??[]).map(x=>[x.id_cliente,x.razon_social]),action.row?.cliente_id],
   ["monto_estimado_neto","Monto neto","number",null,action.row?.monto_estimado_neto],
   ["margen_esperado_pct","Margen esperado (%)","number",null,action.row?.margen_esperado_pct],
   ["observaciones","Observaciones (opcional)","text",null,action.row?.observaciones]
  ]}
  save={v=>write(action.type==="new"?"/presupuestos/":"/presupuestos/"+action.row.id_presupuesto+"/"+({emit:"emit/",resolve:"resolve/"}[action.type]??""),v,action.type==="edit"?"PATCH":"POST")}
  close={()=>setAction(null)} done={done}/>}</>;
}

function Counts({r,items}){
 const [selected,select]=useState(null),[action,setAction]=useState(null),[rev,update]=useState(0);
 const base="/inventory/physical-counts/";
 const results=useLoad(()=>listRows(base,true),rev);
 const detail=useLoad(()=>selected?request(base+selected+"/"):null,JSON.stringify([selected,rev]));
 const done=()=>{setAction(null);update(n=>n+1);};
 const d=detail.data;
 const closed=d?.estado==="FINALIZADO";
 return <><Head title="Cuadraturas">{r==="B"&&<B kind="primary" onClick={()=>setAction({type:"open"})}>Abrir conteo</B>}</Head>
 <Load result={results}>{rows=><Table title="Conteos" rows={rows} columns={[["Conteo","id_inventario"],["Apertura",x=>date(x.fecha_apertura)],["Estado","estado"]]}
  action={x=><B kind="link" onClick={()=>select(x.id_inventario)}>Consultar</B>}/>}</Load>
 {selected&&<Dialog drawer title={"Conteo "+selected} close={()=>select(null)}>
  <Load result={detail}>{row=><><Badge>{row.estado}</Badge><Table title="Detalle del conteo" rows={row.detalles??[]} columns={[
  ["Artículo","nombre_articulo"],["Esperado","stock_sistema_esperado"],["Físico","stock_fisico_contado"],["Diferencia","diferencia_merma"]]}
  action={r==="A"&&closed?x=>!x.ajuste_aplicado&&Number(x.diferencia_merma)!==0?<B onClick={()=>setAction({type:"adjust",article:x.id_articulo})}>Aprobar ajuste</B>:"—":null}/>
  {r==="B"&&!closed&&<div className="flex gap-2"><B onClick={()=>setAction({type:"count"})}>Registrar conteo</B><B onClick={()=>setAction({type:"close"})}>Cerrar conteo</B></div>}</>}</Load>
 </Dialog>}
 {action&&<Mutation title={{open:"Abrir conteo",count:"Registrar conteo",close:"Cerrar conteo",adjust:"Aprobar ajuste"}[action.type]} close={()=>setAction(null)} done={done}
  fields={action.type==="open"?[["observaciones","Observaciones (opcional)"]]:action.type==="count"?[
   ["article","Artículo","select",items.map(x=>[x.id,x.sku+" | "+x.name])],["stock_fisico_contado","Cantidad contada","number"]]:action.type==="adjust"?[["motivo","Motivo"]]:[]}
  save={async v=>{
   if(action.type==="open"){const created=await write(base,{observaciones_auditoria:v.observaciones});select(created.id_inventario);return;}
   const head=base+selected+"/";
   if(action.type==="close")return write(head+"close/");
   if(action.type==="adjust")return write(head+"items/"+action.article+"/adjust/",v);
   return write(head+"items/"+v.article+"/",{stock_fisico_contado:v.stock_fisico_contado},"PUT");
  }}/>}</>;
}

function Reports(){
 const [select,set]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const options=[["operativo","Operativo"],["financiero","Financiero"],["mermas","Mermas"],["cuadraturas","Cuadraturas"],["rentabilidad","Rentabilidad"]];
 async function download(e){e.preventDefault();if(busy)return;setBusy(true);setError("");const {format,...filters}=Object.fromEntries(new FormData(e.currentTarget));
  try{await api.downloadReport(select,format,filters);}catch(e){setError(errorText(e));}finally{setBusy(false);}}
 return <><Head title="Reportes" sub="Informes generados por Django"/><div className="fy-reports">{options.map(([k,label])=>
  <Panel key={k} className="fy-report"><h2>{label}</h2><B i="file-search" onClick={()=>{set(k);setError("");}}>Preparar reporte</B></Panel>)}</div>
 {select&&<Dialog title="Descargar reporte" close={()=>{if(!busy)set(null);}}><form onSubmit={download} className="grid gap-3">
  <label className="field">Formato<select name="format"><option value="xlsx">Excel</option><option value="pdf">PDF</option></select></label>
  <label className="field">Desde<input name="desde" type="date"/></label><label className="field">Hasta<input name="hasta" type="date"/></label>
  {error&&<p role="alert">{error}</p>}<B type="submit" kind="primary" disabled={busy}>Descargar</B>
 </form></Dialog>}</>;
}

function Sheets(){
 const result=useLoad(()=>listRows("/field/sheets/",true),0);
 const [selected,setSelected]=useState(null),[error,setError]=useState("");
 const detail=useLoad(()=>selected==null?null:request("/field/sheets/"+selected+"/"),selected);
 return <><Head title="Hojas de servicio"/><Load result={result}>{rows=><Table title="Hojas de servicio" rows={rows}
  columns={[["Folio","id_hoja_servicio"],["Obra",x=>x.obra_codigo??x.id_obra],["Técnico","tecnico_nombre"],["Horas","horas_hombre_registradas"]]}
  action={x=><B onClick={()=>{setError("");setSelected(x.id_hoja_servicio);}}>Consultar</B>}/>}</Load>
 {selected!=null&&<Dialog drawer title={"Hoja "+selected} close={()=>setSelected(null)}>
  <Load result={detail}>{row=>{
   const firmada=(row.evidencias??[]).some(item=>item.tipo_evidencia==="FIRMA_PNG");
   return <><Detail items={Object.entries(row).filter(([,v])=>v==null||typeof v!=="object").map(([k,v])=>[k.replaceAll("_"," "),v])}/>
    {firmada
     ?<B onClick={()=>api.downloadFieldReceipt(selected).catch(e=>setError(errorText(e)))}>Descargar comprobante</B>
     :<p className="detail-note">La hoja aún no tiene firma del cliente; el comprobante se habilita cuando el cliente firme.</p>}</>;
  }}</Load>
  {error&&<p role="alert">{error}</p>}
 </Dialog>}</>;
}
function Audit(){
 const [page,setPage]=useState(1);
 const result=useLoad(()=>request("/auditoria/bitacora/?page="+page),page);
 return <><Head title="Bitácora" sub="Registro de auditoría de Django"/><Load result={result}>{data=>{
  const rows=Array.isArray(data)?data:data.results??[];
  return <><Table title="Bitácora" rows={rows} columns={[["Fecha",x=>date(x.fecha_hora)],["Usuario",x=>x.usuario_nombre??x.usuario],["Acción","accion"],["Entidad","entidad_afectada"],["Motivo","motivo"]]}/>
    <B disabled={page===1} onClick={()=>setPage(page-1)}>Anterior</B> <B disabled={!data.next} onClick={()=>setPage(page+1)}>Siguiente</B></>;
 }}</Load></>;
}
const discrepancyStates = [["PENDIENTE","Pendientes"],["REGULARIZADA","Regularizadas"],["RECHAZADA","Rechazadas"],["TODAS","Todas"]];
const discrepancyLabels = {PENDIENTE:"Pendiente",REGULARIZADA:"Regularizada",RECHAZADA:"Rechazada"};
const requirementStates = {PENDIENTE:"Pendiente",COTIZADO:"Cotizado",RECHAZADO:"Rechazado"};

function Discrepancies({r,refresh}){
 const base="/field/discrepancies/";
 const [filter,setFilter]=useState("PENDIENTE"),[action,setAction]=useState(null),[rev,update]=useState(0);
 const result=useLoad(()=>listRows(base+"?estado="+filter,true),filter+rev);
 const canResolve=["A","B"].includes(r);
 return <><Head title="Discrepancias de stock"/>
  <div className="toolbar"><label className="field">Estado <select value={filter} onChange={e=>setFilter(e.target.value)}>
   {discrepancyStates.map(([value,label])=><option key={value} value={value}>{label}</option>)}
  </select></label></div>
  <Load result={result}>{rows=><Table title="Discrepancias" rows={rows} columns={[
   ["Obra","obra_codigo"],["Artículo","articulo_nombre"],["Cantidad","cantidad_utilizada"],
   ["Estado",row=>discrepancyLabels[row.estado_discrepancia]??row.estado_discrepancia],
   ["Detalle",row=>row.motivo_resolucion??row.observacion_discrepancia],["Movimiento","id_movimiento_resolucion"]
  ]} action={canResolve?row=>row.estado_discrepancia==="PENDIENTE"?<B onClick={()=>setAction(row)}>Resolver</B>:"—":null}/>}</Load>
  {action&&<Mutation title={"Resolver discrepancia de "+action.articulo_nombre}
   fields={[["accion","Decisión","select",[["REGISTRAR_CONSUMO","Registrar consumo"],["RECHAZAR","Rechazar"]]],["motivo","Motivo","textarea",null,"",{minLength:5,maxLength:200}]]}
   save={values=>write(base+action.id_consumo+"/resolve/",values)} close={()=>setAction(null)}
   done={()=>{setAction(null);update(n=>n+1);refresh();}}/>}
 </>;
}

function Requirements({r,works,go}){
 const base="/field/requirements/";
 const [form,setForm]=useState(null),[selected,setSelected]=useState(null),[rev,update]=useState(0);
 const canCreate=["A","S","T"].includes(r);
 const canQuote=["A","F"].includes(r);
 const result=useLoad(()=>listRows(base,true),rev);
 const clients=useLoad(()=>r==="A"?api.getWorkOptions().then(options=>options.clients):[],r);
 const linkedWorks=works.filter(work=>work.clientId);
 const done=()=>{setForm(null);setSelected(null);update(n=>n+1);};
 const workOptions=linkedWorks.map(work=>["obra:"+work.id,work.code+" | "+work.name+" | "+work.client]);
 const customerOptions=(clients.data??[]).map(client=>["cliente:"+client.id,client.name+" | Sin obra"]);
 const origins=[...workOptions,...customerOptions];
 return <><Head title="Requerimientos">
   {canCreate&&<B kind="primary" i="plus" disabled={!origins.length} onClick={()=>setForm({type:"new"})}>Nuevo requerimiento</B>}
  </Head>
  {canCreate&&!origins.length&&!clients.pending&&<Notice>{clients.error||"Necesitas una obra disponible para levantar un requerimiento."}</Notice>}
  <Load result={result}>{rows=><Table title="Requerimientos" rows={rows} columns={[
   ["Requerimiento","titulo"],["Cliente","cliente_nombre"],["Obra","obra_codigo"],["Prioridad","prioridad"],
   ["Estado",row=>requirementStates[row.estado]??row.estado],["Presupuesto","presupuesto_codigo"]
  ]} action={row=><B kind="link" onClick={()=>setSelected(row)}>Consultar</B>}/>}</Load>
  {selected&&!form&&<Dialog drawer title={selected.titulo} close={()=>setSelected(null)}>
   <Detail items={[
    ["Cliente",selected.cliente_nombre],["Obra",selected.obra_codigo],["Solicitante",selected.solicitante_nombre],
    ["Estado",requirementStates[selected.estado]],["Descripción",selected.descripcion],["Presupuesto",selected.presupuesto_codigo],
    ["Resolución",selected.motivo_resolucion]
   ]}/>
   {canQuote&&selected.estado==="PENDIENTE"&&<div className="flex gap-2">
    <B kind="primary" onClick={()=>setForm({type:"quote",row:selected})}>Preparar cotización</B>
    <B onClick={()=>setForm({type:"reject",row:selected})}>Rechazar</B>
   </div>}
   {canQuote&&selected.presupuesto_id&&<B onClick={()=>go("presupuestos")}>Ir a Presupuestos</B>}
  </Dialog>}
  {form?.type==="new"&&<Mutation title="Nuevo requerimiento" close={()=>setForm(null)} done={done} fields={[
   ["origen",r==="A"?"Obra o cliente":"Obra","select",origins],
   ["titulo","Título","text",null,"",{minLength:5,maxLength:120}],
   ["descripcion","Descripción","textarea",null,"",{minLength:10}],
   ["prioridad","Prioridad","select",[["BAJA","Baja"],["MEDIA","Media"],["ALTA","Alta"]],"MEDIA"]
  ]} save={({origen,...values})=>{
   const [kind,id]=origen.split(":");
   const work=linkedWorks.find(entry=>entry.id===id);
   return write(base,kind==="obra"?{...values,obra:Number(id),cliente:work.clientId}:{...values,cliente:Number(id)});
  }}/>}
  {form?.type==="quote"&&<Mutation title="Preparar cotización" close={()=>setForm(null)} done={done} fields={[
   ["monto_estimado_neto","Monto neto","number",null,form.row.monto_estimado??"",{min:0}],
   ["margen_esperado_pct","Margen esperado (%)","number",null,"0",{min:0,max:100}],
   ["observaciones","Observaciones (opcional)","textarea",null,"",{required:false}]
  ]} save={values=>write(base+form.row.id+"/quote/",values)}/>}
  {form?.type==="reject"&&<Mutation title="Rechazar requerimiento" close={()=>setForm(null)} done={done}
   fields={[["motivo","Motivo","textarea",null,"",{minLength:5,maxLength:200}]]}
   save={values=>write(base+form.row.id+"/reject/",values)}/>}
 </>;
}
