import {Meta} from '../ui/base'
import React, { useState, useEffect, useRef } from 'react';
import { I, B, Panel, Head, Badge, Notice, Field, Empty, Dialog } from '../ui/base';
import { person, rows, stock, active, code } from '../domain/model.mjs';
import '../ui/field.css';

// Only demonstration drafts in this tab. A signed delivery is never reused after editing.
const drafts = new Map();
const keyFor = (id,request) => [person.T, id, request ? 'rq' : 'hs'].join('/');
const steps = ['Diagnóstico', 'Materiales', 'Firma'];
const questions = ['¿Ventilación operativa?', '¿Sellos en buen estado?'];
const time = () => new Date().toLocaleTimeString('es-CL',{hour:'2-digit',minute:'2-digit'});
const decimal = x => /^\d{1,10}([,.]\d{1,2})?$/.test(x) && Number(x.replace(',','.')) > 0;
import {validRut} from '../domain/rut.mjs'

function Signature({onSign,locked,onBlocked}) {
  const down = useRef(null);
  function draw(e) {
    if(locked) {if(e.type==='pointerdown')onBlocked();return}
    const el = e.currentTarget, ctx = el.getContext('2d'), rect = el.getBoundingClientRect();
    const x=(e.clientX-rect.left)*el.width/rect.width, y=(e.clientY-rect.top)*el.height/rect.height;
    if (e.type==='pointerdown') {
      el.setPointerCapture(e.pointerId);
      down.current=e.pointerId;
      ctx.beginPath();
      ctx.moveTo(x,y);
    } else if (down.current===e.pointerId) {
      ctx.lineWidth=4;
      ctx.strokeStyle='#10263d';
      ctx.lineCap='round';
      ctx.lineTo(x,y);
      ctx.stroke();
      onSign();
    }
  }
  return <canvas width="720" height="306" aria-disabled={locked} aria-label="Firma de muestra" onPointerDown={draw}
    onPointerMove={draw} onLostPointerCapture={()=>{down.current=null}} />;
}

function Outbox({ctx}) {
  const {queue,setQueue,offline,go,stockList=stock} = ctx;
  const pending = queue.filter(x=>x.phase<2);
  const [announcement,announce] = useState('');
  function retry(x){
    if(offline) return;
    const needsProof=x.type!=='Requerimiento' && (x.photo||x.type==='Entrega firmada');
    const phase = x.phase===0 && needsProof ? 1 : 2;
    // Simulate RN-19 at acknowledgement time; keep the result stable on later evidence uploads.
    const conflict=x.phase===0 ? (x.lines||[]).filter(line=>{
      const article=stockList.find(a=>a[0]===line.sku);
      return article && line.qty > article[4]-article[5];
    }) : x.conflict;
    setQueue(old=>old.map(y=>y.uuid===x.uuid && y.phase===x.phase ? {...y, phase, conflict, receipt:time()} : y));
    announce(x.id+(phase===1?' | Hoja recibida. Envía las evidencias.':' | Envío completo.'));
  }
  return <div className="ft">
    <Head title="Envíos" sub={pending.length+' pendientes | '+(queue.length-pending.length)+' recibidos'} />
    <p className="ft-note">Demostración en memoria. Recargar la página elimina los registros.</p>
    <div role="status" className="ft-sr">{announcement}</div>
    {!queue.length && <Panel><Empty title="Sin envíos pendientes">
      <p>Aquí podrás retomar las hojas y solicitudes que guardes sin conexión.</p>
      <B className="mt-4" onClick={()=>go('terreno')}>Ir a mis obras</B>
    </Empty></Panel>}
    <div className="ft-stack">{[...pending,...queue.filter(x=>x.phase===2)].map(x=>{
      const req=x.type==='Requerimiento';
      return <Panel key={x.id} className="ft-card ft-stack">
        <div className="ft-line"><b><Meta>{x.id} | {x.type}</Meta></b><small><Meta>{x.created}</Meta></small></div>
        <h2>{x.w.name}</h2>
        <div><Meta>{x.details}</Meta></div>
        <Notice tone={x.phase===0?'amber':x.phase===1?'blue':'green'}>
          {x.phase===0?'Guardado en este dispositivo | pendiente de envío':x.phase===1?'Hoja recibida | faltan evidencias':(req?'Recibido para cotizar':x.type==='Avance'?'Avance recibido | sin firma':'Entrega y evidencias recibidas')+' | '+x.receipt}
        </Notice>
        {!!x.conflict?.length && <Notice tone="amber">Consumo pendiente de validación por Bodega | {x.conflict.map(l=>l.sku).join(', ')}. No vuelvas a enviar la hoja.</Notice>}
        {x.phase<2&&<B kind="primary" disabled={offline} i="cloud-upload" onClick={()=>retry(x)}>
          {offline?'Esperando conexión':x.phase===1?'Enviar evidencias':x.wasOffline?'Reintentar envío':'Enviar ahora'}
        </B>}
        <details><summary>Seguimiento</summary>
          <small><Meta>Identificador de envío | {x.uuid}</Meta></small>
          <small><Meta>{x.phase===0?'Sin acuse del servidor':'Acuse de demostración | '+x.receipt}</Meta></small>
          {x.photo && <small><Meta>Foto de muestra WebP | {x.phase===2?'recibida':'pendiente'}</Meta></small>}
          {x.type==='Entrega firmada'&&<small><Meta>Firma de muestra PNG | {x.phase===2?'recibida':'pendiente'}</Meta></small>}
        </details>
      </Panel>;
    })}</div>
  </div>
}

function WorkList({ctx}) {
  const {list,go}=ctx;
  const assigned=list.filter(active);
  return <div className="ft">
    <Head title="Mis obras" sub={person.T+' | '+assigned.length+' asignaciones activas'} />
    {!assigned.length&&<Panel><Empty title="Sin obras en proceso">Las próximas asignaciones aparecerán aquí.</Empty></Panel>}
    <div className="ft-stack">{assigned.map(x=><Panel key={x.id} className="ft-card">
      <div className="ft-line"><span className="ft-code">{code(x)}</span><Badge>{x.status}</Badge></div>
      <h2 className="ft-title">{x.name}</h2>
      <p className="ft-row"><I n="map-pin"/><span><Meta>{x.client} | {x.city}</Meta></span></p>
      <div className="ft-meta"><span><I n="wrench"/>{x.type}</span><span><I n="calendar-days"/>Término est. {x.end}</span></div>
      <div className="ft-stack">
        <B kind="primary" i="clipboard-check" onClick={()=>go('terreno/'+x.id)}>{drafts.has(keyFor(x.id,false))?'Retomar servicio':'Iniciar servicio'}</B>
        <B kind="plain" i="clipboard-pen" onClick={()=>go('solicitar/'+x.id)}>{drafts.has(keyFor(x.id,true))?'Retomar requerimiento':'Levantar requerimiento'}</B>
      </div>
    </Panel>)}</div>
  </div>
}

function FieldForm({ctx,w,request}) {
  const {go,guard,offline,setQueue,queue}=ctx;
  const key=keyFor(w.id,request);
  const [data,write]=useState(()=>drafts.get(key)||{
    equipment:'Evaporador', answers:{}, hours:'2', lines:[{index:0,qty:'1'}], photo:false,
    area:'Evaporador 3', detail:'Reemplazar el ventilador del evaporador', quantity:'1', unit:'un', step:0
  });
  const [recipient,setRecipient]=useState({name:'Cliente de prueba',rut:'',email:''});
  const [signed,setSigned]=useState(false), [version,setVersion]=useState(0);
  const [confirm,ask]=useState(null), [tried,attempt]=useState(false), [seen,touch]=useState({});
  const [flash,say]=useState('');
  const {equipment,answers,hours,lines,photo,step}=data;
  const top=useRef(null), busy=useRef(false);
  const patch=update=>{guard(true);write(prev=>({...prev,...update}))};
  useEffect(()=>{top.current?.focus({preventScroll:true});window.scrollTo(0,0)},[step]);
  useEffect(()=>()=>guard(false),[]);
  function move(target){
    if(signed){ask(target);return}
    patch({step:target}); attempt(false); say('');
  }
  function leave(){
    if(signed){ask('leave');return}
    drafts.set(key,data);
    guard(false);
    go('terreno');
  }
  function resetSign(){
    setSigned(false);
    setVersion(v=>v+1);
    ask(null);
    if(confirm==='leave'){
      drafts.set(key,data);
      guard(false);
      go('terreno');
    } else if(typeof confirm==='number') {
      patch({step:confirm}); attempt(false); say('');
    }
  }
  function send(type){
    if(busy.current) return;
    busy.current=true;
    const id=(request?'RQ':'HS')+'-'+(400+queue.length);
    const used=request?[]:lines.map(({index,qty})=>({sku:stock[index][0],qty:Number(qty.replace(',','.'))}));
    const summary=request?[data.area.trim(),data.detail.trim(),data.quantity+' '+data.unit]:
      [equipment, hours+' h', ...lines.map(({index,qty})=>stock[index][1]+' × '+qty+' '+stock[index][7]),
        ...questions.map((q,j)=>q+' '+answers[j])];
    const {id:workId,name,client,tech,city,supervisor}=w;
    const entry={id,uuid:crypto.randomUUID(),w:{id:workId,name,client,tech,city,supervisor},type,details:[...summary,photo?'Con foto':'Sin foto'].join(' | '),
      lines:used, phase:0, photo, wasOffline:offline, created:time()};
    setQueue(old=>[entry,...old]);
    drafts.delete(key);
    guard(false);
    go('cola');
  }
  const issues={};
  if(request){
    if(!data.area.trim()) issues.area='Indica dónde se necesita el trabajo.';
    if(!data.detail.trim()) issues.detail='Describe el trabajo o repuesto solicitado.';
    if(!decimal(data.quantity)) issues.quantity='Ingresa una cantidad mayor que cero con hasta dos decimales.';
  }else if(step===0){
    questions.forEach((_,i)=>{if(!answers[i])issues['answer'+i]='Selecciona una respuesta.'});
    if(!decimal(hours))issues.hours='Ingresa las horas trabajadas con hasta dos decimales.';
  }else if(step===1){
    lines.forEach((line,i)=>{
      if(!decimal(line.qty))issues['qty'+i]='Ingresa una cantidad positiva o quita el artículo.';
      if(lines.some((l,j)=>j<i&&l.index===line.index))issues['sku'+i]='El artículo ya figura arriba. Ajusta la cantidad original.';
    });
  }else{
    if(!recipient.name.trim())issues.name='Ingresa el nombre de quien recibe.';
    if(!validRut(recipient.rut))issues.rut='Revisa el RUT y su dígito verificador.';
    if(recipient.email&&!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(recipient.email))issues.email='Revisa el correo o deja el campo vacío.';
    if(!signed && !issues.rut && !issues.email && !issues.name)issues.signature='Falta trazar la firma de prueba.';
  }
  function proceed(action){
    attempt(true);
    const bad=Object.keys(issues)[0];
    if(bad){
      const node=document.getElementById('ft-'+bad);
      node?.focus(); node?.scrollIntoView({block:'center'});
      return;
    }
    action();
  }
  const attrs=k=>({
    id:'ft-'+k,
    onBlur:()=>touch(s=>({...s,[k]:true})),
    'aria-invalid':!!((seen[k]||tried)&&issues[k]),
    'aria-describedby':(seen[k]||tried)&&issues[k]?'ft-error-'+k:undefined
  });
  const error=k=>(seen[k]||tried)&&issues[k]?<small className="ft-error" role="alert" id={'ft-error-'+k}><Meta>{issues[k]}</Meta></small>:null;
  function field(k,label,props={},receiver=false){
    const value=(receiver?recipient:data)[k];
    return <div><Field {...attrs(k)} label={label} value={value} required={k!=='email'}
      readOnly={receiver&&signed} autoComplete="off" onChange={e=>{
        const text=e.target.value;
        if(receiver){guard(true);setRecipient(old=>({...old,[k]:text}))}
        else patch({[k]:text});
      }} {...props}/>{error(k)}</div>;
  }
  const evidence=<B i="camera" aria-pressed={photo} onClick={()=>patch({photo:!photo})}>
    {photo?'Quitar foto de muestra':'Adjuntar foto de muestra'}</B>;
  function editLine(i,changes){
    patch({lines:lines.map((l,j)=>j===i?{...l,...changes}:l)});
  }
  return <div className="ft">
    <div className="ft-back">
      <B kind="plain" i="arrow-left" onClick={leave}>Guardar borrador y volver</B>
    </div>
    <h1 tabIndex="-1" ref={top}>{request?'Nuevo requerimiento':step===2?'Recepción del cliente':'Hoja de servicio'}</h1>
    <p className="ft-note"><Meta>{code(w)} | {w.name}</Meta></p>
    {!request&&<ol className="ft-steps" aria-label={'Paso '+(step+1)+' de 3'}>
      {steps.map((title,i)=><li key={title}><button type="button" disabled={i>step} aria-current={i===step?'step':undefined} aria-label={title+' | paso '+(i+1)+' de 3'}
        onClick={()=>i<step&&move(i)}><b>{i<step?<I n="check" s={16}/>:i+1}</b>{title}</button></li>)}
    </ol>}
    <Panel className="ft-card">
      <form noValidate className="ft-stack" onSubmit={e=>{e.preventDefault();proceed(()=>request?send('Requerimiento'):step===2?send('Entrega firmada'):move(step+1))}}>
        {request?<><Notice>Administración o Finanzas recibirán la solicitud para cotizar. No descuenta materiales.</Notice>
          {field('area','Equipo o sector')}
          <div><label className="field">Trabajo o repuesto solicitado *
            <textarea {...attrs('detail')} required value={data.detail} onChange={e=>patch({detail:e.target.value})}/>
          </label>{error('detail')}</div>
          <div className="ft-pair">{field('quantity','Cantidad',{inputMode:'decimal'})}
            {field('unit','Unidad',{options:['un','m','kg','h']})}</div>
          {evidence}<B type="submit" kind="primary">{offline?'Guardar sin conexión':'Preparar envío'}</B>
        </>:step===0?<><div className="ft-row"><I n="map-pin"/>GPS de muestra | {w.city}</div>
          {field('equipment','Equipo',{options:['Evaporador','Compresor','Condensador']})}
          {questions.map((q,i)=><fieldset key={q} tabIndex="-1" id={'ft-answer'+i}>
            <legend>{q}</legend>
            <div className="ft-toggles">{['Sí','No','Falla'].map(v=>
              <B key={v} kind={answers[i]===v?'primary':''} aria-pressed={answers[i]===v}
                onClick={()=>patch({answers:{...answers,[i]:v}})}>{v}</B>)}</div>
            {error('answer'+i)}
          </fieldset>)}
          {field('hours','Horas de trabajo',{inputMode:'decimal'})}
          <B type="submit" kind="primary">Continuar a materiales</B>
        </>:step===1?<><h2>Consumos de la visita</h2>
          {!lines.length&&<p>Servicio sin consumo de materiales.</p>}
          {lines.map((line,i)=><fieldset key={i} className="ft-stack ft-item"><legend>Material {i+1}</legend>
            <div><Field {...attrs('sku'+i)} label="Artículo" options={stock.map(x=>x[1])} value={stock[line.index][1]}
              onChange={e=>editLine(i,{index:e.target.selectedIndex})}/>{error('sku'+i)}</div>
            <div><Field {...attrs('qty'+i)} required label={'Cantidad consumida ('+stock[line.index][7]+')'} inputMode="decimal"
              value={line.qty} onChange={e=>editLine(i,{qty:e.target.value})}/>{error('qty'+i)}</div>
            <div className="ft-line"><B i="scan-barcode" onClick={()=>{editLine(i,{index:1});say('CLI-082 identificado')}}>Simular escaneo</B>
              <B kind="plain" aria-label={'Quitar material '+(i+1)} i="trash-2" onClick={()=>patch({lines:lines.filter((_,j)=>j!==i)})}/></div>
          </fieldset>)}
          {flash&&<small role="status"><Meta>{flash}</Meta></small>}
          {lines.length<stock.length&&<B kind="plain" i="plus" onClick={()=>patch({lines:[...lines,{index:stock.findIndex((_,i)=>!lines.some(l=>l.index===i)),qty:'1'}]})}>Agregar material</B>}
          {evidence}
          <B type="submit" kind="primary">Revisar y firmar</B>
          <B onClick={()=>proceed(()=>send('Avance'))}>Guardar avance sin firma</B>
          <B kind="plain" onClick={()=>move(0)}>Volver al diagnóstico</B>
        </>:<>
          <h2>{w.client}</h2>
          <div className="ft-summary">
            <b><Meta>{equipment} | {hours} h</Meta></b>
            {questions.map((q,i)=><div key={q}>{q} <b>{answers[i]}</b></div>)}
            {lines.map(l=><div key={l.index}>{stock[l.index][1]} × {l.qty} {stock[l.index][7]}</div>)}
            {!lines.length&&<div>Sin consumo de materiales</div>}
            <div>{photo?'1 foto':'Sin foto'}</div>
          </div>
          <Notice>Usa solo datos y trazos ficticios. Un RUT de prueba válido es 12.345.678-5.</Notice>
          {field('name','Nombre de quien recibe',{},true)}
          {field('rut','RUT',{placeholder:'12.345.678-5'},true)}
          {field('email','Correo para comprobante (opcional)',{type:'email'},true)}
          <div id="ft-signature" tabIndex="-1"><b>Firma del cliente *</b>
            <Signature key={version} locked={!!(issues.rut||issues.name||issues.email)} onBlocked={()=>proceed(()=>{})} onSign={()=>{guard(true);setSigned(true)}}/>{error('signature')}
          </div>
          {signed&&<B i="rotate-ccw" onClick={()=>ask('clear')}>Borrar firma y editar datos</B>}
          <B type="submit" kind="primary" disabled={!signed||Object.keys(issues).length>0}>Guardar entrega firmada</B>
          {!signed&&<small className="ft-note"><Meta>Completa los datos de recepción antes de firmar. Si no es posible firmar, vuelve a Materiales y guarda un avance.</Meta></small>}
          <B onClick={()=>move(1)}>Corregir datos</B>
        </>}
      </form>
    </Panel>
    <small className="ft-disclaimer"><Meta>Los borradores solo duran esta demostración. Se guardan sin firma ni datos personales.</Meta></small>
    {confirm!==null&&<Dialog title="¿Descartar la firma?" close={()=>ask(null)}>
      <p>El cliente tendrá que firmar de nuevo después de cualquier corrección. Se conserva el trabajo de la visita.</p>
      <div className="ft-stack mt-4"><B onClick={()=>ask(null)}>Conservar firma</B><B kind="danger" onClick={resetSign}>Descartar firma y continuar</B></div>
    </Dialog>}
  </div>
}
export function FieldApp({ctx}){
  if(ctx.page==='cola')return <Outbox ctx={ctx}/>;
  const w=ctx.list.find(x=>x.id===ctx.sub && active(x));
  if(!w)return <WorkList ctx={ctx}/>;
  return <FieldForm key={ctx.page+w.id} ctx={ctx} w={w} request={ctx.page==='solicitar'}/>;
}

export function Requests({ctx}) {
  const sample = {
    id:'RQ-399', w:rows[0], details:'Evaporador 3 | Cambio de motor | 1 un',receipt:'09:24'
  };
  const received=[...ctx.queue.filter(x=>x.type==='Requerimiento'&&x.phase===2),sample];
  const [filter,pick]=useState('Todas');
  const quoted=x=>ctx.quotes.some(z=>z.id===x.id);
  const visible=received.filter(x=>filter==='Todas'||(filter==='Con borrador')===quoted(x));
  return <div className="ft-requests">
    <Head title="Requerimientos" sub="Solicitudes de terreno recibidas por Administración y Finanzas."/>
    <div className="ft-filters" role="group" aria-label="Filtrar solicitudes">
      {['Todas','Por cotizar','Con borrador'].map(v=><B key={v} aria-pressed={filter===v} kind={filter===v?'primary':''} onClick={()=>pick(v)}>{v}</B>)}
    </div>
    {!visible.length&&<Panel><Empty title="Sin solicitudes para este filtro"><B onClick={()=>pick('Todas')}>Mostrar todas</B></Empty></Panel>}
    {visible.map(x=><Panel className="ft-request" key={x.id}>
      <div className="ft-line">
        <span className="ft-code"><Meta>{x.id} | {code(x.w)}</Meta></span>
        <Badge tone={quoted(x)?'green':'amber'}>{quoted(x)?'Con borrador':'Pendiente de cotizar'}</Badge>
      </div>
      <h2>{x.w.name}</h2>
      <p><Meta>{x.w.client} | {x.w.tech} | Recibido a las {x.receipt}</Meta></p>
      <div className="ft-summary">{x.details}</div>
      {quoted(x)?<B i="receipt-text" onClick={()=>ctx.go('presupuestos')}>Ver presupuestos</B>:
        <B kind="primary" i="receipt-text" onClick={()=>ctx.open('Nuevo presupuesto',{request:x})}>Preparar presupuesto</B>}
    </Panel>)}
  </div>
}
