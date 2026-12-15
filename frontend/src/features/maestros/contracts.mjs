import {roles,person,stock} from '../../domain/model.mjs'
import {cleanRut,validRut} from '../../domain/rut.mjs'

const field=(key,label,max,options={})=>({key,label,max,type:'text',required:true,...options})
const optional=(key,label,max,options)=>field(key,label,max,{required:false,...options})
const rut=(key,label,required=true)=>field(key,label,12,{type:'rut',required})
const company=[
 rut('rut','RUT'),field('razon_social','Razón social',150),field('giro','Giro',120),
 field('direccion','Dirección',200),field('region','Región',80),field('comuna','Comuna',80),field('ciudad','Ciudad',80)
]
export const resources={
 clientes:{label:'Clientes',name:'razon_social',id:'id_cliente',path:'maestros/clientes/',read:'AF',write:'AF',unique:['rut'],
 fields:[...company,field('representante_legal_nombre','Representante legal',150),rut('representante_legal_rut','RUT del representante')]},
 proveedores:{label:'Proveedores',name:'razon_social',id:'id_proveedor',path:'maestros/proveedores/',read:'AF',write:'AF',unique:['rut'],
 fields:[...company,optional('telefono','Teléfono',30),optional('banco','Banco',80),optional('tipo_cuenta','Tipo de cuenta',40),optional('numero_cuenta','Número de cuenta',50),optional('email_pagos','Correo de pagos',120,{type:'email'}),optional('plazo_credito_dias','Plazo de crédito (días)',32767,{type:'integer',initial:30})]},
 contactos:{label:'Contactos',name:'nombre_contacto',id:'id_contacto',path:'maestros/contactos/',read:'AF',write:'AF',
 fields:[field('entidad','Entidad asociada',0,{type:'entity',create:true}),field('nombre_contacto','Nombre',120),rut('rut_contacto','RUT del contacto',false),field('tipo_contacto','Área',40,{type:'select',choices:['COMERCIAL','PROYECTOS','FINANZAS','OTRO']}),field('cargo','Cargo',80),field('email','Correo',120,{type:'email'}),optional('telefono','Teléfono',30),optional('es_principal','Contacto principal',0,{type:'checkbox'})]},
 articulos:{label:'Artículos',name:'name',id:'id',path:'inventory/items/',read:'AFBS',write:'AB',status:'active',unique:['sku'],
 fields:[field('sku','SKU',50),field('name','Nombre',150),field('categoryId','Categoría',0,{type:'category',change:true}),field('unit','Unidad de medida',20),field('location','Ubicación',60),field('minimumStock','Stock mínimo',9999999999.99,{type:'decimal',initial:1})]},
 categorias:{label:'Categorías',name:'name',id:'id',path:'inventory/categories/',read:'AFBS',write:'AB',status:'active',unique:['name','codigoPrefijo'],
 fields:[field('name','Nombre',80),field('codigoPrefijo','Prefijo SKU',10),optional('descripcion','Descripción',200)]},
 usuarios:{label:'Usuarios',name:'nombre_completo',id:'id_usuario',path:'auth/usuarios/',read:'A',write:'A',unique:['rut','email'],
 fields:[{...rut('rut','RUT'),create:true},field('nombre_completo','Nombre completo',150),field('email','Correo',254,{type:'email'}),field('rol','Rol',0,{type:'role'}),optional('password','Contraseña temporal',128,{type:'password'})]}
}
export const statusKey=spec=>spec.status||'activo'
export const visibleFields=(spec,current)=>spec.fields.filter(f=>!current||!f.create)
export const choices=(field,lists)=>{
 const val=f=>lists[f]||[]
 switch(field.type){
  case 'entity':return ['clientes','proveedores'].flatMap(key=>val(key).filter(x=>x.activo).map(x=>[key+':'+x[resources[key].id],x.razon_social]))
  case 'category':return val('categorias').filter(x=>x.active).map(x=>[x.id,x.name])
  case 'role':return val('roles').map(x=>[x.nombre_rol,x.nombre_rol])
  default:return (field.choices||[]).map(x=>[x,x])
 }
}
export function formPayload(kind,form,current){
 const spec=resources[kind], data={}, errors={}
 for(const f of visibleFields(spec,current)){
  const raw=form[f.key]
  const val=typeof raw==='string'?raw.trim():raw
  const missing=val==null||val===''
  if(missing&&((f.required&&!(current&&f.change))||(!current&&f.type==='password'))){errors[f.key]='Completa este campo.';continue}
  if(missing){if(current&&!f.required&&!['password','integer'].includes(f.type))data[f.key]=null;continue}
  if(f.type==='rut'&&!validRut(val))errors[f.key]='Ingresa un RUT chileno válido.'
  if(f.type==='email'&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val))errors[f.key]='Ingresa un correo válido.'
  if(f.type==='password'&&(raw.length<8||raw.length>f.max||/^\d+$/.test(raw)))errors[f.key]='Usa al menos ocho caracteres y evita contraseñas solo numéricas.'
  if(['integer','decimal'].includes(f.type)){
   const normal=String(val).replace(',','.')
   if(!(f.type==='integer'?/^\d+$/:/^\d+(\.\d{1,2})?$/).test(normal)||Number(normal)>f.max)errors[f.key]='Ingresa un valor entre 0 y '+f.max+'.'
   data[f.key]=Number(normal)
  }else if(f.type==='entity'){
   const [key,id]=val.split(':')
   if(!['clientes','proveedores'].includes(key)||!Number(id))errors[f.key]='Selecciona una entidad.'
   else data[resources[key].id]=Number(id)
  }else if(f.type==='category')data[f.key]=Number(val)
  else if(f.type==='rut'){
   const digits=cleanRut(val)
   data[f.key]=digits.slice(0,-1)+'-'+digits.slice(-1)
  } else if(f.type==='password')data[f.key]=raw
  else data[f.key]=val
  if(typeof val==='string'&&f.max>0&&!['decimal','integer','password'].includes(f.type)&&val.length>f.max)errors[f.key]='Máximo '+f.max+' caracteres.'
 }
 return {data,errors}
}
export const identityName=role=>role==='T'?'Tecnico de Terreno':roles[role]
export const permitted=(kind,role,mode='read')=>Boolean(resources[kind]?.[mode].includes(role))
export function fixtures(){
 const categorias=[...new Set(stock.map(x=>x[2]))].map((name,i)=>({id:i+1,name,codigoPrefijo:['REF','CLI','ELE','FIT'][i],active:true}))
 const base={giro:'Servicios industriales',direccion:'Av. Industrial 100',region:'Ñuble',comuna:'Chillán',ciudad:'Chillán',activo:true}
 return {
 clientes:[{...base,id_cliente:1,rut:'76000001-9',razon_social:'Frutícola Las Palmas',representante_legal_nombre:'Contacto de ejemplo',representante_legal_rut:'12345678-5'},{...base,id_cliente:2,rut:'76000002-7',razon_social:'Agrícola El Roble',ciudad:'San Carlos',representante_legal_nombre:'Contacto de ejemplo',representante_legal_rut:'12345678-5'}],
 proveedores:[{...base,id_proveedor:1,rut:'76000003-5',razon_social:'Frío Sur',plazo_credito_dias:30},{...base,id_proveedor:2,rut:'76000004-3',razon_social:'Repuestos Ñuble',plazo_credito_dias:30}],
 contactos:[{id_contacto:1,id_cliente:1,nombre_contacto:'Javiera Lagos',tipo_contacto:'PROYECTOS',cargo:'Coordinación',email:'javiera@example.test',es_principal:true,activo:true}],
 categorias,articulos:stock.map(([sku,name,category,location,qty,,minimumStock,unit],i)=>({id:i+1,sku,name,category,categoryId:categorias.find(c=>c.name===category).id,location,stock:qty,minimumStock,unit,active:true})),
 usuarios:Object.keys(roles).map((r,i)=>({id_usuario:i+1,rut:r==='A'?'12345678-5':'',nombre_completo:person[r],email:r.toLowerCase()+'@example.test',rol:identityName(r),activo:true})),
 roles:Object.keys(roles).map((r,i)=>({id_rol:i+1,nombre_rol:identityName(r),descripcion:'Permisos de M05 reproducidos en la copia de revisión.',permisos_rbac_json:Object.fromEntries(Object.keys(resources).filter(k=>permitted(k,r)).map(k=>[resources[k].label,permitted(k,r,'write')?['Consultar','Crear','Editar','Cambiar estado']:['Consultar']]))}))
 }
}