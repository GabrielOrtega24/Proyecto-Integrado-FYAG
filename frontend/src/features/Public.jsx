import {Meta} from '../ui/base'
import React, { useEffect, useState, useRef } from 'react';
import { Brand, I } from '../ui/base';
import { ThemeToggle } from '../ui/Theme';
import '../ui/public.css';

// Ilustración propia. Las tres caras comparten los mismos vectores de proyección.
const times = (n, render) => Array.from({ length: n }, (_, i) => render(i));

function Condenser() {
  return <svg className="fy-machine" viewBox="0 0 680 552" aria-hidden="true" focusable="false">
    <defs>
      <linearGradient id="fy-aluminium" x2=".85" y2="1">
        <stop stopColor="#90b9d5" /><stop offset=".46" stopColor="#f0fcff" /><stop offset="1" stopColor="#a9c4da" />
      </linearGradient>
      <linearGradient id="fy-cabinet" x2="1" y2="0">
        <stop stopColor="#b9d5e6" /><stop offset=".7" stopColor="#e4f3ff" /><stop offset="1" stopColor="#bbdaef" />
      </linearGradient>
      <linearGradient id="fy-grille" x2="0" y2="1">
        <stop stopColor="#05223e" /><stop offset=".45" stopColor="#325d80" /><stop offset="1" stopColor="#0b2844" />
      </linearGradient>
      <linearGradient id="fy-blade" x2="1" y2=".4">
        <stop stopColor="#75a3c3" /><stop offset=".9" stopColor="#143c60" />
      </linearGradient>
      <radialGradient id="fy-halo">
        <stop stopColor="#1b96ba" stopOpacity=".48" /><stop offset="1" stopColor="#22668e" stopOpacity="0" />
      </radialGradient>
      <pattern id="fy-dots" width="24" height="24" patternUnits="userSpaceOnUse">
        <circle cx="1" cy="1" r="1" fill="#8fd1e3" opacity=".42"/>
      </pattern>
      <g id="fy-fan">
        <circle r="53" cy="7" fill="#496681" />
        <circle r="52" cy="2" fill="url(#fy-aluminium)" />
        <circle r="52" stroke="#f3fcff" fill="#466886" strokeWidth="2.4" />
        <circle r="47" stroke="#829db7" fill="#041e34" strokeWidth="1.6" />
        {times(7,i=><path key={i} transform={'rotate('+i*360/7+')'} fill="url(#fy-blade)"
          d="M-5 -8 Q-16 -28 -3 -42 Q9 -49 22 -36 Q10 -31 5 -6 Z" />)}
        <g stroke="#abcbdc" strokeWidth=".65" fill="none" opacity=".85">
          {times(7,i=><circle key={i} r={14+i*5} />)}
          {times(6,i=><path key={i} d="M-47 0H47" transform={'rotate('+i*30+')'} />)}
        </g>
        <circle r="13" fill="#163858" /><circle r="10" fill="url(#fy-aluminium)" /><circle r="4" fill="#375e81" />
      </g>
      <g id="fy-bank">
        <rect width="102" height="115" fill="#0e2c4b" stroke="#b4cee0" />
        <rect x="4" y="4" width="94" height="107" fill="url(#fy-grille)" />
        {times(29,i=><path key={i} d={'M4 '+(6+i*3.7)+'h94'} stroke="#739bb6" strokeWidth="1.1" />)}
        {times(14,i=><path key={i} d={'M'+(7+i*6.8)+' 5v105'} stroke="#0c3355" strokeWidth=".65" />)}
        <path d="M51 3v109" stroke="#aacadb" strokeWidth="2"/>
      </g>
    </defs>
    <ellipse cx="358" cy="286" rx="321" ry="258" fill="url(#fy-halo)" />
    <rect x="18" y="10" width="640" height="528" fill="url(#fy-dots)" />
    <g fill="none" stroke="#53cdd9" opacity=".36" strokeWidth=".85">
      <path d="M0 313 290 165 668 340M34 348 389 514 641 383M32 140 390 308 641 177" strokeDasharray="6 6"/>
      <path d="M67 150V46M275 93V10M599 170V92M60 125 275 13 604 166M19 337 384 508M399 509 654 376M647 172V360"/>
      {[[60,125],[275,13],[604,166],[647,172],[647,360],[399,509],[654,376],[19,337],[384,508]].map(([x,y],i)=>
        <path key={i} d={'M'+(x-5)+' '+(y-5)+'l10 10m0 -10l-10 10'} strokeWidth="1.7" />)}
    </g>
    <path d="M30 331 390 497 616 378 254 213Z" opacity=".48" fill="#041529" />
    {/* Patines y apoyo */}
    {[0,1,2].map(i=><g key={i} transform={'translate('+(82+145*i)+' '+(309+68*i)+')'}>
      <path d="M0 0v18l18 8v-18Z" fill="#5c86a1" /><path d="M18 26V8L226 -100v18Z" fill="#1c405f" />
      <path d="M18 23 226 -85" stroke="#6f93ac" strokeWidth="2.5"/>
    </g>)}
    <g transform="matrix(.9 .42 0 1 66.2 157.04)">
      <rect width="360" height="154" fill="#779ab6" />
      {times(3,i=><use key={i} href="#fy-bank" x={12+i*117} y="20" />)}
      {times(4,i=><g key={i} transform={'translate('+(i*117)+' 0)'}>
        <rect width="9" height="144" fill="url(#fy-cabinet)"/>
        <circle cx="4.5" cy="24" r="1.6" fill="#567793" /><circle cx="4.5" cy="133" r="1.6" fill="#567793" />
      </g>)}
      <rect width="360" height="14" fill="#c8dfef"/>
      <rect y="139" width="360" height="15" fill="#527391"/>
      <path d="M0 14H360M0 140H360" stroke="#d7ebf7" strokeWidth="2.5"/>
      <path d="M0 17h360" stroke="#1b6bb3" strokeWidth="3" />
    </g>
    <g transform="matrix(.9 -.47 0 1 390.2 308.24)">
      <rect width="232" height="154" fill="#6285a5"/>
      <rect width="232" height="14" fill="#92b7d2" />
      <rect x="5" y="17" width="113" height="120" fill="#8dadc5" stroke="#bfdaee" />
      <rect x="125" y="17" width="101" height="120" fill="url(#fy-grille)" />
      <path d="M0 140H232" stroke="#c9e0ee" strokeWidth="2"/>
      <rect x="18" y="31" width="49" height="30" rx="3" fill="#152f4a" />
      <rect x="23" y="36" width="38" height="13" rx="1" fill="#68dfef"/>
      <path d="M29 43h7l3 -4 5 7 4 -3h8" stroke="#084871" fill="none" />
      <rect x="103" y="68" width="5" height="18" rx="1" fill="#264e6a"/>
      <circle cx="27" cy="55" r="2" fill="#8ee1db"/><circle cx="34" cy="55" r="2" fill="#d9f2ff"/>
      {times(5,i=><path key={i} d={'M21 '+(103+5*i)+'h70'} stroke="#426583" strokeWidth="2"/>)}
      {times(2,i=><g key={i} transform={'translate('+44*i+' 0)'}>
        <rect x="139" y="45" width="31" height="85" rx="14" fill="#0a2d4e"/>
        <path d="M144 109V67M144 55q12 -17 21 -3" stroke="#496e92" strokeWidth="2.5" fill="none"/>
        <rect x="139" y="72" width="31" height="8" fill="#325176"/>
        <path d="M154 46V26" stroke="#94cfe2" strokeWidth="5"/>
      </g>)}
    </g>
    <g transform="matrix(.9 .42 -.9 .47 275 48)">
      <rect width="360" height="232" fill="url(#fy-aluminium)" stroke="#effcff" strokeWidth="1.8" />
      {times(6,i=><rect key={i} x={i%3*120+2} y={Math.floor(i/3)*116+2} width="116" height="112" fill="none" stroke="#819fb5" />)}
      {times(6,i=><use key={i} href="#fy-fan" x={i%3*120+60} y={Math.floor(i/3)*116+58-10} />)}
    </g>
    {/* Dos líneas de servicio aisladas */}
    {times(2,i=><g key={i} transform={'translate(0 '+i*26+')'}>
      <path d="M540 299l41 19q10 5 10 16v44q0 11 10 16l61 29" fill="none" stroke="#164568" strokeWidth="14" />
      <path d="M540 299l41 19q10 5 10 16v44q0 11 10 16l61 29" fill="none" stroke={i?'#458dd1':'#1ba5c4'} strokeWidth="10" />
      <path d="M541 296l41 19q12 5 12 17v46q0 9 9 13l60 29" fill="none" stroke="#a9f6ff" opacity=".75" strokeWidth="2"/>
    </g>)}
  </svg>;
}

const services = [
  ['snowflake','Refrigeración industrial','Proyectos y mejoras para cámaras de frío, túneles de congelado y salas de máquinas.'],
  ['wind','Climatización','Sistemas de ventilación y control de temperatura para plantas y áreas de trabajo.'],
  ['wrench','Servicio técnico','Mantención de equipos, diagnóstico en terreno y atención de emergencias.']
];

function BrandLink({onClick}) {
  return <button type="button" className="fy-brand" aria-label="FYAG | Ir al inicio" onClick={onClick}><Brand /></button>;
}

function Landing({go}) {
  const [expanded,setExpanded] = useState(false);
  const toggle = useRef(null), header = useRef(null), nav = useRef(null);
  useEffect(()=>{
    if(!expanded)return;
    nav.current?.querySelector('a')?.focus({preventScroll:true});
    const closeOutside = e=>{if(!header.current?.contains(e.target))setExpanded(false)};
    const wide = window.matchMedia('(min-width: 901px)');
    const closeWide = e=>{if(e.matches)setExpanded(false)};
    document.addEventListener('pointerdown',closeOutside);
    document.addEventListener('focusin',closeOutside);
    wide.addEventListener('change',closeWide);
    return ()=>{
      document.removeEventListener('pointerdown',closeOutside);
      document.removeEventListener('focusin',closeOutside);
      wide.removeEventListener('change',closeWide);
    };
  },[expanded]);
  function jump(id) {
    setExpanded(false);
    const section = document.getElementById(id);
    section?.focus({preventScroll:true});
    section?.scrollIntoView({block:'start'});
  }
  return <>
    <a className="skip" href="#principal" onClick={e=>{e.preventDefault();jump('principal')}}>Saltar al contenido</a>
    <header ref={header} className="fy-strip" onKeyDown={e=>{if(e.key==='Escape'&&expanded){setExpanded(false);toggle.current?.focus()}}}>
      <div className="fy-wrap fy-top">
        <BrandLink onClick={()=>jump('principal')}/>
        <nav ref={nav} aria-label="Navegación corporativa" className={'fy-links'+(expanded?' is-open':'')} id="fy-nav">
          {[['principal','Inicio'],['servicios','Servicios'],['empresa','Empresa'],['contacto','Contacto']].map(([id,label])=>
            <a key={id} href={'#'+id} onClick={e=>{e.preventDefault();jump(id)}}>{label}</a>)}
        </nav>
        <div className="fy-header-tools">
          <ThemeToggle/>
          <button type="button" className="fy-action fy-entry" onClick={()=>go('login')}>Iniciar sesión<I n="arrow-up-right" s={17}/></button>
          <button type="button" ref={toggle} className="fy-toggle" onClick={()=>setExpanded(!expanded)} aria-controls="fy-nav"
            aria-expanded={expanded} aria-label={expanded?'Cerrar menú':'Abrir menú'}><I n={expanded?'x':'menu'} s={23}/></button>
        </div>
      </div>
    </header>
    <main id="principal" tabIndex="-1">
      <div className="fy-hero">
        <div className="fy-wrap fy-pair">
          <div className="fy-intro">
            <div className="fy-kicker">Frío y Agroindustria SpA</div>
            <h1 tabIndex="-1">Refrigeración y<br/> climatización<br/> <span>industrial.</span></h1>
            <p>Diseñamos y mantenemos sistemas de frío para plantas agroindustriales en la Región de Ñuble.</p>
            <div className="fy-actions">
              <button className="fy-action fy-bright" onClick={()=>jump('servicios')}>Ver servicios<I n="arrow-right" /></button>
              <button className="fy-ghost" onClick={()=>jump('contacto')}>Contacto<I n="arrow-up-right" s={17}/></button>
            </div>
          </div>
          <div className="fy-visual"><Condenser/></div>
        </div>
      </div>
      <section className="fy-wrap fy-offer" id="servicios" tabIndex="-1">
        <div className="fy-kicker">Servicios</div>
        <h2>Soluciones para la cadena de frío</h2>
        <div className="fy-services">{services.map(([icon,name,copy])=>
          <article key={name}><I n={icon} s={30}/><h3>{name}</h3><p>{copy}</p></article>)}
        </div>
      </section>
      <div className="fy-company"><div className="fy-wrap fy-split">
        <section id="empresa" tabIndex="-1">
          <div className="fy-kicker">Empresa</div>
          <h2>Desde Chillán, al servicio de la agroindustria</h2>
          <p>En Frío y Agroindustria SpA trabajamos junto a los equipos de planta. Coordinamos proyectos, abastecimiento de repuestos y visitas técnicas desde el diagnóstico inicial hasta la entrega de cada obra.</p>
        </section>
        <section id="contacto" tabIndex="-1">
          <h2>Contacto</h2>
          <address><span><I n="map-pin"/>Chillán, Región de Ñuble, Chile</span>
            <span><I n="mail"/>contacto@fyag.example</span>
            <span><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round"><path d="M4 3h4l2 5-3 3a23 23 0 0 0 6 6l3-3 5 2v4c0 1-1 2-2 2C11 21 3 13 2 5a2 2 0 0 1 2-2Z"/></svg>+56 42 000 0000</span>
            <small><Meta>Correo y teléfono de demostración.</Meta></small>
          </address>
        </section>
      </div></div>
    </main>
    <div role="contentinfo" className="fy-end"><div className="fy-wrap">
      <div className="fy-footer-brand"><b>FYAG</b><span>Frío y Agroindustria SpA</span></div><button className="fy-ghost" onClick={()=>jump('principal')}>Volver al inicio <I n="arrow-up-right" /></button>
    </div></div>
  </>;
}

function SignIn({go,selectRoles,login,live=false}) {
  const [shown,show] = useState(false);
  const [errors,mark] = useState({});
  const [rut,setRut] = useState('');
  const [pass,setPass] = useState('');
  const rutRef = useRef(null), passRef = useRef(null);
  const [busy, setBusy] = useState(false);
  async function submit(e){
    e.preventDefault();
    if (busy) return;
    if (live) {
      setBusy(true); mark({});
      try { await login(rut,pass); setPass(''); }
      catch (error) { mark({pass:error.message || 'No se pudo iniciar sesión.'}); }
      finally { setBusy(false); }
      return;
    }
    const next = {};
    if(rut.replace(/[.\s-]/g,'')!=='123456785')next.rut='Usa el RUT de ejemplo 12.345.678-5.';
    if(pass!=='DEMO')next.pass='Escribe la clave de ejemplo DEMO.';
    mark(next);
    if(next.rut || next.pass) return (next.rut?rutRef:passRef).current?.focus();
    setPass('');setRut('');login();
  }
  return <main id="principal" className="fy-login">
    <section className="fy-login-panel" aria-labelledby="fy-login-title">
      <div className="fy-session">
        <div className="fy-access-header">
          <BrandLink onClick={()=>go('home')}/>
          <ThemeToggle/>
        </div>
        <h1 id="fy-login-title" tabIndex="-1">Iniciar sesión</h1>
        <p>Accede a la plataforma de gestión de FYAG.</p>
        {!live&&<div className="fy-access" id="fy-example">
          <I n="info" s={18}/><div>Usa solo los datos de demostración.<br/><span className="fy-demo-credentials"><span>RUT <b>12.345.678-5</b></span><span>Clave <b>DEMO</b></span></span></div>
        </div>}
        <form noValidate onSubmit={submit}>
          <label htmlFor="fy-rut">RUT</label>
          <input id="fy-rut" type="text" autoCapitalize="characters" spellCheck={false} enterKeyHint="next"
            onKeyDown={e=>{if(e.key==='Enter'&&!e.nativeEvent.isComposing){e.preventDefault();passRef.current?.focus()}}}
            required autoComplete="username" ref={rutRef} value={rut} placeholder="12.345.678-5"
            aria-describedby={errors.rut?'fy-rut-msg':live?undefined:'fy-example'} aria-invalid={!!errors.rut}
            onChange={e=>{setRut(e.target.value);mark({...errors,rut:null})}}/>
          {errors.rut&&<p role="alert" id="fy-rut-msg">{errors.rut}</p>}
          <label htmlFor="fy-pass">Contraseña</label>
          <div className="fy-password">
            <input id="fy-pass" type={shown?'text':'password'} required autoComplete="current-password" enterKeyHint="go" autoCapitalize="none" spellCheck={false} ref={passRef} value={pass}
              aria-describedby={errors.pass?'fy-pass-msg':'fy-example'} aria-invalid={!!errors.pass}
              onChange={e=>{setPass(e.target.value);mark({...errors,pass:null})}}/>
            <button type="button" onClick={()=>show(!shown)} aria-label={shown?'Ocultar contraseña':'Mostrar contraseña'}><I n={shown?'eye-off':'eye'}/></button>
          </div>
          {errors.pass&&<p role="alert" id="fy-pass-msg">{errors.pass}</p>}
          <button type="submit" className="fy-action" disabled={busy}>{busy?"Verificando…":"Ingresar"} <I n="arrow-right"/></button>
        </form>
        {selectRoles&&<button type="button" className="fy-roles" onClick={selectRoles}><I n="users-round"/>Seleccionar perfiles (Modo demostración)</button>}
        <button className="fy-home" onClick={()=>go('home')}><I n="arrow-left" s={16}/>Volver al inicio</button>
      </div>
    </section>
  </main>;
}

export function Public({page, go, selectRoles, login, live=false}) {
  return <div className="fy-site">{page==='login'
    ?<SignIn go={go} selectRoles={selectRoles} login={login} live={live}/>
    :<Landing go={go}/>}</div>;
}
