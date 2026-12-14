import {defineConfig} from 'vite'
import {resolve} from 'node:path'
export default defineConfig(async ({mode})=>{
 const plugin='@tailwindcss/vite'
 // Usa por defecto los estilos incluidos en el ZIP.
 const offline=mode!=='tailwind'
 const live=mode!=='demo' && process.env.FYAG_MODE!=='demo'
 const api=live?(process.env.FYAG_M05_DJANGO||'http://127.0.0.1:8000'):undefined
 if(api&&!/^http:\/\/(127\.0\.0\.1|localhost):[0-9]+$/.test(api))
   throw new Error('Usa una instancia Django de prueba en localhost.')
 const server=api?{host:'127.0.0.1',proxy:{'/api/v1':{target:api}}}:undefined
 return {base:'./',server,preview:server,define:{'import.meta.env.VITE_FYAG_M05_API':JSON.stringify(live)},plugins:offline?[]:[(await import(plugin)).default()],
 resolve:{alias:{'ui-theme':resolve('src/ui/'+(offline?'offline.css':'tailwind.css'))}},
 build:{modulePreload:false,assetsInlineLimit:700000}}
})
