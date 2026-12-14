import {resources,fixtures,identityName,permitted,statusKey} from './contracts.mjs'
import {cleanRut} from '../../domain/rut.mjs'

const storageKey='fyag.m05.catalogo.v1'
const error=(message,fields={})=>Object.assign(new Error(message),{fields})
function stored(){
 const value=localStorage.getItem(storageKey)
 return value?JSON.parse(value):fixtures()
}
function expect(kind,role,permission){
 if(!permitted(kind,role,permission))throw error('Tu perfil no tiene permiso para esta operación.')
}
function same(key,a,b){
 if(a==null||b==null)return false
 return key==='rut'?cleanRut(a)===cleanRut(b):String(a).trim().toLowerCase()===String(b).trim().toLowerCase()
}
export const demoService=role=>{
 return {
  async list(kind){
   if(kind==='roles'&&role==='A')return stored().roles
   expect(kind,role,'read')
   return stored()[kind]
  },
  async detail(kind,id){
   expect(kind,role,'read')
   const row=stored()[kind].find(x=>String(x[resources[kind].id])===String(id))
   if(!row)throw error('El registro no existe.')
   return row
  },
  async save(kind,id,input){
   expect(kind,role,'write')
   const spec=resources[kind], db=stored(), rows=db[kind]
   const previous=rows.find(x=>String(x[spec.id])===String(id))
   if(id!=null&&!previous)throw error('El registro no existe.')
   const {password,...data}=input
   const next={...previous,...data}
   if(!previous){
    next[spec.id]=Math.max(0,...rows.map(x=>Number(x[spec.id])))+1
    next[statusKey(spec)]=true
   }
   for(const key of spec.unique||[]){
    if(rows.some(x=>x!==previous&&same(key,x[key],next[key])))throw error('Revisa el valor duplicado.',{[key]:'Este valor ya está registrado.'})
   }
   if(kind==='usuarios'&&previous?.id_usuario===1&&(!next.activo||next.rol!==identityName('A')))throw error('No puedes desactivar ni quitar el rol a tu propia cuenta.')
   if(kind==='contactos'){
    if(!next.activo)next.es_principal=false
    if(next.es_principal&&rows.some(x=>x!==previous&&x.activo&&x.es_principal&&x.id_cliente===next.id_cliente&&x.id_proveedor===next.id_proveedor))throw error('Revisa el contacto principal.',{es_principal:'La entidad ya tiene un contacto principal activo.'})
   }
   if(kind==='articulos'){
    if(!previous)next.stock=0
    const cat=db.categorias.find(x=>x.id===next.categoryId)
    if(cat)next.category=cat.name
   }
   if(kind==='categorias'&&previous){
    db.articulos=db.articulos.map(x=>x.categoryId===next.id?{...x,category:next.name}:x)
   }
   db[kind]=previous?rows.map(x=>x===previous?next:x):[next,...rows]
   localStorage.setItem(storageKey,JSON.stringify(db))
   return next
  }
 }
}

async function request(path,token,method='GET',data){
 const headers=token?{Authorization:'Bearer '+token}:{}
 let body
 if(data){
  headers['Content-Type']='application/json'
  body=JSON.stringify(data)
 }
 const response=await fetch('/api/v1/'+path,{method,headers,body,credentials:'omit'})
 const result=await response.json().catch(()=>null)
 if(!response.ok){
  const fields=Object.fromEntries(Object.entries(result||{}).map(([key,val])=>[key,Array.isArray(val)?val.join(' '):String(val)]))
  const msg=fields.non_field_errors||fields.detail||fields.error||
   (response.status===401?'La sesión de Django terminó. Vuelve a conectarte.':response.status===403?'Django rechazó esta operación por permisos.':'Revisa los datos enviados o la conexión con Django.')
  throw Object.assign(error(msg,fields),{status:response.status})
 }
 if(result==null)throw error('Django no devolvió una respuesta JSON.')
 return result
}
export async function connect(role,rut,password){
 const tokens=await request('auth/login/',null,'POST',{rut,password})
 const profile=await request('auth/me/',tokens.access)
 if(profile.rol!==identityName(role))throw error('El rol de la cuenta Django debe coincidir con el perfil seleccionado en la revisión.')
 return tokens.access
}

export function restService(role,token){
 const detail=(kind,id)=>{
  expect(kind,role,'read')
  if(!/^\d+$/.test(String(id)))throw error('Ingresa un identificador numérico.')
  return request(resources[kind].path+id+'/',token)
 }
 return {
  async list(kind){
   if(kind==='roles'&&role==='A')return request('auth/roles/',token)
   expect(kind,role,'read')
   const base=resources[kind].path
   let path=base, records=[]
   while(path){
    const page=await request(path,token)
    if(Array.isArray(page))return [...records,...page]
    records=records.concat(page.results||[])
    path=page.next?new URL(page.next,location.origin).pathname.replace(/^\/api\/v1\//,'')+new URL(page.next,location.origin).search:null
    if(path&&!path.startsWith(base))throw error('La paginación no corresponde al recurso.')
   }
   return records
  },
  detail,
  async save(kind,id,data){
   expect(kind,role,'write')
   const base=resources[kind].path
   if(id!=null&&!/^\d+$/.test(String(id)))throw error('Identificador inválido.')
   const saved=await request(id==null?base:base+id+'/',token,id==null?'POST':'PATCH',data)
   const recordId=id??saved[resources[kind].id]
   try{return await detail(kind,recordId)}
   catch{return {...saved,[resources[kind].id]:recordId}}
  }
 }
}