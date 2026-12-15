import {stock} from './model.mjs'

export const types = {facturas:'Factura', boletas:'Boleta', guias:'Guía de despacho', notas:'Nota de crédito'}
export const suppliers = ['Frío Sur','Repuestos Ñuble']
export const prices = [42000,200000,1800,31000,6200]
export const newLine = (article=2, qty=1, price=prices[article]) =>
  ({article, qty, price, discounts:[0,0,0]})
export function newPurchase(type='facturas',owner='A',index=0) {
  const i = {facturas:4821,boletas:114,guias:213,notas:8}[type]
  return {type, owner, confirmed:false, id:'doc-'+(100+index),
    folio:({facturas:'F',boletas:'B',guias:'G',notas:'NC'}[type])+'-'+(i+index),
    supplier:suppliers[0], issued:'2026-12-13',due:'', reason:'',guides:[], discounts:[0,0],lines:[newLine(2,12)]}
}
export const initialDocuments=[
  {...newPurchase('facturas','B'),id:'d1',folio:'F-4820', lines:[{...newLine(2,20),discounts:[10,0,0]}]},
  {...newPurchase('facturas','F'),id:'d2',folio:'F-4812', supplier:suppliers[1], issued:'2026-12-10',due:'2026-12-15',lines:[newLine(1,6)],confirmed:true},
  {...newPurchase('boletas','B'),id:'d3',folio:'B-113',issued:'2026-12-09',lines:[newLine(4,10,5200)],confirmed:true},
  {...newPurchase('guias','B'),id:'d4',folio:'G-212',issued:'2026-12-08',lines:[newLine(0,4,60000)],confirmed:true}
]

// Cálculo de vista previa con enteros. Dos decimales y redondeo comercial.
// La integración debe usar el documento confirmado devuelto por Django.
const cents = n => BigInt(Math.round(Math.min(1e10, Math.max(0,Number(n)||0))*100))
const round = (n,d) => (n+d/2n)/d
const apply = (value,discounts,divisor=1n) => round(
  discounts.reduce((acc,pct)=>acc*(10000n-cents(Math.min(100,pct))), value),
  divisor*10000n**BigInt(discounts.length)
)
export function calculate(doc) {
  let subtotal=0n, net=0n
  const details=doc.lines.map(line=>{
    const qty=cents(line.qty)
    subtotal+=apply(qty*cents(line.price),line.discounts,100n)
    const cumulative=apply(subtotal,doc.discounts)
    const sum=cumulative-net
    net=cumulative
    return {sum:Number(sum)/100, unit:qty?Number(round(sum*100n,qty))/100:0}
  })
  const iva=round(net*19n,100n)
  return {details,subtotal:Number(subtotal)/100,net:Number(net)/100,iva:Number(iva)/100,total:Number(net+iva)/100}
}
export function purchaseMovements(documents) {
  let seq=8043
  return documents.filter(doc=>doc.confirmed && doc.order && !doc.guides.length)
    .sort((a,b)=>a.order-b.order)
    .flatMap(doc=>doc.lines.map(line=>({
      id:'K-'+seq++, type:doc.type==='notas'?'Nota de crédito':'Ingreso',
      item:stock[line.article][1],folio:doc.folio, qty:Number(line.qty)*(doc.type==='notas'?-1:1)
    }))).reverse()
}
export function invoiceLines(invoice,documents) {
  if(!invoice)return []
  const result=calculate(invoice)
  return invoice.lines.map((line,source)=>{
    const returned=documents.filter(doc=>doc.confirmed&&doc.invoice===invoice.id)
      .flatMap(doc=>doc.lines).filter(x=>x.source===source)
      .reduce((sum,x)=>sum+Number(x.qty),0)
    const available=Number((line.qty-returned).toFixed(2))
    return {...newLine(line.article,Math.min(1,available),result.details[source].unit),source,available}
  })
}
export function validate(doc,documents,items=stock){
  const errors={}
  const valid=(n,min,max=9999999999.99)=>n!=='' && Number(n)>=min && Number(n)<=max && /^\d+(\.\d{1,2})?$/.test(String(n))
  if(!doc.folio.trim())errors.folio='Escribe el folio.'
  else if(documents.some(d=>d.id!==doc.id&&d.supplier===doc.supplier&&d.folio.toUpperCase()===doc.folio.trim().toUpperCase()))errors.folio='Este proveedor ya tiene un documento con el mismo folio.'
  if(!doc.issued)errors.issued='Indica la fecha de emisión.'
  if(doc.due&&doc.due<doc.issued)errors.due='El vencimiento no puede ser anterior a la emisión.'
  if(!doc.lines.length||doc.lines.length>100)errors.lines='Incluye entre una y cien líneas.'
  if(doc.type==='notas'&&!doc.reason.trim())errors.reason='Explica la devolución.'
  if(doc.guides.some(id=>documents.some(d=>d.confirmed&&d.guides.includes(id)&&doc.id!==d.id)))errors.guides='Una de estas guías ya fue conciliada. Revisa el origen.'
  const originals=invoiceLines(documents.find(d=>d.id===doc.invoice),documents)
  const used={}
  function checkDiscounts(discounts,prefix){
    discounts.forEach((n,i)=>{if(!valid(n,0,100))errors[prefix+i]='Usa 0 a 100 con hasta dos decimales.'})
  }
  checkDiscounts(doc.discounts,'discount')
  doc.lines.forEach((line,i)=>{
    if(!valid(line.qty,0.01))errors['qty'+i]='Usa una cantidad positiva con hasta dos decimales.'
    if(!valid(line.price,0))errors['price'+i]='Usa un valor de 0 o más con hasta dos decimales.'
    checkDiscounts(line.discounts,'line'+i+'-')
    if(doc.type==='notas'){
      const balance=originals[line.source]?.available||0
      const item=items.find(row=>row[0]===stock[line.article][0])
      const n=used[line.article]=(used[line.article]||0)+Number(line.qty)
      if(line.qty>balance)errors['qty'+i]='Saldo devolvible de esta línea: '+balance
      else if(!item||Math.round(n*100)>Math.round((item[4]-item[5])*100))errors['qty'+i]='La devolución supera el stock disponible.'
    }
  })
  if(calculate(doc).total>999999999999.99)errors.lines='El total supera el máximo permitido.'
  return errors
}
