import test from 'node:test'
import assert from 'node:assert/strict'
import {formPayload} from '../src/features/maestros/contracts.mjs'
import {demoService,restService} from '../src/features/maestros/service.mjs'

test('Perfil Consulta no puede leer ni guardar desde el servicio de mantención',async()=>{
 await assert.rejects(demoService('C').list('clientes'),/permiso/)
 await assert.rejects(demoService('C').save('clientes',1,{activo:false}),/permiso/)
 await assert.rejects(restService('C','ficticio').save('usuarios',1,{activo:false}),/permiso/)
})
test('El catálogo solo envía campos editables y permite conservar la categoría actual',()=>{
 const {data,errors}=formPayload('articulos',{
  sku:'REF-014',name:'Válvula editada',unit:'un',location:'A1',minimumStock:'3,75',stock:999
 },{id:1})
 assert.deepEqual(errors,{})
 assert.deepEqual(data,{sku:'REF-014',name:'Válvula editada',unit:'un',location:'A1',minimumStock:3.75})
})
test('El adaptador solicita PATCH de estado por ID y recupera la ficha actualizada',async()=>{
 const calls=[], prior=globalThis.fetch
 globalThis.fetch=async (url,options)=>{
  calls.push([url,options.method,options.headers.Authorization,options.body])
  return Response.json({id:12,name:'Insumos',active:false})
 }
 try{
  const row=await restService('B','prueba').save('categorias',12,{active:false})
  assert.equal(row.active,false)
  assert.deepEqual(calls,[
   ['/api/v1/inventory/categories/12/','PATCH','Bearer prueba','{"active":false}'],
   ['/api/v1/inventory/categories/12/','GET','Bearer prueba',undefined]
  ])
 }finally{globalThis.fetch=prior}
})
