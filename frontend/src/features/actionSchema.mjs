// Las etiquetas se traducen aquí sin cambiar el contrato de datos.
const field=(label,type='text',required=true,wide=false,extra={})=>({label,type,required,wide,...extra})
const wide=(label,type='text',required=true)=>field(label,type,required,true)
const days=(label,max)=>field(label,'number',true,false,{integer:true,max})
export const fields={
  name:wide('Nombre'), company:wide('Razón social'), taxId:field('RUT de empresa','rut'),
  activity:wide('Giro'), address:wide('Dirección'), region:field('Región'), district:field('Comuna'), city:field('Ciudad'),
  representative:wide('Representante legal'), representativeId:field('RUT representante','rut'),
  projectsContact:field('Contacto de proyectos','text',false), financeContact:field('Contacto de finanzas','text',false),
  salesContact:field('Contacto comercial','text',false), phone:field('Teléfono','tel',false),
  bank:field('Banco','text',false), accountType:field('Tipo de cuenta','text',false),
  accountNumber:field('Número de cuenta','text',false), billingEmail:field('Correo de pagos','email',false),
  creditDays:days('Plazo de crédito (días)',32767), entity:wide('Entidad','select'),
  department:field('Área','select'), position:field('Cargo'), email:field('Correo','email'),
  personalId:field('RUT','rut'), role:wide('Perfil','select'), password:field('Contraseña temporal','password'),
  sku:field('Código interno'), barcode:field('Código de barras','text',false), category:wide('Categoría','select'),
  categoryName:wide('Categoría'), unit:field('Unidad'), zone:field('Sector'), shelf:field('Estante'),
  minimum:field('Mínimo crítico','number'), unitPrice:field('Precio de lista','number'), prefix:field('Prefijo'),
  description:wide('Descripción','textarea',false), customer:wide('Cliente','select'), net:field('Neto estimado','number'),
  margin:field('Margen esperado (%)','number',true,false,{max:100}), notes:wide('Observaciones','textarea',false),
  movement:wide('Movimiento','select'), item:wide('Artículo','select'), quantity:field('Cantidad','number'),
  reason:wide('Motivo','textarea'), activeWork:wide('Obra activa','select'), recipient:field('Recibe','text',false),
  resolution:wide('Resolución','select'), amount:field('Monto','number'), date:field('Fecha','date',false),
  method:field('Medio de pago','select'), receipt:field('Comprobante','text',false), leadTime:days('Días de anticipación',365),
  counted:field('Conteo físico','number',true,true), nextState:wide('Nuevo estado','select'), changeReason:wide('Motivo del cambio','textarea'),
  recordState:wide('Estado del registro','select'), destination:wide('Destino'), workCode:field('Código'),
  approvedQuote:wide('Presupuesto aprobado','select',false), workName:wide('Nombre de obra'),
  site:wide('Ubicación'), service:field('Servicio','select'), supervisor:field('Supervisor','select'),
  tech:field('Técnico','select',false), start:field('Inicio','date',false), end:field('Término estimado','date',false),
  hours:field('Horas','number'), budget:field('Presupuesto asignado','number',false)
}

const tax=['Información tributaria','company','taxId','activity']
const address=['Dirección comercial','address','region','district','city']
const payment=['amount','date','method','receipt','notes']
const decision=['Decisión','resolution','reason']
const groups={
  customer:[tax,address,['Representación legal','representative','representativeId'],['Contactos','projectsContact','financeContact']],
  vendor:[tax,address,['Comunicación','salesContact','phone'],['Datos de pago','bank','accountType','accountNumber','billingEmail','creditDays']],
  contact:[['Datos de contacto','name','entity','department','position','email','phone']],
  user:[['Identificación','name','personalId','email'],['Acceso','role','password']],
  item:[['Identificación','name','sku','barcode','category','unit'],['Ubicación y reposición','zone','shelf','minimum','unitPrice']],
  category:[['Categoría de artículos','categoryName','prefix','description']],
  quote:[['Condiciones comerciales','customer','net','margin','notes']],
  special:[['Operación','movement','item','quantity','reason']],
  dispatch:[['Destino y cantidad','activeWork','item','quantity','recipient']],
  requestReversal:[['Solicitud','reason']],
  resolveReversal:[decision], resolveQuote:[decision],
  pay:[['Datos del pago',...payment]], collect:[['Datos del abono',...payment]],
  sendSummary:[['Aviso de vencimientos','leadTime']],
  approveAdjustment:[['Regularización','reason']],
  registerCount:[['Cantidad observada','counted']],
  openCount:[['Nueva acta','notes']],
  changeState:[['Transición','nextState','changeReason']]
}
// Títulos heredados solo en el adaptador de apertura. El resto opera con identificadores.
const editPair=(kind,noun,surface='page',prefix='Nuevo')=>[
  ['create.'+kind,prefix+' '+noun,surface,kind,false],
  ['edit.'+kind,'Editar '+noun,surface,kind,true]
]
export const actions=[
  ...editPair('customer','cliente'),...editPair('vendor','proveedor'),...editPair('user','usuario'),
  ...editPair('item','artículo'),...editPair('work','obra','page','Nueva'),
  ...editPair('category','categoría','drawer','Nueva'),...editPair('contact','contacto','drawer'),
  ...editPair('quote','presupuesto','drawer'),
  ['report','Preparar reporte','page'],['itemDetail','Ficha de artículo','drawer'],
  ['conflictDetail','Ver discrepancia','drawer'],['sheetDetail','Hoja de servicio','drawer'],
  ['compare','Comparar cambios','drawer'],['quoteDetail','Ver presupuesto','drawer'],
  ['special','Movimiento especial','drawer'],['dispatch','Despachar a obra','drawer'],
  ['requestReversal','Solicitar reversa','drawer'],['resolveReversal','Resolver reversa','drawer'],
  ['resolveQuote','Resolver','drawer'],['issueQuote','Emitir','modal'],
  ['pay','Registrar pago','drawer'],['collect','Registrar abono','drawer'],
  ['sendSummary','Enviar resumen','drawer'],['approveAdjustment','Aprobar ajuste','drawer'],
  ['registerCount','Registrar conteo','drawer'],['openCount','Abrir conteo','drawer'],
  ['closeCount','Cerrar conteo','modal'],['changeState','Cambiar estado','drawer']
].map(([id,title,surface,kind=id,editing=false])=>({id,title,surface,kind,editing}))
const byKey=new Map(actions.flatMap(a=>[[a.id,a],[a.title,a]]))
export const actionFor=key=>byKey.get(key)
export const isFullPage=key=>actionFor(key)?.surface==='page'
export const isRequired=(key,editing)=>fields[key].required&&!(editing&&key==='password')
export function sectionsFor({kind,editing},role,values={}){
  if(kind==='work')return [
    ['Datos de la obra',...(editing?[]:['workCode','customer','approvedQuote']),'workName','site','service'],
    ['Responsables',...(role==='A'?['supervisor']:[]),'tech'],
    ...(editing?[['Planificación','start','end','hours']]:[]),
    ...(role!=='S'?[['Financiamiento','budget']]:[])
  ]
  const sections=(groups[kind]||[]).map(row=>row.filter(k=>!(editing&&k==='personalId')))
  if(editing&&kind!=='quote')sections.push(['Disponibilidad','recordState'])
  if(kind==='special'&&values.movement==='Uso interno')sections[0].push('destination')
  return sections
}
