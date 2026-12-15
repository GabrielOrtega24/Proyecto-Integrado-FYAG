import React,{createContext,useContext,useLayoutEffect,useState} from 'react'

// Solo parámetros de consulta. Una ruta puede montar varias tablas.
const View=createContext(null)
const views=new Map()
export const clearViews=()=>views.clear()
export function resetTarget(role,path){
 if(!/^(inventario|cardex|finanzas|maestros)\//.test(path)&&path!=='obras/activas')return false
 const prefix=role+'|'+path+'|'
 for(const k of views.keys())if(k.startsWith(prefix))views.delete(k)
 return true
}
export function ViewScope({role,path,children}){
 const key=role+'|'+(path.startsWith('compras/')?'compras':path)
 return <View.Provider value={key}>{children}</View.Provider>
}
export function useViewState(key,initial){
 const scope=useContext(View)
 const id=scope+'|'+key
 const [value,setValue]=useState(()=>views.has(id)?views.get(id):typeof initial==='function'?initial():initial)
 useLayoutEffect(()=>{
   if(!scope)return
   views.set(id,value)
   if(views.size>350)views.delete(views.keys().next().value)
 },[id,value,scope])
 return [value,setValue]
}