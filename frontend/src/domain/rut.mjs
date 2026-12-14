export const cleanRut=s=>s.replace(/[.\s-]/g,'').toUpperCase()
export function validRut(raw){
 const input=String(raw??'').trim()
 const s=cleanRut(input)
 if(!/^(?:\d{7,8}|\d{1,2}(?:\.\d{3}){2})-?[\dkK]$/.test(input)||!/^\d{7,8}[\dK]$/.test(s)||/^0+$/.test(s.slice(0,-1)))return false
 const value=[...s.slice(0,-1)].reverse().reduce((n,d,i)=>n+Number(d)*(2+i%6),0)
 return '0123456789K'[(11-value%11)%11]===s.at(-1)
}
