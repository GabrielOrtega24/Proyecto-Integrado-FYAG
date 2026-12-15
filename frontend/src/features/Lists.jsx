import {Meta} from '../ui/base'
import React from 'react'
import { useViewState } from '../ui/ViewState'
import { I, B, Panel, Head, Badge, Notice, Tabs, Data, Empty, Find, match } from '../ui/base'
import { roles, person, sections, money, criticalItems } from '../domain/model.mjs'
import '../ui/lists.css'

const subtabs = {
  inventario: ['Artículos'],
  cardex: ['Movimientos', 'Reversas'],
  finanzas: ['Por cobrar', 'Por pagar'],
  maestros: ['Clientes', 'Proveedores', 'Contactos']
}
const reports = [
  ['Operativo', 'Obras, responsables y servicios realizados.', 'briefcase-business'],
  ['Financiero', 'Cobros de clientes y pagos a proveedores.', 'wallet'],
  ['Mermas', 'Mermas y ajustes de inventario por artículo.', 'package-x'],
  ['Cuadraturas', 'Conteos cerrados y movimientos de ajuste.', 'clipboard-check'],
  ['Rentabilidad', 'Presupuesto, costo y margen estimado de cada obra.', 'chart-column-big']
]
const directory = {
  Clientes: [['Frutícola Las Palmas', '76.000.001-9', 'Chillán'], ['Agrícola El Roble', '76.000.002-7', 'San Carlos']],
  Proveedores: [['Frío Sur', '76.000.003-5', 'Chillán'], ['Repuestos Ñuble', '76.000.004-3', 'Chillán']],
  Contactos: [['Javiera Lagos', 'Frutícola Las Palmas', 'Proyectos'], ['Manuel Vidal', 'Frío Sur', 'Ventas']]
}
const baseMovements = [
  {id:'K-8042', type:'Despacho', item:'Cable EVA 2,5 mm²', folio:'OB-2026-038', qty:-12},
  {id:'K-8041', type:'Ingreso', item:'Filtro de aire 20 × 20', folio:'F-4812', qty:6},
  {id:'K-8040', type:'Merma', item:'Válvula de expansión', folio:'Daño en recepción', qty:-1}
]
const num = n => Number(n).toLocaleString('es-CL', { maximumFractionDigits: 2 })
const units = (value, u) => value == null ? '—' : num(value) + ' ' + u
const signed = n => (n > 0 ? '+' : '') + num(n)
function startQuery(sub='') {
  const raw = sub.match(/^(sku|buscar)-(.+)$/)?.[2] || ''
  try { return decodeURIComponent(raw) } catch { return raw }
}
function AlertsView({ctx}) {
  const [show, setShow] = useViewState('alerts.read', 'Todas')
  const { notifications=[], markRead, go, open } = ctx
  const unread = notifications.filter(n => !n.read)
  const list = show === 'Todas' ? notifications : unread
  return <div className="fy-lists fy-narrow">
    <Head title="Alertas" sub="Revisa cada aviso en la sección que lo originó.">
      <B i="mail" onClick={() => open('Enviar resumen')}>Enviar resumen</B>
    </Head>
    <Tabs values={['Todas','Sin leer']} label='Estado de lectura' current={show} onPick={setShow}/>
    <Panel className="mt-4">
      {list.map(n => <div key={n.id} className="fy-alert-row">
        <button data-row-open="true" className="fy-alert-link" onClick={() => {markRead(n.id); go(n.to)}}>
          <span className={'symbol '+(n.read?'neutral':'blue')}><I n="bell"/></span>
          <span>
            <b>{n.title}</b>
            <small><Meta>{n.detail}</Meta></small>
            <small><Meta>{n.date}</Meta></small>
          </span>
          <I n="chevron-right"/>
        </button>
        <div className="fy-inline">
          <Badge tone={n.read?'neutral':'blue'}>{n.read?'Leída':'Sin leer'}</Badge>
          {!n.read&&<B kind="link" aria-label={'Marcar como leída | '+n.title} onClick={()=>markRead(n.id)}>Marcar como leída</B>}
        </div>
      </div>)}
      {!list.length&&<Empty title={show==='Todas'?'Sin alertas':'Estás al día'}>No hay avisos pendientes de revisar.</Empty>}
    </Panel>
    <div className="fy-receivable"><div><b>Cobranza pendiente</b><small><Meta>Agrícola Santa Inés | 12 días de antigüedad</Meta></small></div><strong>{money(600000)}</strong><B onClick={()=>go('finanzas')}>Ver cuenta</B></div>
  </div>
}

function ReportsView({open}){
  return <div className="fy-lists">
    <Head title="Reportes" sub="Revisa el contenido de cada informe y elige los filtros antes de exportar."/>
    <div className="fy-reports">
      {reports.map(([name, description, icon])=><Panel className="fy-report" key={name}>
        <span className="symbol blue"><I n={icon}/></span>
        <h2>{name}</h2><p>{description}</p>
        <B i="file-search" onClick={()=>open('Preparar reporte', name)}>Preparar reporte</B>
      </Panel>)}
    </div>
  </div>
}

function Summary({items}) {
  return <dl className="fy-summary">{items.map(([label,value])=><div key={label}>
    <dt>{label}</dt><dd>{value}</dd>
  </div>)}</dl>
}

function CountRow({snapshot, current, r, stockList, open}) {
  const {qty, closed, adjusted, expected=4, id='IF-012'}=snapshot
  const article=stockList[0]
  const diff=qty == null?null:Math.round((qty-expected)*100)/100
  const changed=closed && !adjusted && diff && Number(article[4])!==Number(expected)
  let action='—'
  if (current && r==='B' && !closed) action=<B i="clipboard-pen" onClick={()=>open('Registrar conteo')}>Registrar conteo</B>
  else if(adjusted) action='Regularizado'
  else if(closed && !diff) action='Sin diferencias'
  else if(changed) action='Requiere nuevo conteo'
  else if(current && r==='A' && closed && diff) action=<B onClick={()=>open('Aprobar ajuste')}>Aprobar ajuste</B>
  else if(closed && diff) action=current?'Pendiente de aprobación':'Verificar acta vigente'
  const state=adjusted?'Ajustado':closed?'Cerrado':'Abierto'
  return {
    fields:[id, article[1],article[0],state], tag:state,
    cells:[id,article[1],units(expected,article[7]),units(qty,article[7]),
      diff==null?'—':signed(diff),<Badge tone={closed&&diff&&!adjusted?'amber':closed?'green':'blue'}>{state}</Badge>,action]
  }
}

export function Lists({ctx}){
  const {page,r,sub,open,go,list,stockList:inv,count,adjusted,movements=[],pastCounts=[]}=ctx
  const tabChoices=subtabs[page]
  const defaultTab=sub==='pagar'?'Por pagar':tabChoices?.find(t=>t.toLowerCase()===sub?.split('~')[0])||tabChoices?.[0]
  const [tab,setTab]=useViewState('list.tab',defaultTab)
  // Los accesos directos precargan filtros solo en la pestaña que los originó.
  const [perTab,saveFilters]=useViewState('list.filters',()=>({
    [defaultTab||page]:{search:startQuery(sub?.split('~').at(-1)),tag:sub==='critico'?'Crítico':''}
  }))
  const current=tab||page
  const {search='',tag='',category=''}=perTab[current]||{}
  function changeFilter(values){
    saveFilters(prev=>({...prev,[current]:{...prev[current],...values}}))
  }
  const query=search=>changeFilter({search})
  const setTag=tag=>changeFilter({tag})
  const group=category=>changeFilter({category})
  function reset(){changeFilter({search:'',tag:'',category:''})}
  const tableState=JSON.stringify([current,search,tag,category])
  const can= 'AF'.includes(r), ops='AB'.includes(r)
  const title=sections.find(s=>s[1]===page)?.[2]||'Listado'
  const view=(label,arg,display=label)=><B kind="link" data-row-open="true" onClick={()=>open(label,arg)}>{display}</B>
  const action=(label,arg)=><B onClick={()=>open(label,arg)}>{label}</B>
  const dispatch=<B i="truck" kind="primary" onClick={()=>open('Despachar a obra')}>Despachar a obra</B>
  let subtext, heads, rows=[], controls, create, note, summary, facet, hint
  const inventory=page==='inventario'&&tab==='Artículos'
  const categories=[...new Set(inv.map(x=>x[2]))]
  switch(page){
    case 'alertas': return <AlertsView ctx={ctx}/>
    case 'reportes': return <ReportsView open={open}/>
    case 'inventario':
      subtext='Las alertas usan las existencias disponibles después de descontar lo comprometido.'
      if(inventory){
        controls=<><B i="boxes" onClick={()=>go('inventario/catalogo')}>Mantención de catálogo</B>{ops&&dispatch}</>
        hint='Buscar por nombre, SKU o ubicación'
        heads=['Artículo','Ubicación','Físico','Comprometido','Disponible','Mínimo','Nivel']
        summary=[['Artículos',inv.length],['En nivel crítico',criticalItems(inv).length],['Sin disponibilidad',inv.filter(a=>a[4]-a[5]<=0).length]]
        rows=inv.map(a=>{
          const [sku,name,cat,loc,f,c,min,u]=a
          const available=Number((f-c).toFixed(2))
          const state=available<=min?'Crítico':available<=min*1.5?'Bajo':'Normal'
          return {
            fields:[...a,available,state],tag:state, category:cat,
            cells:[
              <button className="entry text-left" onClick={()=>open('Ficha de artículo',a)}>
                <b>{name}</b><small><Meta>{sku} | {cat}</Meta></small>
              </button>,
              loc, units(f,u),units(c,u),<b>{units(available,u)}</b>,units(min,u),<Badge>{state}</Badge>
            ]
          }
        })
      }else{
        if(ops) create='Nueva categoría'
        subtext='Clasificación técnica del catálogo de artículos.'
        heads=['Categoría','Cantidad de artículos','Estado',...(ops?['Acciones']:[])]
        rows=categories.map(cat=>({fields:[cat,'Activo'],cells:[cat,inv.filter(a=>a[2]===cat).length,<Badge>Activo</Badge>,...(ops?[view('Editar categoría',cat)]:[])]}))
      }
      break
    case 'cardex':
      if(tab==='Movimientos'){
        if(ops){controls=dispatch; create='Movimiento especial'}
        subtext='Cada movimiento conserva su origen. Las correcciones se registran por separado.'
        heads=['Folio','Tipo','Artículo','Origen o destino','Cantidad',...(ops?['Acciones']:[])]
        facet='Tipo de movimiento'
        hint='Buscar folio, artículo u obra'
        rows=[...movements,...baseMovements].map(({id,type,item,folio,qty})=>{
          const a=inv.find(x=>x[1]===item)
          const correction=id==='K-8040'?<B kind="link" onClick={()=>{saveFilters(prev=>({...prev,Reversas:{}}));setTab('Reversas')}}>Reversa pendiente</B>:action('Solicitar reversa',id)
          return {fields:[id,type,item,a?.[0],folio,qty],tag:type,cells:[
            id,type,item,folio,signed(qty)+(a?' '+a[7]:''),...(ops?[correction]:[])
          ]}
        })
      }else{
        subtext='Las solicitudes pendientes conservan el saldo hasta que Administración General resuelva.'
        heads=['Solicitud','Movimiento','Solicitante','Motivo','Estado',...(r==='A'?['Acciones']:[])]
        rows=[{fields:['RV-016','K-8040',person.B,'Cantidad incorrecta','Pendiente'],cells:[
          'RV-016','K-8040',person.B,'Cantidad incorrecta',<Badge>Pendiente</Badge>,...(r==='A'?[action('Resolver reversa','RV-016')]:[])
        ]}]
      }
      break
    case 'cuadraturas':
      subtext='Cada línea conserva el saldo físico observado al comenzar su conteo.'
      heads=['Acta','Artículo','Esperado','Contado','Diferencia','Estado','Acciones']
      if(r==='B'){
        if(count.closed) create='Abrir conteo'
        else controls=<B i="clipboard-check" disabled={count.qty==null} onClick={()=>open('Cerrar conteo')}>Cerrar conteo</B>
      }
      rows=[
        CountRow({snapshot:{...count,adjusted},current:true,r,stockList:inv,open}),
        ...pastCounts.map(snapshot=>CountRow({snapshot,current:false,r,stockList:inv,open})),
        {fields:['IF-011','Filtro de aire 20 × 20','Cerrado'],tag:'Cerrado',
          cells:['IF-011','Filtro de aire 20 × 20','6 un','6 un','0',<Badge>Cerrado</Badge>,'Sin diferencias']}
      ]
      note=r==='B'?(count.qty==null?'Registra al menos un artículo para cerrar. Si no encontraste unidades, ingresa cero.':'El cierre conserva la evidencia del conteo. Solo Administración General puede aprobar el ajuste.'):'Aprueba las diferencias de cada artículo por separado. Si cambió el saldo desde la captura, solicita un nuevo conteo.'
      break
    case 'presupuestos': {
      subtext='Compara el neto y el margen esperado antes de emitir cada presupuesto.'
      if(can) create='Nuevo presupuesto'
      heads=['Folio','Cliente','Neto','Margen esperado','Estado','Acciones']
      facet='Estado'
      const quotes=[
        ...ctx.quotes.map(x=>[x.folio,x.w.client,money(x.net),x.margin+' %','Borrador']),
        ['P-114','Agrícola El Roble','$9.500.000','22 %','Borrador'],
        ['P-113','Frutícola Las Palmas','$4.190.000','25 %','Pendiente'],
        ['P-112','Exportadora Andina','$8.000.000','18 %','Aprobado']
      ]
      rows=quotes.map(x=>({fields:x,tag:x[4],cells:[
        ...x.slice(0,4),<Badge>{x[4]}</Badge>,
        <div className="fy-inline">
          {view('Ver presupuesto',x,'Ver detalle')}
          {x[4]==='Borrador'&&can&&action('Emitir',x)}
          {x[4]==='Pendiente'&&r==='A'&&action('Resolver',x)}
          {x[4]==='Aprobado'&&'AS'.includes(r)&&action('Nueva obra',{quote:x[0]})}
        </div>
      ]}))
      break
    }
    case 'finanzas': {
      const pay=tab==='Por pagar'
      subtext=pay?'Facturas de proveedores ordenadas por vencimiento.':'Cobros de obras finalizadas. La antigüedad indica los días desde la creación de la obra.'
      heads=[pay?'Factura':'Obra',pay?'Proveedor':'Cliente',pay?'Vencimiento':'Antigüedad','Total','Abonado','Saldo',...(can?['Acciones']:[])]
      const accounts=pay?[
        ['F-4812','Repuestos Ñuble','15 dic 2026',1428000,0],
        ['F-4773','Frío Sur','21 dic 2026',2600000,500000]
      ]:[['OB-2026-032','Agrícola Santa Inés','12 días',850000,250000]]
      const total=accounts.reduce((sum,x)=>sum+x[3],0), paid=accounts.reduce((sum,x)=>sum+x[4],0)
      summary=[['Total registrado',money(total)],['Abonos',money(paid)],[pay?'Por pagar':'Por cobrar',money(total-paid)]]
      rows=accounts.map(x=>({fields:[...x,money(x[3]),money(x[4]),money(x[3]-x[4])],cells:[
        ...x.slice(0,3),money(x[3]),money(x[4]),<b>{money(x[3]-x[4])}</b>,...(can?[action(pay?'Registrar pago':'Registrar abono',x)]:[])
      ]}))
      note=pay?'La fecha de vencimiento corresponde a la factura de cada proveedor.':'Las cuentas por cobrar no tienen un vencimiento registrado. La antigüedad no indica atraso.'
      break
    }
    case 'maestros':
      subtext='Consulta los datos comerciales o selecciona una ficha para editarla.'
      create={Clientes:'Nuevo cliente',Proveedores:'Nuevo proveedor',Contactos:'Nuevo contacto'}[tab]
      heads=tab==='Contactos'?['Nombre','Entidad','Área','Estado','Acciones']:['Razón social','RUT','Ciudad','Estado','Acciones']
      facet=heads[2]
      rows=directory[tab].map(x=>({fields:[...x,'Activo'],tag:x[2],cells:[...x,<Badge>Activo</Badge>,view(create.replace('Nuevo','Editar'),x)]}))
      break
    case 'usuarios':
      subtext='Una cuenta por persona. El perfil determina sus permisos de acceso.'
      create='Nuevo usuario'
      heads=['Nombre','Perfil','Estado','Acciones']
      facet='Perfil'
      rows=Object.entries(roles).map(([key,name])=>({fields:[person[key],name,'Activo'],tag:name,cells:[
        person[key],name,<Badge>Activo</Badge>,view('Editar usuario',[person[key],name])
      ]}))
      break
    case 'hojas':
      subtext='Comprueba la recepción de cada visita y revisa los consumos y evidencias.'
      heads=['Hoja','Obra','Técnico','Recepción','Acciones']
      facet='Recepción'
      rows=list.filter(w=>w.signed||w.hours>0).map(w=>{
        const state=w.signed?'Firmada':'Pendiente de firma'
        const folio='HS-'+w.id
        return {fields:[folio,w.name,'OB-2026-'+w.id,w.tech,state],tag:state,cells:[
          folio,w.name,w.tech,<Badge>{state}</Badge>,view('Hoja de servicio',w,'Ver hoja')
        ]}
      })
      break
    case 'incidencias': {
      subtext='Consumos recibidos desde terreno que excedieron el saldo disponible al sincronizar.'
      heads=['Hoja','Obra','Artículo','Cantidad informada','Estado','Acciones']
      const lines=ctx.queue.filter(x=>x.conflict?.length&&(r!=='S'||list.some(w=>w.id===x.w.id))).flatMap(x=>
        x.conflict.map(line=>({folio:x.id,work:x.w.name,sku:line.sku,reported:line.qty,available:line.available})))
      if(list.some(w=>w.id==='038')) lines.push({folio:'HS-038',work:'Cámara de frío N° 3',sku:'REF-014',reported:6,available:3})
      rows=lines.map(line=>{
        const a=inv.find(x=>x[0]===line.sku)
        const detail={...line,name:a?.[1]||line.sku,unit:a?.[7]||'un'}
        return {
          fields:[line.folio,line.work,line.sku,detail.name,line.reported,'Pendiente'],
          cells:[line.folio,line.work,detail.name,units(line.reported,detail.unit),<Badge>Pendiente</Badge>,
            <div className="fy-inline">
              {view('Ver discrepancia',detail)}
              {r!=='C'&&<B kind="link" onClick={()=>go('inventario/sku-'+line.sku)}>Consultar stock</B>}
            </div>]
        }
      })
      note='La hoja ya se recibió. El stock confirmado de estas líneas se mantiene mientras Bodega contrasta el consumo con el saldo y los despachos. Evita reenviar la hoja.'
      break
    }
    case 'bitacora':
      subtext='Historial de solo lectura. Selecciona un evento para comparar los valores.'
      heads=['Fecha y hora','Usuario','Acción','Registro','Detalle']
      facet='Usuario'
      rows=[
        ['13 dic | 10:42',person.A,'Actualizar obra','OB-2026-038'],
        ['12 dic | 16:25',person.B,'Cerrar conteo','IF-011'],
        ['10 dic | 09:15',person.F,'Confirmar factura','F-4812']
      ].map(x=>({fields:x,tag:x[1],cells:[...x,view('Comparar cambios',x)]}))
      break
    default: return <Empty title="Vista no disponible"/>
  }

  const terms=search.trim().split(/\s+/).filter(Boolean)
  const matches=rows.filter(row=>
    (!tag||row.tag===tag)&&(!category||row.category===category)&&terms.every(term=>match(row.fields,term))
  )
  const filters=[...new Set(rows.map(row=>row.tag).filter(Boolean))]
  const narrow=['usuarios','incidencias','maestros','bitacora'].includes(page)||tab==='Categorías'
  const filtered=!!(search||tag||category)

  return <div className={'fy-lists'+(narrow?' fy-narrow':'')}>
    <Head title={title} sub={subtext}>
      {create&&<B kind={controls?'':'primary'} i="plus" onClick={()=>open(create,tab)}>{create}</B>}
      {controls}
    </Head>
    {tabChoices&&<Tabs values={tabChoices} label={title} current={tab} onPick={setTab}/>}
    <div>
    {summary&&<Summary items={summary}/>}
    <Panel className="mt-4">
      <div className="fy-filters">
        <Find value={search} change={query} label={hint||'Buscar en '+(tab||title).toLowerCase()}/>
        {inventory&&<>
          <select aria-label="Categoría de artículo" value={category} onChange={e=>group(e.target.value)}>
            <option value="">Todas las categorías</option>
            {categories.map(x=><option key={x}>{x}</option>)}
          </select>
          <B aria-pressed={tag==='Crítico'} i="list-filter" onClick={()=>setTag(tag?'':'Crítico')}>Solo críticos</B>
        </>}
        {facet&&filters.length>1&&<select value={tag} aria-label={facet} onChange={e=>setTag(e.target.value)}>
          <option value="">{facet} | Todos</option>
          {filters.map(x=><option key={x}>{x}</option>)}
        </select>}
        {filtered&&<B i="x" kind="link" onClick={reset}>Limpiar filtros</B>}
        <small role="status"><Meta>{filtered?matches.length+' de '+rows.length:rows.length+(rows.length===1?' registro':' registros')}</Meta></small>
      </div>
      {matches.length?<Data key={tableState} stateKey={tableState} heads={heads} rows={matches.map(x=>x.cells)} caption={tab||title}/>:<Empty title={filtered?'No hay coincidencias':'Sin registros'}>
        {filtered?<p>Comprueba el texto de búsqueda o limpia los filtros.</p>:<p>Aquí aparecerán los registros de {(tab||title).toLowerCase()} disponibles para tu cuenta.</p>}
      </Empty>}
    </Panel>
    {note&&<div className="mt-4"><Notice>{note}</Notice></div>}
    </div>
  </div>
}
