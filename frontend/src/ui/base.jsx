import React, { useEffect, useRef } from 'react';
import {useViewState} from './ViewState'
import paths from './icons.json';
export function Meta({children}) {
 return React.Children.map(children,child=>{
   if(typeof child==='string')return child.split(/(\s\|\s)/g).map((part,i)=>/\s\|\s/.test(part)?<span key={i} className="meta-separator" aria-hidden="true"> | </span>:part)
   if(React.isValidElement(child)&&typeof child.type==='string'&&child.props.children!=null&&!['option','select','svg','textarea'].includes(child.type))
     return React.cloneElement(child,{},<Meta>{child.props.children}</Meta>)
   return child
 })
}
export function I({
  n,
  s = 18
}) {
  return <svg aria-hidden="true" width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="shrink-0">
      {(paths[n] || paths.info).map(([tag, p], i) => React.createElement(tag, {
      ...p,
      key: i
    }))}
    </svg>;
}
export function Brand() {
  return <div className="brand flex items-center gap-3">
      <svg aria-hidden="true" width="36" height="39" viewBox="0 0 40 42" fill="none">
        {[0, 60, 120, 180, 240, 300].map((r, i) => <path key={r} transform={'rotate(' + r + ' 20 21)'} fill={['#1352b7', '#0d75d6', '#009ab6', '#00abc1', '#398df4', '#215bcd'][i]} d="M16 16V4L20 1L24 4V10L19 13V18Z" />)}
      </svg>
      <div><strong>FYAG</strong><small>Frío y Agroindustria</small></div>
    </div>;
}
export function B({
  i,
  children,
  kind = '',
  className = '',
  ...p
}) {
  return <button type="button" className={'btn ' + kind + ' ' + className} {...p}>
      {i && <I n={i} />}
      {children}
    </button>;
}
export function Panel({
  children,
  className = ''
}) {
  return <section className={'panel bg-white rounded-panel ' + className}>{children}</section>;
}
export function Head({
  title,
  sub,
  children
}) {
  return <div className="heading flex items-center justify-between flex-wrap gap-3">
      <div><h1 tabIndex="-1"><Meta>{title}</Meta></h1>{sub && <p><Meta>{sub}</Meta></p>}</div>
      <div className="flex items-center gap-2 flex-wrap">{children}</div>
    </div>;
}
export function Top({
  title,
  children
}) {
  return <div className="top flex justify-between items-center gap-2 flex-wrap"><h2><Meta>{title}</Meta></h2>{children}</div>;
}
export function Badge({
  children,
  tone
}) {
  let t = String(children);
  return <span className={'badge ' + (tone || (/Finalizada|Activo|Firmada|Aprobado|Confirmad|Recibida|En línea|Normal|Cerrado|Pagada/.test(t) ? 'green' : /En proceso|Abierto|Emitido/.test(t) ? 'blue' : /Pendiente|Bajo|Suspendida|Sin conexión|Falta/.test(t) ? 'amber' : /Cancelada|Crítico|Vencida|Rechazado/.test(t) ? 'red' : 'neutral'))}>
      {children}
    </span>;
}
export function Notice({
  children,
  tone = 'blue'
}) {
  return <div role={tone==='red'?undefined:'status'} className={'notice flex gap-3 items-start ' + tone}>
      <I n={tone === 'green' ? 'circle-check' : tone === 'red' ? 'triangle-alert' : 'info'} />
      <div><Meta>{children}</Meta></div>
    </div>;
}
export function Field({
  label,
  options,
  wide,
  ...p
}) {
  return <label className={'field ' + (wide ? 'wide' : '')}>
      <span>{label}{p.required ? ' *' : ''}</span>
      {options ? <select {...p}>{options.map(x => <option key={x}>{x}</option>)}</select> : <input {...p} />}
    </label>;
}
export function Tabs({values,current,onPick,label='Secciones'}) {
  const id = React.useId(), ref=useRef()
  const selected=values.indexOf(current)
  React.useLayoutEffect(()=>{
    const panel = ref.current.nextElementSibling
    if(!panel) return
    panel.setAttribute('role','tabpanel')
    panel.id=id+'panel'
    panel.setAttribute('aria-labelledby',id+selected)
    panel.tabIndex=0
  })
  function key(e,i){
    const dest={ArrowLeft:(i+values.length-1)%values.length,ArrowRight:(i+1)%values.length,Home:0,End:values.length-1}[e.key]
    if(dest==null)return
    e.preventDefault()
    ref.current.children[dest].focus()
    onPick(values[dest])
  }
  return <div ref={ref} className="tabs flex gap-1 flex-wrap" role="tablist" aria-label={label}>
    {values.map((v,i)=><button type="button" role="tab" id={id+i} aria-controls={id+'panel'} aria-selected={current===v} tabIndex={current===v?0:-1} key={v} onKeyDown={e=>key(e,i)} onClick={()=>onPick(v)}>{v}</button>)}
  </div>
}
export function Empty({
  title = 'Sin resultados',
  children
}) {
  return <div role="status" className="empty text-center"><I n="file-search" s={30} /><h3>{title}</h3>{children}</div>;
}
function plain(cell){
 if(Array.isArray(cell))return cell.map(plain).join(' ')
 return React.isValidElement(cell)?plain(cell.props.children):String(cell??'')
}
const numberHead=/cantidad|saldo|disponible|comprometido|mínimo|físico|esperado|contado|diferencia|monto|total|pagado|abonado|neto|precio|costo|margen|presupuesto|^uso|horas|valor|importe|^iva|^pmp|consumo/i
function scalar(cell){
 const n=plain(cell).replace('−','-').replace(/[^0-9,-]/g,'').replace(',','.')
 return n ? Number(n): -Infinity
}
export function Data(props) {
 const id=JSON.stringify([props.caption,props.stateKey,props.heads.map(plain)])
 return <TableView {...props} key={id} tableId={id}/>
}
function TableView({heads,rows,caption,staticRows=false,tableId}) {
 const [sort,setSort]=useViewState('sort:'+tableId,null),[page,jump]=useViewState('page:'+tableId,0)
 const limit=staticRows?Infinity:8
 const visible=Math.max(0,Math.min(page,Math.ceil(rows.length/limit)-1))
 const ordered=sort?rows.slice().sort((a,b)=>{
   const {index:i,dir}=sort
   return dir*(numberHead.test(heads[i])?scalar(a[i])-scalar(b[i]):plain(a[i]).localeCompare(plain(b[i]),'es',{numeric:true}))
 }):rows
 const part=staticRows?rows:ordered.slice(visible*limit,(visible+1)*limit)
 function activate(e){
    if(e.target.closest('button,a,label,select,textarea,input')||window.getSelection()?.toString())return
    e.currentTarget.querySelector('button.entry,button[data-row-open=true]')?.click()
 }
 return !rows.length?<Empty>Revisa los filtros o cambia la búsqueda.</Empty>:<>
 <div className="data"><table aria-label={caption||heads.join(', ')}>
  <thead><tr>{heads.map((x,i)=>{
   const can=x&&!staticRows&&x!=='Acciones',active=sort?.index===i
   return <th key={i} scope="col" className={numberHead.test(x)?'numeric':''} aria-sort={active?(sort.dir===1?'ascending':'descending'):undefined}>{can?<button type="button" onClick={()=>{jump(0);setSort({index:i,dir:active?-sort.dir:1})}}>{x}{active?<span aria-hidden="true">{sort.dir===1?' ↑':' ↓'}</span>:<I n="chevrons-up-down" s={13}/>}</button>:x}</th>
  })}</tr></thead>
  <tbody>{part.map((row,i)=><tr key={i} onClick={staticRows?undefined:activate}>{row.map((x,j)=><td key={j} className={numberHead.test(heads[j])?'numeric':''} data-label={heads[j]}>{x}</td>)}</tr>)}</tbody>
 </table></div>
 {rows.length>limit&&<div className="paging flex gap-3 items-center"><small aria-live="polite">{visible*limit+1}–{visible*limit+part.length} de {rows.length}</small><B i="chevron-left" aria-label="Página anterior" disabled={!visible} onClick={()=>jump(visible-1)}/><B i="chevron-right" aria-label="Página siguiente" disabled={(visible+1)*limit>=rows.length} onClick={()=>jump(visible+1)}/></div>}
 </>
}
export function Dialog({
  title,
  close,
  drawer=false,
  children
}) {
  const ref = useRef(), titleId=React.useId();
  React.useLayoutEffect(() => {
    const el = ref.current;
    el.showModal();
    el.querySelector('[autofocus],.cmdinput')?.focus();
    return () => el.close();
  }, []);
  return <dialog ref={ref} className={drawer?'drawer':''} onCancel={e=>{e.preventDefault();close()}} aria-labelledby={titleId}>
      <div className="flex items-center justify-between mb-4">
        <h2 id={titleId}><Meta>{title}</Meta></h2>
        <B kind="plain" i="x" aria-label="Cerrar" onClick={close} />
      </div>
      {children}
    </dialog>;
}
export function Detail({
  items
}) {
  return <dl className="detail">{items.map(([a, b]) => <div key={a}><dt>{a}</dt><dd><Meta>{b ?? '—'}</Meta></dd></div>)}</dl>;
}
export function Find({
  value,
  change,
  label = 'Buscar en la lista'
}) {
  return <label className="find flex items-center gap-2">
      <I n="search" s={16} />
      <input aria-label={label} placeholder={label} value={value} onChange={e => change(e.target.value)} />
    </label>;
}
export const match = (row, q) => row.join(' ').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').includes(q.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''));