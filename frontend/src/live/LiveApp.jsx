import { useEffect, useMemo, useState } from "react";
import { B, Badge, Data, Detail, Dialog, Empty, Head, Notice, Panel } from "../ui/base";
import { Frame, Roles, nameFor } from "../ui/Shell";
import { ViewScope, clearViews } from "../ui/ViewState";
import { Public } from "../features/Public";
import { Masters } from "../features/maestros/Masters";
import { Dashboard } from "../features/Works";
import { sections, money } from "../domain/model.mjs";
import { api, request } from "./services/api";
import { apiBaseUrl } from "./services/apiConfig";
import { loginWithRut, normalizeAuthUser } from "./services/auth";
import { clearTokens, closeSession, getAccessToken, getPrimaryAccessToken, setPresentationAccess } from "./services/authSession";
import { fieldOwner, readFieldCache, readFieldProfile, saveFieldCache, saveFieldProfile } from "./services/offlineReports";
import { validRut } from "../domain/rut.mjs";
import { normalizeRut } from './utils/rut';
import { createMasterService, LiveSections, Mutation } from "./LiveSections";
import PurchasesPage from "./PurchasesPage";
import CardexOperations from "./CardexOperations";
import FieldPage from "./FieldPage";
import WorkDetail from "./WorkDetail";
import "./live.css";
import "./components.css";

const access = {
 A: "resumen alertas obras hojas inventario cardex cuadraturas incidencias compras solicitudes presupuestos finanzas maestros reportes bitacora usuarios",
 F: "resumen alertas obras inventario compras solicitudes presupuestos finanzas maestros reportes",
 B: "obras inventario cardex cuadraturas incidencias compras",
 S: "obras hojas inventario incidencias solicitudes presupuestos",
 C: "obras hojas cardex incidencias presupuestos finanzas reportes bitacora",
 T: "terreno solicitudes cola"
};
const roles = {
 administrador_general:"A", administrativo_y_finanzas:"F", administrador_de_bodega:"B",
 supervisor_de_obras:"S", tecnico_de_terreno:"T", perfil_consulta:"C"
};
const start = {A:"resumen", F:"finanzas", B:"inventario", S:"obras", C:"bitacora", T:"terreno"};
const roleOf = user => user?.roles.map(role=>roles[role.normalize("NFD").replace(/\p{Diacritic}/gu,"").toLowerCase().replace(/[ -]+/g,"_")]).find(Boolean);
const initial = { items:[], works:[], field:[], catalog:[], movements:[], summary:null };
const stockLevels = {
 CRITICAL: { label: "Crítico", tone: "red", alertTone: "red" },
 LOW: { label: "Bajo", tone: "amber", alertTone: "amber" },
 OK: { label: "Normal", tone: "green" }
};
const message = error => error?.message || "No se pudo completar la operación.";

export default function LiveApp({Demo}) {
 const [demoRole,setDemoRole] = useState(null);
 const [path,setPath] = useState("home");
 const [user,setUser] = useState(null);
 const [restoring,setRestoring] = useState(Boolean(getAccessToken()));
 const [data,setData] = useState(initial);
 const [generation,reload] = useState(0);
 const [offline,setOffline] = useState(!navigator.onLine);
 const [failed,setFailed] = useState([]);
 const [loading,setLoading] = useState(false);
 const [dialog,show] = useState("");
 const [presentation,setPresentation] = useState(null);
 const [profileBusy,setProfileBusy] = useState(false);
 const [profileError,setProfileError] = useState("");
 const [reserveItem,setReserveItem] = useState(null);
 const [query,setQuery] = useState("");
 const [read,setRead] = useState([]);
 const [dirty,setDirty] = useState(false);
 const [page,sub=""] = path.split("/");
 const r = roleOf(user);
 const canOpen = dest => ["perfil","config","home","login"].includes(dest) || Boolean(access[r]?.split(" ").includes(dest));
 const refresh = () => reload(n=>n+1);
 const masterService = useMemo(()=>r?createMasterService(r):null,[r]);

 function accept(account) {
  const role = roleOf(account);
  if (!role) {clearTokens();throw new Error("El perfil no está habilitado en FYAG.");}
  if (role==="T") saveFieldProfile(account);
  setUser(account);setPath(start[role]);
 }
 useEffect(()=>{
  if (roleOf(user)!=="A") return;
  let active=true;
  void request("/auth/presentacion/").then(({roles})=>{
   if (active) setPresentation({admin:user,roles});
  }).catch(()=>{if(active)setPresentation(null);});
  return ()=>{active=false;};
 },[user]);

 function openProfiles(){
  if(dirty&&!window.confirm("Hay cambios sin guardar. ¿Quieres cambiar de perfil?"))return;
  setProfileError("");show("profiles");
 }

 async function switchProfile(role){
  setProfileBusy(true);setProfileError("");
  try {
   let account=presentation.admin;
   let access=null;
   if (role) {
    const response=await fetch(apiBaseUrl+"/auth/presentacion/",{
     method:"POST",
     headers:{"Content-Type":"application/json",Authorization:"Bearer "+getPrimaryAccessToken()},
     body:JSON.stringify({rol:role})
    });
    if(!response.ok)throw new Error(response.status===401
     ?"La sesión de Administración venció. Vuelve a tu perfil e intenta de nuevo."
     :"No se pudo abrir el perfil seleccionado.");
    const data=await response.json();
    account=normalizeAuthUser(data.usuario);
    access=data.access;
   }
   setPresentationAccess(access);
   clearViews();setData(initial);setFailed([]);setRead([]);setDirty(false);
   accept(account);
   show("");
  } catch(error){setProfileError(message(error));}
  finally{setProfileBusy(false);}
 }

 async function login(rut,password) {
  if (!validRut(rut)) throw new Error("Ingresa un RUT válido.");
  if (!password) throw new Error("Ingresa tu contraseña.");
  await loginWithRut(normalizeRut(rut),password).then(accept);
 }
 useEffect(()=>{
  if (!getAccessToken()) return;
  let active = true;
  const cached = readFieldProfile();
  const restore = () => { if (roleOf(cached)!=="T") return false;accept(cached);return true; };
  if (!navigator.onLine && restore()) {setRestoring(false);return;}
  api.getCurrentUser().then(profile=>{if(active)accept(normalizeAuthUser(profile));}).catch(error=>{
   if(active&&!(error instanceof TypeError&&restore()))clearTokens();
  }).finally(()=>{if(active)setRestoring(false);});
  return ()=>{active=false;};
 },[]);
 useEffect(()=>{
  const online=()=>{setOffline(false);refresh();};
  const disconnected=()=>setOffline(true);
  window.addEventListener("online",online);window.addEventListener("offline",disconnected);
  return ()=>{window.removeEventListener("online",online);window.removeEventListener("offline",disconnected);};
 },[]);
 useEffect(()=>{
  if (!r) return;
  let current=true;
  const cache = r==="T" ? readFieldCache(fieldOwner(user.id)) : null;
  if (r==="T" && !navigator.onLine) {
    setData({...initial,field:cache.works,catalog:cache.catalog});return;
  }
  const jobs = r==="T" ? {field:api.getFieldWorks(),catalog:api.getFieldCatalog()} : {
    ...(access[r].includes("obras") ? {works:api.getWorks()} : {}),
    ...(access[r].includes("inventario") ? {items:api.getInventory()} : {}),
    ...(access[r].includes("resumen") ? {summary:api.getDashboard()} : {}),
    ...(access[r].includes("cardex") ? {movements:api.getMovements()} : {})
  };
  setLoading(true);
  Promise.allSettled(Object.values(jobs)).then(results=>{
   if (!current) return;
   const next={...initial,...(cache?{field:cache.works,catalog:cache.catalog}:{})};
   const errors=[];
   Object.keys(jobs).forEach((key,i)=>{
    const item=results[i];
    if(item.status==="fulfilled")next[key]=item.value;
    else errors.push(message(item.reason));
   });
   if(r==="T")saveFieldCache(fieldOwner(user.id),{works:next.field,catalog:next.catalog});
   setData(next);setFailed([...new Set(errors)]);setLoading(false);
  });
  return ()=>{current=false;};
 },[r,user,generation]);
 function go(dest) {
  if (!canOpen(dest.split("/")[0]))return;
  if(dirty&&!window.confirm("Hay cambios sin guardar. ¿Quieres salir?"))return;
  setDirty(false);setPath(dest);show("");
 }
 function exit() {
  if(dirty&&!window.confirm("Hay cambios sin guardar. ¿Quieres cerrar sesión?"))return;
  setPresentationAccess(null);
  setPresentation(null);
  void closeSession().catch(()=>undefined);
  clearViews();setDirty(false);setUser(null);setData(initial);setFailed([]);setRead([]);setPath("login");show("");
 }
 function command() {setQuery("");show("search");}
 useEffect(()=>{
   const handler=event=>{
    if(r&&(event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="k"&&!document.querySelector("dialog[open]")){
      event.preventDefault();command();
    }
   };
   window.addEventListener("keydown",handler);return ()=>window.removeEventListener("keydown",handler);
 },[r]);
 if(restoring)return <main><Notice>Verificando sesión.</Notice></main>;
 if(!r && demoRole)return <Demo initialRole={demoRole} onExit={()=>{
   clearViews();setDemoRole(null);setPath("login");
 }}/>;
 if(!r)return <>
   <Public page={page==="login"?"login":"home"} go={setPath} login={login} live selectRoles={()=>show("demo")}/>
   {dialog==="demo"&&<Roles close={()=>show("")} choose={role=>{
     clearViews();show("");setDemoRole(role);
   }}/>}
 </>;
 const list=data.works.map(w=>({...w,cost:w.actualCost,tech:w.assignedTo}));
 const alerts=data.items.flatMap(item=>{
  const level=stockLevels[item.stockStatus];
  return level?.alertTone ? [[
   "package-x",level.alertTone,"Stock disponible "+level.label.toLowerCase(),
   item.sku+" | "+item.name,"inventario","Bodega",item.id
  ]] : [];
 });
 const notifications=alerts.map(([, ,title,detail,to,,id])=>({title,detail,to,id,date:"Inventario",read:read.includes(id)}));
 const admin=r==="A", confirmed=admin||r==="F", canCreateWork=admin||r==="S";
 const context={r,page,sub,list,go,user,canOpen,startPage:start[r],signOut:exit,selectRoles:presentation?.roles.length?openProfiles:undefined,command,offline,queue:[],documents:[],notifications,
    markRead:id=>setRead(previous=>[...new Set([...previous,id])]),alerts,summary:data.summary,canCreateWork,
    stockList:data.items.map(i=>[i.sku,i.name,i.category,i.location,i.stock,i.stockDisponible==null?null:i.stock-i.stockDisponible,i.minimumStock,i.unit]),
    movements:data.movements.map(i=>({...i,qty:i.direction==="Ingreso"?i.quantity:-i.quantity,folio:i.work??i.reference})),
    open:action=>{if(action==="Nueva obra"&&canCreateWork)show("new-work");},guard:setDirty,
    masterService,refreshCatalog:refresh,back:go };
 function view(){
   if(page==="perfil"||page==="config")return <><Head title="Mi perfil"/><Panel className="p-5"><Detail items={[["Nombre",user.name],["RUT",user.rut],["Rol",user.roles.join(" | ")]]}/></Panel></>;
   if(page==="resumen")return data.summary?<Dashboard ctx={context}/>:<Empty title="Resumen sin datos disponibles"/>;
   if(page==="alertas")return <><Head title="Alertas"/><Panel>{notifications.length?notifications.map(n=><p key={n.id}><B kind="link" onClick={()=>go(n.to)}>{n.detail}</B></p>):<Empty title="Sin alertas de inventario"/>}</Panel></>;
   if(page==="maestros"||page==="usuarios"||page==="inventario"&&["catalogo","categorías"].includes(sub))return <Masters ctx={context}/>;
   if(page==="inventario"){
    const canReserve=admin||r==="B";
    return <><Head title="Inventario" sub="Existencias físicas y disponibles."><B i="settings" onClick={()=>go("inventario/catalogo")}>Mantención de catálogo</B></Head>
     <Panel><Data caption="Artículos" heads={["Artículo","Ubicación","Físico","Comprometido","Disponible","Mínimo","Estado",...(canReserve?["Acciones"]:[])]} rows={data.items.map(i=>[
      i.sku+" | "+i.name,i.location,i.stock+" "+i.unit,
      i.stockComprometido==null?"—":i.stockComprometido+" "+i.unit,
      i.stockDisponible==null?"—":i.stockDisponible+" "+i.unit,
      i.minimumStock+" "+i.unit,
      <Badge tone={stockLevels[i.stockStatus]?.tone}>{stockLevels[i.stockStatus]?.label??"Sin estado"}</Badge>,
      ...(canReserve?[<B kind="link" onClick={()=>setReserveItem(i)}>Reservar</B>]:[])
     ])}/></Panel></>;
   }
   if(page==="obras"){
    const work = list.find(w=>w.id===sub);
    if(work)return <WorkDetail workId={work.id} canChangeStatus={canCreateWork} isAdmin={admin} canEdit={confirmed||r==="S"}
      canEditBudget={confirmed} canReassignSupervisor={admin} canReassignTechnician={canCreateWork}
      canViewSheets={["A","S","C"].includes(r)} canViewAudit={["A","C"].includes(r)} onClose={()=>go("obras")} onChanged={refresh}/>;
    return <><Head title="Obras" sub={list.length+" obras disponibles"}>{canCreateWork&&<B kind="primary" i="plus" onClick={()=>show("new-work")}>Nueva obra</B>}</Head>
      <Panel><Data caption="Obras" heads={["Obra y cliente","Estado","Técnico","Presupuesto","Consumo"]} rows={(sub==="activas"?list.filter(w=>w.status==="En proceso"):list).map(w=>[
       <B kind="link" onClick={()=>go("obras/"+w.id)}>{w.code+" | "+w.name+" | "+w.client}</B>,<Badge>{w.status}</Badge>,w.tech,money(w.budget),w.budgetConsumedPct==null?"—":w.budgetConsumedPct+"%"
      ])}/></Panel></>;
   }
   if(page==="compras")return <PurchasesPage items={data.items} canConfirm={confirmed} onConfirmed={refresh}/>;
   if(page==="cardex")return <><Head title="Kardex"/><CardexOperations items={data.items} works={data.works} movements={data.movements} canWrite={admin||r==="B"} isAdmin={admin} onChanged={refresh}/>
    <Panel><Data caption="Movimientos" heads={["Fecha","Artículo","Tipo","Cantidad","Referencia","Responsable"]} rows={data.movements.map(m=>[m.date,m.item,m.type,(m.direction==="Ingreso"?"+":"−")+m.quantity,m.work??m.reference,m.user])}/></Panel></>;
   if(r==="T"&&["terreno","cola"].includes(page))return <FieldPage key={user.id} works={data.field} catalog={data.catalog} owner={fieldOwner(user.id)}/>;
   return <LiveSections page={page} sub={sub} r={r} items={data.items} works={r==="T"?data.field:data.works} go={go} refresh={refresh}/>;
 }
 const destinations=sections.filter(([,key])=>canOpen(key)).map(([,key,label])=>[label,key])
  .concat(canOpen("obras")?list.map(w=>[w.code+" | "+w.name,"obras/"+w.id]):[]);
 return <div className="fy-connected">
   <Frame ctx={context} title=""><ViewScope key={path} role={r} path={path}>
     {loading&&<p role="status">Actualizando datos.</p>}
     {failed.length>0&&<div role="alert"><Notice tone="red">{failed.join(" | ")}</Notice><B onClick={refresh}>Reintentar</B></div>}
     {view()}
   </ViewScope></Frame>
   {dialog==="profiles"&&<Dialog title="Cambiar perfil" close={()=>{if(!profileBusy)show("");}}>
    <p>Selecciona el perfil que quieres mostrar durante la presentación.</p>
    <div className="grid gap-2 mt-4">
     {r!=="A"&&<B disabled={profileBusy} onClick={()=>void switchProfile(null)}>Volver a Administración General</B>}
     {presentation?.roles.map(role=>
      <B key={role} disabled={profileBusy||user.roles.includes(role)} onClick={()=>void switchProfile(role)}>{role}</B>
     )}
    </div>
    {profileBusy&&<p role="status">Abriendo perfil.</p>}
    {profileError&&<p role="alert">{profileError}</p>}
   </Dialog>}
   {dialog==="search"&&<Dialog title="Buscar" close={()=>show("")}>
     <input className="cmdinput" type="search" autoFocus value={query} placeholder="Buscar obra o sección" onChange={event=>setQuery(event.target.value)}/>
     <div id="results">{destinations.filter(([label])=>label.toLowerCase().includes(query.toLowerCase().trim())).slice(0,25).map(([label,dest])=><button type="button" key={dest} onClick={()=>go(dest)}>{label}</button>)}</div>
   </Dialog>}
   {dialog==="new-work"&&<NewWork admin={admin} close={()=>show("")} onSaved={work=>{refresh();go("obras/"+work.id);}}/>}
   {reserveItem&&<Mutation title={"Reservar stock · "+reserveItem.sku} close={()=>setReserveItem(null)} done={()=>{setReserveItem(null);refresh();}}
    fields={[
     ["stock_comprometido","Unidades comprometidas","number",null,reserveItem.stockComprometido??0,{min:0,max:reserveItem.stock}],
     ["motivo","Motivo de la reserva","text",null,"",{minLength:5,maxLength:200}]
    ]}
    save={values=>request("/inventory/items/"+reserveItem.id+"/reserve/",{method:"POST",body:JSON.stringify(values)})}/>}
 </div>;
}

function NewWork({admin,close,onSaved}) {
 const [options,setOptions]=useState(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 useEffect(()=>{api.getWorkOptions().then(setOptions).catch(e=>setError(message(e)));},[]);
 async function save(event){
  event.preventDefault();if(busy)return;setBusy(true);setError("");
  const v=Object.fromEntries(new FormData(event.currentTarget));
  try{
   const work=await api.createWork({code:v.code,name:v.name,clientId:Number(v.clientId),location:v.location,serviceType:v.serviceType,
    ...(v.supervisorId?{supervisorId:Number(v.supervisorId)}:{}),...(v.technicianId?{technicianId:Number(v.technicianId)}:{}),
    ...(admin&&v.budget!==""?{budget:Number(v.budget)}:{})});
   onSaved(work);
  }catch(e){setError(message(e));}finally{setBusy(false);}
 }
 const select=(name,label,choices,required=true)=><label className="field">{label}<select name={name} required={required} defaultValue=""><option value="">Selecciona</option>{choices.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</select></label>;
 return <Dialog title="Nueva obra" drawer close={()=>{if(!busy)close();}}>
   {error&&<p role="alert">{error}</p>}
   {options&&<form className="grid gap-3" onSubmit={save}>
    <label className="field">Código<input name="code" required/></label><label className="field">Nombre<input name="name" required/></label>
    {select("clientId","Cliente",options.clients)}<label className="field">Ubicación<input name="location" required/></label>
    {select("serviceType","Servicio",options.serviceTypes)}
    {admin&&select("supervisorId","Supervisor",options.supervisors)}
    {select("technicianId","Técnico",options.technicians,false)}
    {admin&&<label className="field">Presupuesto<input name="budget" type="number" min="0"/></label>}
    <B kind="primary" type="submit" disabled={busy}>Guardar obra</B>
   </form>}
 </Dialog>;
}
