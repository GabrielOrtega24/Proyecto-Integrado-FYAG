import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const css=readFileSync(new URL('../src/ui/tokens.css',import.meta.url),'utf8')
const light=css.match(/:root\s*\{([^}]+)\}/)[1]
const dark=css.match(/:root\[data-theme=dark\]\s*\{([^}]+)\}/)[1]
const parse=s=>Object.fromEntries([...s.matchAll(/--([\w-]+):\s*#([0-9a-f]{6})/g)].map(m=>[m[1],m[2]]))
function lum(hex){
 const values=hex.match(/../g).map(n=>parseInt(n,16)/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4)
 return values[0]*.2126+values[1]*.7152+values[2]*.0722
}
for(const [label,theme] of [['claro',light],['oscuro',dark]]){
 test('Contraste de texto y estados del tema '+label,()=>{
 const colors=parse(theme)
 const pairs=['ink','secondary','muted','blue'].flatMap(a=>['canvas','surface','field','soft'].map(b=>[a,b]))
 for(const name of ['ok','info','error','warning','purple'])pairs.push([name,name+'-bg'])
 for(const [a,b] of pairs){
 const [x,y]=[lum(colors[a]),lum(colors[b])]
 const ratio=(Math.max(x,y)+.05)/(Math.min(x,y)+.05)
 assert.ok(ratio>=4.5,a+' / '+b+' = '+ratio)
 }
 })
}