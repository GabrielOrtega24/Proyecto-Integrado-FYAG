import {useLayoutEffect,useRef} from 'react'
import {clearViews} from './ViewState'

// Los estados solo guardan la ruta interna y el índice de esta sesión de demostración.
export function useHistory({path,dirty,safe,change,full}) {
 const session=useRef(crypto.randomUUID())
 const index=useRef(0), last=useRef(null), positions=useRef(new Map())
 const restoring=useRef(false), returnY=useRef(0)
 const entry=(route)=>({fyag:session.current,step:index.current,route})
 function reset(to,logout=false){
   if(logout)clearViews()
   session.current=crypto.randomUUID()
   index.current=0
   positions.current.clear()
   history.replaceState(entry(to),'')
   change(to)
 }
 function go(to){
   safe(()=>{
     if(to==='login'&&!['home','login'].includes(path)){reset('login',true);return}
     if(to!==path){
       if(!full)positions.current.set(index.current,window.scrollY)
       index.current++
       positions.current.delete(index.current)
       history.pushState(entry(to),'')
     }
     change(to)
   })
 }
 function back(fallback){safe(()=>index.current>0?history.back():go(fallback))}
 useLayoutEffect(()=>{
   const old=history.scrollRestoration
   history.scrollRestoration='manual'
   history.replaceState(entry(path),'')
   return ()=>{history.scrollRestoration=old}
 },[])
 useLayoutEffect(()=>{
   const onPop=e=>{
     if(restoring.current){restoring.current=false;return}
     const next=e.state
     if(next?.fyag!==session.current){
       // Un historial de otro perfil nunca restablece esa identidad.
       history.replaceState(entry(path),'')
       return
     }
     if(dirty.current){
       const delta=index.current-next.step
       if(!delta)return
       restoring.current=true
       history.go(delta)
       safe(()=>history.go(-delta))
       return
     }
     if(!full)positions.current.set(index.current,window.scrollY)
     index.current=next.step
     change(next.route,true)
   }
   window.addEventListener('popstate',onPop)
   return ()=>window.removeEventListener('popstate',onPop)
 })
 useLayoutEffect(()=>{

   const previous=last.current
   last.current={path,full}
   const y=full?0:previous?.full&&previous.path===path?returnY.current:positions.current.get(index.current)||0
   window.scrollTo(0,y)
 },[path,full])
 return {go,back,reset,remember:()=>{returnY.current=window.scrollY;positions.current.set(index.current,window.scrollY)}}
}
