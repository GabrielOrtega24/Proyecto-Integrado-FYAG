import {readFileSync as read,writeFileSync as write} from 'node:fs'
const get=p=>read('dist/'+p,'utf8')
let html=get('index.html').replace(/<link[^>]+href="\.\/([^"]+\.css)"[^>]*>/g,(_,p)=>'<style>'+get(p)+'</style>')
html=html.replace(/<script[^>]*src="\.\/([^"]+\.js)"[^>]*><\/script>/,(_,p)=>'<script type="module">'+get(p).replace(/<\/script/gi,'<\\/script')+'</script>')
write('FYAG-M05.html',html.replace('</head>','<meta http-equiv="Content-Security-Policy" content="connect-src \'none\'; img-src data: blob:; form-action \'none\'"></head>').replace('<html lang="es-CL">','<html lang="es-CL">').replace('<head>','<head><!--'+read('AVISOS.txt','utf8').replaceAll('--','—')+'-->'))
