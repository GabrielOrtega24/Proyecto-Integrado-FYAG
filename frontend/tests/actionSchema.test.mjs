import test from 'node:test'
import assert from 'node:assert/strict'
import {actions,actionFor,fields,sectionsFor,isRequired,isFullPage} from '../src/features/actionSchema.mjs'

test('Catálogo de acciones. Identificadores únicos, superficie explícita y compatibilidad con V2',()=>{
  assert.equal(new Set(actions.map(x=>x.id)).size,actions.length)
  for(const action of actions){
    assert.equal(actionFor(action.id),action)
    assert.equal(actionFor(action.title),action)
    assert.ok(['page','drawer','modal'].includes(action.surface))
    for(const role of ['A','B','S','F','C','T']){
      const names=sectionsFor(action,role).flatMap(group=>group.slice(1))
      assert.equal(new Set(names).size,names.length)
      for(const key of names)assert.ok(fields[key],key)
    }
  }
  assert.equal(actionFor('Cerrar conteo').surface,'modal')
  assert.equal(actionFor('Registrar conteo').surface,'drawer')
  assert.equal(isFullPage('Nueva obra'),true)
  assert.equal(isFullPage('work.unknown'),false)
})
test('Obligatoriedad y control no se infieren del texto',()=>{
  const label=fields.notes.label
  try{
    fields.notes.label='Notas'
    assert.equal(isRequired('notes',false),false)
    assert.equal(fields.notes.type,'textarea')
    assert.ok(sectionsFor(actionFor('create.quote'),'A').flat().includes('notes'))
  }finally{fields.notes.label=label}
  assert.equal(isRequired('password',true),false)
  assert.equal(isRequired('password',false),true)
  assert.equal(fields.categoryName.type,'text')
  assert.equal(fields.category.type,'select')
})
test('La asignación respeta los campos del supervisor en la demostración',()=>{
  const fieldsFor=role=>sectionsFor(actionFor('edit.work'),role).flat()
  assert.ok(fieldsFor('A').includes('supervisor'))
  assert.ok(!fieldsFor('S').includes('supervisor'))
  assert.ok(!fieldsFor('S').includes('budget'))
})
test('Cambiar de operación no acumula ni conserva el campo de destino',()=>{
  const action=actionFor('special')
  const target=()=>sectionsFor(action,'B',{movement:'Uso interno'}).flat().filter(x=>x==='destination')
  assert.equal(target().length,1)
  assert.equal(target().length,1)
  assert.equal(sectionsFor(action,'B').flat().includes('destination'),false)
})
import {validRut} from '../src/domain/rut.mjs'
test('RUT compartido por el editor y la hoja de servicio',()=>{
 for(const value of ['12.345.678-5','123456785',' 12345678-5 '])assert.ok(validRut(value))
 for(const value of ['','0','00000000-0','12.345.678-4','12345678'])assert.equal(validRut(value),false)
})
