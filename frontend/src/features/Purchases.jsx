import {Meta} from '../ui/base'
import React,{useState,useRef} from 'react'
import {useViewState} from '../ui/ViewState'
import {B,Panel,Head,Top,Badge,Notice,Tabs,Data,Dialog,Detail,Find,match} from '../ui/base'
import {stock} from '../domain/model.mjs'
import {types,suppliers,prices,newLine,newPurchase,calculate,purchaseMovements,invoiceLines,validate} from '../domain/purchases.mjs'
import '../ui/purchases.css'

const tabs={facturas:'Facturas',boletas:'Boletas',guias:'Guías',notas:'Notas de crédito'}
const money=v=>'$'+Number(v).toLocaleString('es-CL',{maximumFractionDigits:2})
const date=v=>v?v.split('-').reverse().join('/'):'—'
const findInvoice=(id,docs)=>docs.find(x=>x.id===id)
const nextId=docs=>docs.length-4
function creditDraft(doc,invoice,docs){
  const lines=invoiceLines(invoice,docs).filter(x=>x.available>0)
  return {...doc, supplier:invoice?.supplier||'', invoice:invoice?.id,lines:lines.slice(0,1)}
}

export function Purchases({ctx}){
  const {documents,sub='',r}=ctx
  const docs=r==='B'?documents.filter(d=>d.owner==='B'):documents
  const selected=docs.find(d=>d.id===sub)
  // Todas las rutas de compras comparten filtros por tipo, sin guardar borradores aquí.
  const [lastTab,rememberTab]=useViewState('purchaseTab','facturas')
  const category=selected?.type||sub.split('-')[1]||sub||lastTab
  const type=Object.hasOwn(types,category)&&!(category==='notas'&&r==='B')?category:'facturas'
  const edit=docs.find(d=>'editar-'+d.id===sub&&!d.confirmed)
  const editor=sub.startsWith('nuevo')||!!edit||sub.startsWith('conciliar-')
  React.useLayoutEffect(()=>{
    if(!editor&&lastTab!==type)rememberTab(type)
  },[editor,lastTab,type,rememberTab])
  if(editor){
    const guide=r!=='B'&&docs.find(d=>'conciliar-'+d.id===sub&&d.type==='guias'&&d.confirmed)
    let draft=edit||newPurchase(type,r,nextId(documents))
    if(guide)draft={...draft,guides:[guide.id],supplier:guide.supplier,lines:guide.lines,discounts:guide.discounts}
    if(!edit&&type==='notas')draft=creditDraft(draft,docs.find(x=>x.type==='facturas'&&x.confirmed),docs)
    return <Editor key={sub} ctx={ctx} initial={draft} edit={!!edit}/>
  }
  return <PurchaseList key={type} ctx={ctx} docs={docs} type={type} selected={selected}/>
}

function PurchaseList({ctx,docs,type,selected}){
  const {go,r}=ctx
  const [q,search]=useViewState(type+'.search','')
  const [filter,apply]=useViewState(type+'.status','Todos')
  const tableState=JSON.stringify([type,q,filter])
  const options=Object.values(tabs).filter(v=>r!=='B'||v!==tabs.notas)
  const visible=docs.filter(d=>d.type===type&&match([d.folio,d.supplier],q)&&
    (filter==='Todos'||(filter==='Confirmados')===d.confirmed))
  const linked=d=>docs.find(x=>x.confirmed&&x.guides.includes(d.id))
  return <div className="purchase">
    <Head title="Compras" sub={r==='B'?'Tus documentos. Administración o Finanzas confirman cada ingreso.':'Revisa cada recepción antes de actualizar las existencias.'}>
      <B i="plus" kind="primary" onClick={()=>go(type==='facturas'?'compras/nuevo':'compras/nuevo-'+type)}>{type==='notas'?'Nueva nota de crédito':'Nuevo documento'}</B>
    </Head>
    <Tabs label="Tipo de compra" values={options} current={tabs[type]} onPick={v=>{
      if(v===tabs[type])return
      go('compras/'+Object.keys(tabs).find(k=>tabs[k]===v))
      // Se vuelve a montar la lista al cambiar la ruta. Conservar el foco para recorrer las pestañas con flechas.
      requestAnimationFrame(()=>document.querySelector('.purchase [role="tab"][aria-selected="true"]')?.focus({preventScroll:true}))
    }}/>
    <Panel className="mt-4">
      <div className="toolbar">
        <Find value={q} change={search} label="Buscar folio o proveedor"/>
        <select aria-label="Filtrar por estado" value={filter} onChange={e=>apply(e.target.value)}>
          {['Todos','Borradores','Confirmados'].map(s=><option key={s}>{s}</option>)}
        </select>
        {(q||filter!=='Todos')&&<B kind="link" i="x" onClick={()=>{search('');apply('Todos')}}>Limpiar filtros</B>}
        <small role="status"><Meta>{visible.length===1?'1 documento':visible.length+' documentos'}</Meta></small>
      </div>
      <Data key={tableState} stateKey={tableState} caption={tabs[type]} heads={['Folio','Proveedor','Emisión','Total','Estado','Acción']} rows={visible.map(d=>[
        <B data-row-open="true" data-doc-id={d.id} kind="link" onClick={()=>go('compras/'+d.id)}>{d.folio}</B>,d.supplier,date(d.issued),money(calculate(d).total),
        <Badge tone={d.confirmed?'green':'neutral'}>{linked(d)?'Conciliada':d.confirmed?'Confirmado':'Borrador'}</Badge>,
        <B kind="link" onClick={()=>go('compras/'+d.id)}>{!d.confirmed&&r!=='B'?(type==='notas'?'Revisar nota':'Revisar ingreso'):'Ver documento'}</B>
      ])}/>
    </Panel>
    {selected&&<Review doc={selected} ctx={ctx} linked={linked(selected)}/>}
  </div>
}

function Review({doc,ctx,linked}){
  const {r,go,documents,setDocuments,stockList,notify}=ctx
  const value=calculate(doc),nc=doc.type==='notas',conciled=doc.guides.length>0
  const editable=!doc.confirmed&&(r!=='B'||doc.owner===r)
  const errors=doc.confirmed?[]:Object.values(validate(doc,documents,stockList))
  const busy=useRef(false)
  function confirm(){
    if(r==='B'||!editable||errors.length||busy.current)return
    busy.current=true
    const updated=documents.map(d=>d.id!==doc.id?d:{...d,confirmed:true,order:documents.filter(x=>x.order).length+1})
    setDocuments(updated)
    const moves=purchaseMovements(updated).filter(m=>m.folio===doc.folio)
    go(r==='A'&&!conciled?'cardex':conciled?'compras/facturas':'inventario')
    notify(conciled?'Guías conciliadas sin duplicar stock.':doc.folio+' confirmado | '+moves.reverse().map(m=>m.id).join(', '))
  }
  function closeReview(){
    go('compras/'+doc.type)
    requestAnimationFrame(()=>{
      const links=document.querySelectorAll('.purchase [data-doc-id]')
      Array.from(links).find(link=>link.dataset.docId===String(doc.id))?.focus()
    })
  }
  return <Dialog drawer title={types[doc.type]+' | '+doc.folio} close={closeReview}>
    <Badge>{doc.confirmed?'Confirmado':'Borrador'}</Badge>
    <Detail items={[['Proveedor',doc.supplier],['Emisión',date(doc.issued)],...(doc.due?[['Vencimiento',date(doc.due)]]:[]),...(nc?[['Factura',findInvoice(doc.invoice,documents)?.folio],['Motivo',doc.reason]]:[]),...(conciled?[['Guías',doc.guides.map(id=>findInvoice(id,documents)?.folio).join(', ')]]:[])]}/>
    {doc.lines.map((l,i)=><div className="po-review" key={i}><div><b>{stock[l.article][1]}</b><small><Meta>{l.qty} {stock[l.article][7]} × {money(value.details[i].unit)} efectivos</Meta></small></div><b>{money(value.details[i].sum)}</b></div>)}
    <Detail items={[['Neto',money(value.net)],['IVA (19 %)',money(value.iva)],['Total',money(value.total)]]}/>
    {linked&&<Notice tone="green">Conciliada con {linked.folio}.</Notice>}
    {r!=='B'&&doc.confirmed&&doc.type==='guias'&&!linked&&<B kind="primary" onClick={()=>go('compras/conciliar-'+doc.id)}>Conciliar con factura</B>}
    {editable&&<div className="grid gap-4">
      <Notice tone={errors.length?'red':'amber'}>{errors.length?errors.join(' '):r==='B'?'Pendiente de confirmación por Administración o Finanzas.':(nc?'La nota rebajará stock al costo efectivo original.':conciled?'Se conciliará la recepción sin volver a sumar existencias.':'Se sumarán las cantidades al inventario y quedará registro en el Kardex.')+' Una vez confirmado, el documento queda bloqueado.'}</Notice>
      <div className="flex gap-2 flex-wrap justify-between">
        <B i="pencil" onClick={()=>go('compras/editar-'+doc.id)}>Editar borrador</B>
        {r!=='B'&&<B disabled={!!errors.length} kind={nc?'danger':'primary'} onClick={confirm}>{nc?'Confirmar nota':conciled?'Confirmar conciliación':'Confirmar ingreso'}</B>}
      </div>
    </div>}
  </Dialog>
}

function Input({label,error,update,options,...props}){
  const id=React.useId()
  const input={...props,onChange:e=>update(e.target.value),'aria-invalid':!!error,'aria-describedby':error?id:undefined}
  return <label className="field">
    <span>{label}{props.required?' *':''}</span>
    {options?<select {...input}>{options.map(([code,title])=><option key={code} value={code}>{title}</option>)}</select>:<input {...input}/>}
    {error&&<small id={id} className="po-error"><Meta>{error}</Meta></small>}
  </label>
}
function Discounts({values,update,errors,prefix,locked}){
  const line=values.length===3
  const [expanded,expand]=useState(values.some(Number))
  const invalid=values.some((_,i)=>errors[prefix+i])
  if(locked&&!expanded)return null
  return <div className="po-discounts">
    {!locked&&<B i={expanded?'minus':'plus'} kind="link" aria-expanded={!!(expanded||invalid)}
       onClick={()=>expand(!expanded)}>{expanded?'Ocultar descuentos':values.some(Number)?'Descuentos | '+values.map(x=>Number(x)+' %').join(' / '):line?'Agregar descuento':'Descuento general o pronto pago'}</B>}
    {(expanded||invalid)&&<div className="po-grid">{values.map((x,i)=>
      <Input key={i} label={(line?'Descuento '+(i+1):['General','Pronto pago'][i])+' (%)'}
        type="number" min="0" max="100" step="0.01" value={x} disabled={locked}
        error={errors[prefix+i]} update={v=>update(values.map((n,j)=>j===i?v:n))}/>)}</div>}
  </div>
}

function Editor({initial,edit,ctx}){
  const {guard,go,documents,setDocuments,r,stockList,notify}=ctx
  const [doc,set]=useState(initial),[touched,touch]=useState(false),[attempted,attempt]=useState(false)
  const [backup,remember]=useState({lines:initial.guides.length?[newLine()]:initial.lines,discounts:initial.guides.length?[0,0]:initial.discounts})
  const form=useRef()
  const nc=doc.type==='notas',locked=doc.guides.length>0
  const value=calculate(doc), errors=validate(doc,documents,stockList)
  const visible=touched||attempted?errors:{}
  const patch=changes=>{guard(true);touch(true);set({...doc,...changes})}
  const update=(i,changes)=>patch({lines:doc.lines.map((l,j)=>i===j?{...l,...changes}:l)})
  const sources=documents.filter(d=>d.type==='facturas'&&d.confirmed)
  const available=invoiceLines(findInvoice(doc.invoice,documents),documents).filter(x=>x.available>0)
  const unselected=available.filter(x=>!doc.lines.some(l=>l.source===x.source))
  const guides=documents.filter(d=>d.type==='guias'&&d.supplier===doc.supplier&&d.confirmed&&
    (doc.guides.includes(d.id)||!documents.some(x=>x.confirmed&&x.guides.includes(d.id))))
  const simple=guide=>guide.discounts.every(n=>!Number(n))
  function link(guide,checked){
    if(!locked)remember({lines:doc.lines,discounts:doc.discounts})
    const selected=guides.filter(g=>g.id===guide.id?checked:doc.guides.includes(g.id))
    patch(selected.length?{guides:selected.map(g=>g.id),lines:selected.flatMap(g=>g.lines),discounts:selected[0].discounts}:{...backup,guides:[]})
  }
  function add(){
    const id=stock.findIndex((x,i)=>!doc.lines.some(l=>l.article===i))
    patch({lines:[...doc.lines,nc?unselected[0]:newLine(Math.max(0,id))]})
    requestAnimationFrame(()=>form.current?.querySelector('.po-line:last-child select')?.focus())
  }
  function save(e){
    e.preventDefault()
    if(Object.keys(errors).length){
      attempt(true)
      requestAnimationFrame(()=>form.current?.querySelector('[aria-invalid=true], [role=alert]')?.focus())
      return
    }
    const next={...doc,folio:doc.folio.trim()}
    setDocuments(edit?documents.map(d=>d.id===doc.id?next:d):[next,...documents])
    guard(false)
    go('compras/'+doc.type)
    notify('Borrador '+doc.folio+' guardado. Las existencias se conservan.')
  }
  return <div className="purchase">
    <B kind="link" i="arrow-left" onClick={()=>go('compras/'+(edit?doc.id:doc.type))}>Volver a {edit?doc.folio:tabs[doc.type].toLowerCase()}</B>
    <Head title={edit?'Editar '+doc.folio:nc?'Nueva nota de crédito':'Nuevo documento'}
       sub="Los campos con * son obligatorios. El borrador no modifica el inventario."/>
    <form className="po-form" ref={form} noValidate onSubmit={save}>
      <Panel className="p-5">
        <h2>{nc?'Factura de origen':'Datos del documento'}</h2>
        <div className="po-grid mt-4">
          {nc?<Input label="Factura confirmada" required options={sources.map(d=>[d.id,d.folio+' | '+d.supplier])}
             value={doc.invoice} update={id=>patch(creditDraft(doc,findInvoice(id,documents),documents))}/>:
            <Input label="Tipo" required options={Object.entries(types).filter(([code])=>code!=='notas')}
              value={doc.type} disabled={locked||edit} update={type=>patch({type,folio:doc.folio===newPurchase(doc.type,r,nextId(documents)).folio?newPurchase(type,r,nextId(documents)).folio:doc.folio})}/>}
          <Input label="Proveedor" required options={suppliers.map(x=>[x,x])} value={doc.supplier}
             disabled={nc||locked} update={supplier=>patch({supplier})}/>
          <Input label="Folio" required maxLength={40} value={doc.folio} error={visible.folio} update={folio=>patch({folio})}/>
          <Input label="Fecha de emisión" required type="date" value={doc.issued} error={visible.issued} update={issued=>patch({issued})}/>
          {nc?<Input label="Motivo" required maxLength={1000} value={doc.reason} error={visible.reason} update={reason=>patch({reason})}/>:
          <Input label="Vencimiento (opcional)" type="date" value={doc.due} error={visible.due} update={due=>patch({due})}/>}
        </div>
        {doc.type==='facturas'&&r!=='B'&&guides.length>0&&<div className="po-guides">
          <h3>Guías disponibles</h3>
          <p>Selecciona las recepciones ya ingresadas a bodega. Sus líneas sustituirán temporalmente las manuales y no duplicarán el stock.</p>
          {guides.map(g=><label key={g.id}><input type="checkbox" checked={doc.guides.includes(g.id)}
            disabled={!doc.guides.includes(g.id)&&locked&&(!simple(g)||!simple(doc)||doc.guides.length>=50)}
            onChange={e=>link(g,e.target.checked)}/>{g.folio} | {date(g.issued)} | {money(calculate(g).total)}</label>)}
          {guides.some(g=>!simple(g))&&<small><Meta>En esta demostración las guías con descuento global se concilian individualmente.</Meta></small>}
          {visible.guides&&<small className="po-error"><Meta>{visible.guides}</Meta></small>}
        </div>}
      </Panel>
      <Panel className="p-5">
        <h2>{nc?'Artículos por devolver':'Detalle de artículos'} | {doc.lines.length}</h2>
        {nc&&<p>La nota conserva el costo efectivo de cada línea original.</p>}
        {!doc.lines.length&&<Notice tone="amber">La factura no tiene saldo devolvible. Selecciona otra.</Notice>}
        <div>{doc.lines.map((line,i)=>{
          const a=stock[line.article]
          const options=nc?available.filter(x=>x.source===line.source||!doc.lines.some(l=>l.source===x.source))
            .map(x=>[x.source,(x.source+1)+' | '+stock[x.article][1]+' | saldo '+x.available]):
            stock.map((x,j)=>[j,x[0]+' | '+x[1]])
          return <div className="po-line" key={i}>
            <div className="po-line-inputs">
              <Input label={'Artículo '+(i+1)} required options={options} disabled={locked}
                value={nc?line.source:line.article} update={k=>update(i,nc?available.find(x=>x.source===Number(k)):{article:Number(k),price:prices[k]})}/>
              <Input label={'Cantidad ('+a[7]+')'} type="number" min="0.01" step="0.01" required value={line.qty}
                disabled={locked} error={visible['qty'+i]} update={qty=>update(i,{qty})}/>
              <Input label={nc?'Costo original':'Precio unitario'} type="number" min="0" step="0.01" required value={line.price}
                disabled={locked||nc} error={visible['price'+i]} update={price=>update(i,{price})}/>
              <div className="po-amount"><small><Meta>Neto de la línea</Meta></small><strong>{money(value.details[i].sum)}</strong></div>
            </div>
            <div className="po-tools">
              {!nc&&<Discounts key={line.article+'-'+i+'-'+locked} values={line.discounts} locked={locked}
                update={discounts=>update(i,{discounts})} errors={visible} prefix={'line'+i+'-'}/>}
              <small><Meta>Costo efectivo por {a[7]} <b>{money(value.details[i].unit)}</b>
              {!nc&&line.price>0&&value.details[i].unit<Number(line.price)&&<span> | Ahorro sobre lista {((1-value.details[i].unit/line.price)*100).toLocaleString('es-CL',{maximumFractionDigits:2})} %</span>}</Meta></small>
              {!locked&&doc.lines.length>1&&<B kind="plain" i="trash-2" aria-label={'Eliminar línea '+(i+1)} onClick={()=>patch({lines:doc.lines.filter((x,j)=>j!==i)})}>Quitar</B>}
            </div>
          </div>
        })}</div>
        {visible.lines&&<small className="po-error"><Meta>{visible.lines}</Meta></small>}
        {!locked&&doc.lines.length<100&&(!nc||unselected.length>0)&&<B i="plus" onClick={add}>Agregar línea</B>}
        {!nc&&<div className="po-global">
          <Discounts key={'doc'+locked} values={doc.discounts} locked={locked} update={discounts=>patch({discounts})} errors={visible} prefix="discount"/>
        </div>}
      </Panel>
      {attempted&&Object.keys(errors).length>0&&<p className="po-error" role="alert" tabIndex="-1">{Object.values(errors)[0]}</p>}
      <div className="po-totals">
        <div className="po-metrics" aria-live="polite" aria-atomic="true">
          <div><small><Meta>Neto</Meta></small><b>{money(value.net)}</b></div>
          <div><small><Meta>IVA 19 %</Meta></small><b>{money(value.iva)}</b></div>
          <div><small><Meta>Total</Meta></small><strong>{money(value.total)}</strong></div>
        </div>
        <B type="submit" kind="primary" i="check">Guardar borrador</B>
      </div>
    </form>
  </div>
}
