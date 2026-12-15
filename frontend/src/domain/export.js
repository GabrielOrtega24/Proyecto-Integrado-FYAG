import JSZip from 'jszip/dist/jszip.min.js'
const escapeXml=value=>String(value??'').replace(/[&<>]/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[x]))
export async function exportReport(name,headers,records,format){
 if(format!=='Excel (.xlsx)'){window.print();return}
 const zip=new JSZip()
 const root='http://schemas.openxmlformats.org/'
 const main=root+'spreadsheetml/2006/main'
 const rel=root+'officeDocument/2006/relationships'
 const mime='application/vnd.openxmlformats-officedocument.spreadsheetml.'
 const link=(kind,path)=>'<Relationships xmlns="'+root+'package/2006/relationships"><Relationship Id="rId1" Type="'+rel+'/'+kind+'" Target="'+path+'"/></Relationships>'
 zip.file('[Content_Types].xml','<Types xmlns="'+root+'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/xl/workbook.xml" ContentType="'+mime+'sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="'+mime+'worksheet+xml"/></Types>')
 zip.file('_rels/.rels',link('officeDocument','xl/workbook.xml'))
 zip.file('xl/workbook.xml','<workbook xmlns="'+main+'" xmlns:r="'+rel+'"><sheets><sheet name="'+name+'" sheetId="1" r:id="rId1"/></sheets></workbook>')
 zip.file('xl/_rels/workbook.xml.rels',link('worksheet','worksheets/sheet1.xml'))
 const rows=[headers,...records.map(row=>headers.map(k=>row[k]))]
 const data=rows.map((line,i)=>'<row r="'+(i+1)+'">'+line.map((x,j)=>{
  const ref=String.fromCharCode(65+j)+(i+1)
  const value=/^\$-?[\d.]+$/.test(x)?Number(x.slice(1).replaceAll('.','')):x
  return typeof value==='number'?'<c r="'+ref+'"><v>'+value+'</v></c>':'<c r="'+ref+'" t="inlineStr"><is><t>'+escapeXml(value)+'</t></is></c>'
 }).join('')+'</row>').join('')
 zip.file('xl/worksheets/sheet1.xml','<worksheet xmlns="'+main+'"><cols><col min="1" max="'+headers.length+'" width="29" customWidth="1"/></cols><sheetData>'+data+'</sheetData></worksheet>')
 const a=document.createElement('a')
 a.href=URL.createObjectURL(await zip.generateAsync({type:'blob',mimeType:mime+'sheet'}))
 a.download='FYAG-Demo-'+name+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}