import React,{createContext,useContext,useLayoutEffect,useState} from 'react'

const key='fyag.appearance.v1'
const modes={light:'Claro',dark:'Oscuro',auto:'Sistema'}
const scheme=window.matchMedia('(prefers-color-scheme: dark)')
const Appearance=createContext(null)
function stored(){
  try {const mode=localStorage.getItem(key); if(Object.hasOwn(modes,mode))return mode} catch {}
  return 'auto'
}
export function ThemeProvider({children}){
  const [mode,pick]=useState(stored)
  const [night,sync]=useState(scheme.matches)
  const [temporary,warn]=useState(false)
  const current=mode==='auto'?(night?'dark':'light'):mode
  useLayoutEffect(()=>{
    const onScheme=e=>sync(e.matches)
    const onStorage=e=>{if(e.key===key)pick(stored())}
    scheme.addEventListener('change',onScheme)
    window.addEventListener('storage',onStorage)
    return ()=>{scheme.removeEventListener('change',onScheme);window.removeEventListener('storage',onStorage)}
  },[])
  useLayoutEffect(()=>{document.documentElement.dataset.theme=current},[current])
  function select(next){
    pick(next)
    try{localStorage.setItem(key,next);warn(false)}catch{warn(true)}
  }
  return <Appearance.Provider value={{mode,current,select,temporary}}>{children}</Appearance.Provider>
}
function ThemeIcon({mode}){
 return <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8">
 {mode==='dark'?<path d="M20.7 14.4A9 9 0 0 1 9.6 3.3a8.9 8.9 0 1 0 11.1 11.1Z"/>:mode==='light'?<><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></>:<><rect x="2.5" y="4" width="19" height="13" rx="2"/><path d="M12 17v3m-4 0h8"/></>}
 </svg>
}
export function ThemeToggle(){
 const {current,select}=useContext(Appearance)
 const next=current==='light'?'dark':'light', label='Activar modo '+modes[next].toLowerCase()
 return <button type="button" className="theme-toggle" title={label} aria-label={label} onClick={()=>select(next)}><ThemeIcon mode={next}/></button>
}
export function ThemePicker({compact=false}){
 const {current,mode,select,temporary}=useContext(Appearance)
 return <section className={'theme-pick'+(compact?' compact-pick':'')}>
   <h3>Apariencia</h3>
   <div role="group" aria-label="Tema de la interfaz">
    {Object.keys(modes).map(id=><button key={id} type="button" aria-pressed={mode===id} onClick={()=>select(id)}><ThemeIcon mode={id}/>{modes[id]}</button>)}
   </div>
   <small role="status">{temporary?'El navegador solo permite guardar el tema durante esta sesión.':mode==='auto'?'Sigue al sistema. '+modes[current]:compact?'Guardado en este navegador.':'La preferencia se guarda en este navegador para todos los perfiles de prueba.'}</small>
 </section>
}