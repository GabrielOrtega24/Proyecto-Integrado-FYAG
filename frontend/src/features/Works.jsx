import {Meta} from '../ui/base'
import React from 'react';
import { useViewState } from '../ui/ViewState';
import { I, B, Panel, Head, Top, Badge, Notice, Tabs, Empty, Data, Detail, Find, match } from '../ui/base';
import { money, spent, level, transitions, active, code, criticalItems } from '../domain/model.mjs';
import '../ui/works.css';

const services = {'Proyecto eléctrico':'zap', Mantención:'wrench', Climatización:'wind', Mejoras:'fan', Proyecto:'hard-hat', Garantía:'shield-check', Emergencia:'octagon-alert', 'Venta de repuestos':'package'};
function WorksTable({list, go, r, stateKey}) {
  const amounts = r !== 'B';
  return <Data key={stateKey} stateKey={stateKey} caption="Obras de la cuenta" heads={['Obra y cliente', 'Estado', 'Técnico', ...(amounts ? ['Presupuesto', 'Consumo'] : []), 'Ubicación']}
    rows={list.map(w => [
      <button className="entry flex items-center text-left gap-3" onClick={() => go('obras/' + w.id)}>
        <span className="workIcon"><I n={services[w.type] || 'snowflake'} s={19}/></span>
        <span><b>{w.name}</b><small><Meta>{code(w)} | {w.client}</Meta></small><small><Meta>{w.type}</Meta></small></span>
      </button>,
      <Badge>{w.status}</Badge>, w.tech || 'Sin asignar',
      ...(amounts ? [money(w.budget), <Badge tone={level(w.cost, w.budget)}>{spent(w.cost, w.budget)}</Badge>] : []), w.city
    ])} />;
}

export function Alerts({go, alerts, onRead}) {
  if (!alerts.length) return <Empty title="Sin alertas activas">No hay avisos que requieran atención.</Empty>;
  return <div className="workAlerts">
    {alerts.map(([icon,tone,name,desc,to,area],index) =>
      <button key={to+index} onClick={() => {onRead?.(to); go(to)}}>
        <span className={'symbol '+tone}><I n={icon}/></span>
        <span><small><Meta>{area}</Meta></small><b>{name}</b><small><Meta>{desc}</Meta></small></span>
        <I n="chevron-right" s={17}/>
      </button>)}
  </div>;
}

// Five evenly spaced intervals. Scale from the larger of actual costs and budgets.
function chartScale(list) {
  const max = Math.max(1,...list.flatMap(w=>[Number(w.budget)||0, Number(w.cost)||0]));
  const base = 10 ** Math.floor(Math.log10(max / 5));
  const step = base * [1,1.5,2,2.5,3,4,5,6,8,10].find(n=>n * base * 5 >= max);
  const unit = step>=1e6?1e6:step>=1e3?1e3:1;
  return {
    tick:n=>(n*step/unit).toLocaleString('es-CL',{maximumFractionDigits:3}),
    legend:unit===1e6?'Millones':unit===1e3?'Miles':'',
    height:n=>Math.min(100,Math.max(0,100*(n||0)/(step*5)))+'%'
  };
}
function BudgetChart({list,go}) {
  const [selection, select] = React.useState(null);
  const selected = list.find(w=>w.id===selection) || list[0];
  const scale = chartScale(list);
  if (!selected) return <Empty title="Sin obras en proceso">Las obras activas aparecerán aquí.</Empty>;
  return <div className="budgetViz">
    <div className="budgetKey"><span>Presupuesto</span><span>Costo acumulado</span><small><Meta>{scale.legend}</Meta></small></div>
    <div className="budgetPlot">
      {[0,1,2,3,4,5].map(n=><span aria-hidden="true" key={n} className="budgetTick" style={{bottom:n*20+'%'}}><small><Meta>{scale.tick(n)}</Meta></small></span>)}
      {list.map(w=><button key={w.id} aria-pressed={selected.id===w.id}
          aria-label={code(w)+' | '+w.name+'. Presupuesto '+money(w.budget)+', costo '+money(w.cost)}
          onMouseEnter={()=>select(w.id)} onFocus={()=>select(w.id)} onClick={()=>select(w.id)}>
        <i style={{height:scale.height(w.budget)}}/><i style={{height:scale.height(w.cost)}}/>
        <span><strong className="obprefix">OB-</strong>{w.id}</span>
      </button>)}
    </div>
    <div className="budgetReadout">
      <span><b>{selected.name}</b><small><Meta>{money(selected.cost)} de {money(selected.budget)} | {spent(selected.cost,selected.budget)} consumido</Meta></small></span>
      <B kind="link" onClick={()=>go('obras/'+selected.id)}>Abrir obra <I n="arrow-up-right" s={16}/></B>
    </div>
  </div>;
}

function Metrics({ctx,ongoing}) {
  const {stockList,go,list} = ctx;
  const tiles = [
    ['Obras en proceso', ongoing.length, 'briefcase-business', 'blue','obras/activas','De '+list.length+' obras registradas'],
    ['Cobros del mes', money(ctx.user?ctx.summary?.monthlyRevenue:18640000), 'arrow-down-left','green','finanzas',ctx.user?'Cobros registrados':'Clientes | Diciembre'],
    ['Pagos del mes', money(ctx.user?ctx.summary?.monthlyCosts:11320000), 'arrow-up-right','violet','finanzas/pagar',ctx.user?'Pagos registrados':'Proveedores | Diciembre'],
    [ctx.user?'Stock bajo':'Stock crítico',ctx.user?ctx.summary?.lowStockCount:criticalItems(stockList).length,'package-x','amber','inventario/critico',ctx.user?'Stock físico y mínimo':'Disponible ≤ mínimo']
  ];
  return <div className="workMetrics">{tiles.map(([name,value,icon,tone,to,note])=>
    <button key={name} onClick={()=>go(to)} className="panel">
      <span><span className={'symbol '+tone}><I n={icon}/></span>{name}<I n="arrow-up-right" s={16}/></span>
      <strong>{value}</strong><small><Meta>{note}</Meta></small>
    </button>)}
  </div>;
}

export function Dashboard({ctx}) {
  const {r,go,list,open,stockList} = ctx;
  const [chart,setChart] = useViewState('budget.chart',true);
  const ongoing = list.filter(active);
  const top = [...ongoing].sort((a,b)=>(b.cost??-1)-(a.cost??-1)).slice(0,5);
  const movements = [
    ...(ctx.movements||[]).map(m=>[m.id,m.type,m.item,m.folio,(m.qty>0?'+':'')+Number(m.qty).toLocaleString('es-CL')+' '+(stockList.find(x=>x[1]===m.item)?.[7]??'')]),
    ...(!ctx.user?[
    ['K-8042','Despacho','Cable EVA 2,5 mm²','OB-2026-038','−12 m'],
    ['K-8041','Ingreso','Filtro de aire 20 × 20','F-4812','+6 un'],
    ['K-8040','Merma','Válvula de expansión','Daño en recepción','−1 un']
    ]:[])
  ].slice(0,5);
  return <>
    <Head title="Resumen operativo" sub={ctx.user?"Corte al "+new Intl.DateTimeFormat("es-CL",{dateStyle:"long",timeZone:"America/Santiago"}).format(new Date()):"Corte al 13 de diciembre de 2026"}>
      {r==='A' && <B kind="primary" i="plus" onClick={()=>open('Nueva obra')}>Nueva obra</B>}
    </Head>
    <Metrics ctx={ctx} ongoing={ongoing}/>
    <div className="workOverview">
      <Panel>
        <Top title="Presupuesto y costo por obra">
          <B i={chart?'rows-3':'chart-column-big'} kind="plain" aria-label={chart?'Ver cifras en tabla':'Ver gráfico'} onClick={()=>setChart(!chart)}>{chart?'Tabla':'Gráfico'}</B>
        </Top>
        <small className="workCaption"><Meta>{ongoing.length>5?'Las cinco obras en proceso con mayor costo':'Obras en proceso ordenadas por costo acumulado'}</Meta></small>
        {chart?<BudgetChart list={top} go={go}/>:<Data caption="Cifras comparadas" heads={['Obra','Presupuesto','Costo','Consumo']} rows={top.map(w=>[
          <B kind="link" onClick={()=>go('obras/'+w.id)}>{w.name}</B>,money(w.budget),money(w.cost),spent(w.cost,w.budget)
        ])}/>}
      </Panel>
      <Panel>
        <Top title="Requiere atención"><B kind="link" onClick={()=>go('alertas')}>Ver alertas <I n="arrow-right" s={15}/></B></Top>
        <Alerts {...ctx} alerts={ctx.alerts.slice(0,3)}/>
      </Panel>
    </div>
    <Panel>
      <Top title="Últimos movimientos de bodega">
        {r==='A' && <B kind="link" onClick={()=>go('cardex')}>Ver Kardex <I n="arrow-right" s={15}/></B>}
      </Top>
      <Data caption="Últimos movimientos de bodega" heads={['Folio','Tipo','Artículo','Origen o destino','Cantidad']} rows={movements}/>
    </Panel>
  </>;
}

export function Works({ctx}) {
  const {r,list,sub,open,go} = ctx;
  const [q,setQuery] = useViewState('works.search','');
  const [status,setStatus] = useViewState('works.status',sub==='activas'?'En proceso':'Todas');
  const [service,setService] = useViewState('works.service','');
  const work = list.find(w=>w.id===sub);
  if (work) return <File w={work} ctx={ctx}/>;
  if (sub && sub!=='activas') return <Empty title="Obra fuera del ámbito de esta cuenta"><B onClick={()=>go('obras')}>Volver</B></Empty>;
  const filtered = list.filter(w => match([w.name,w.client,w.city,code(w),w.tech,w.supervisor],q)
    && (status==='Todas'||status===w.status) && (!service||service===w.type));
  return <>
    <Head title="Obras" sub={filtered.length+' de '+list.length+' obras visibles para tu perfil'}>
      {'AS'.includes(r) && <B kind="primary" i="plus" onClick={()=>open('Nueva obra')}>Nueva obra</B>}
    </Head>
    <Panel>
      <div className="toolbar workFilters">
        <Find value={q} change={setQuery} label="Buscar obra, código o cliente"/>
        {r!=='B' && <label>Estado<select value={status} onChange={e=>setStatus(e.target.value)}>
          {['Todas','En proceso','Suspendida','Finalizada','Cancelada'].map(s=><option key={s}>{s}</option>)}
        </select></label>}
        <label>Servicio<select value={service} onChange={e=>setService(e.target.value)}>
          <option value="">Todos</option>
          {[...new Set(list.map(w=>w.type))].sort().map(s=><option key={s}>{s}</option>)}
        </select></label>
        {(q||status!=='Todas'||service)&&<B kind="link" onClick={()=>{setService('');setStatus('Todas');setQuery('')}}>Quitar filtros</B>}
      </div>
      {filtered.length?<WorksTable {...ctx} list={filtered} stateKey={JSON.stringify([q,status,service])}/>:<Empty title="Sin obras coincidentes">Prueba otro código, estado o servicio.</Empty>}
    </Panel>
  </>;
}

function localDate(date) {
  if (!date) return '—';
  const d = new Date(date+'T12:00:00');
  return Number.isNaN(d.valueOf())?date:d.toLocaleDateString('es-CL',{day:'numeric',month:'short',year:'numeric'});
}

function Closure({w,ctx}) {
  const checks = [
    [Boolean(w.tech),'Técnico asignado'],
    [Number(w.hours)>0,'Horas registradas'],
    [w.hasCosts,'Costos imputados'],
    [w.signed,'Hoja firmada']
  ];
  const missing = checks.some(([ok])=>!ok);
  return <Panel className="p-5">
    <h2>Requisitos de cierre</h2>
    <div className="workChecks">{checks.map(([ok,label])=>
      <div key={label}>
        <I n={ok?'circle-check':'circle-alert'}/>{label}
        <Badge tone={ok?'green':'amber'}>{ok?'Listo':'Falta'}</Badge>
      </div>)}</div>
    {active(w)&&missing&&<div id="work-blocker"><Notice tone="amber">Cierre bloqueado. Completa los requisitos pendientes antes de finalizar.</Notice></div>}
    {w.status==='Suspendida'&&<Notice>Para finalizar la obra primero hay que reanudarla.</Notice>}
    {active(w)&&'AS'.includes(ctx.r)&&
      <B className="mt-4 w-full" disabled={missing} aria-describedby={missing?'work-blocker':undefined}
        onClick={()=>ctx.open('Cambiar estado', w)}>Finalizar obra</B>}
  </Panel>;
}

function File({w,ctx}) {
  const {r,open,back} = ctx;
  const [savedTab,pick] = useViewState('work.tab','Resumen');
  const closed = ['Finalizada','Cancelada'].includes(w.status);
  const tabs = ['Resumen','Materiales',...('ASC'.includes(r)?['Hojas de servicio']:[]),'Historial',...('AC'.includes(r)?['Bitácora']:[])];
  const tab = tabs.includes(savedTab) ? savedTab : tabs[0];
  const history = [
    ['01 dic',w.supervisor,tab==='Bitácora'?'CREAR_OBRA':'En proceso','Apertura'],
    ...(!w.history?.length && !active(w)?[['10 dic',w.supervisor,w.status,'Cambio documentado']]:[]),
    ...(w.history||[])
  ];
  const dispatches = (ctx.movements||[]).filter(m=>m.folio===code(w)).map(m=>[m.item,Math.abs(m.qty),m.id]);
  if (w.id==='038') dispatches.push(['Cable EVA 2,5 mm²','12 m','K-8042']);
  return <>
    <B kind="link" i="arrow-left" onClick={()=>back('obras')}>Volver</B>
    <Head title={w.name} sub={[code(w),w.client,w.city].join(' | ')}>
      {!closed && 'AFS'.includes(r) && <B i="pencil" onClick={()=>open('Editar obra',w)}>Editar obra</B>}
      {transitions(w.status,r).length>0&&<B kind="primary" onClick={()=>open('Cambiar estado',w)}>{closed?'Reabrir obra':'Cambiar estado'}</B>}
    </Head>
    <div className="flex gap-3 items-center flex-wrap mb-4"><Badge>{w.status}</Badge><span>{w.type}</span></div>
    <Tabs values={tabs} current={tab} onPick={pick}/>
    {tab==='Resumen'?<>
      {r!=='B' && <Panel className="workBudget">
        <h2>Control presupuestario</h2>
        <Detail items={[
          ['Presupuesto',money(w.budget)], ['Costo acumulado',money(w.cost)],
          ['Presupuesto consumido',<Badge tone={level(w.cost,w.budget)}>{spent(w.cost,w.budget)}</Badge>],
          ['Materiales a lista',money(w.materialValue)],
          ['Margen estimado',w.budget&&w.cost!=null?money(w.budget-w.cost):'—']
        ]}/>
      </Panel>}
      <div className="workDetails">
        <Panel className="p-5">
          <h2>Planificación y responsables</h2>
          <Detail items={[
            ['Supervisor',w.supervisor],['Técnico',w.tech||'Sin asignar'],
            ['Inicio planificado',w.startDate!==undefined?localDate(w.startDate):w.end==='—'?'—':'02 dic 2026'],
            ['Término estimado',w.estimatedEndDate!==undefined?localDate(w.estimatedEndDate):w.end],
            ['Fecha de creación',w.createdAt?localDate(w.createdAt):'01 dic 2026'],
            ['Horas registradas',w.hours==null?'—':w.hours.toLocaleString('es-CL')+' h'],
            ['Ubicación',w.city]
          ]}/>
        </Panel>
        <Closure w={w} ctx={ctx}/>
      </div>
    </>:<Panel className="mt-4">
      <Top title={tab}>
        {tab==='Materiales'&&active(w)&&'ABS'.includes(r)&&<B i="truck" onClick={()=>open('Despachar a obra',w)}>Despachar a obra</B>}
      </Top>
      {tab==='Materiales' ? (dispatches.length?<Data key={tab} caption={tab} heads={['Artículo','Cantidad','Movimiento']} rows={dispatches}/>:
        <Empty title={w.hasDispatches?'Sin detalle de movimientos en la muestra':'Sin despachos registrados'}/>)
        :tab==='Hojas de servicio'? (w.signed||w.hours>0?<Data key={tab} caption={tab} heads={['Hoja','Técnico','Recepción']} rows={[
          [<B kind="link" data-row-open="true" onClick={()=>open('Hoja de servicio',w)}>{'HS-'+w.id}</B>,w.tech,<Badge>{w.signed?'Firmada':'Pendiente de firma'}</Badge>]
        ]}/>:<Empty title="Sin hojas para esta obra"/>)
        :<Data key={tab} caption={tab} heads={['Fecha','Responsable',tab==='Bitácora'?'Evento':'Estado','Motivo']} rows={history}/>}
    </Panel>}
  </>;
}
