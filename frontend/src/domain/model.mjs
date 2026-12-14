export const roles = {
  A: 'Administrador General',
  F: 'Administrativo y Finanzas',
  B: 'Administrador de Bodega',
  S: 'Supervisor de Obras',
  T: 'Técnico de Terreno',
  C: 'Perfil Consulta'
};
export const person = {
  A: 'Isabel Rojas',
  F: 'Diego Luna',
  B: 'José Núñez',
  S: 'Ana Silva',
  T: 'Camila Soto',
  C: 'Mario Vera'
};
export const services = ['Proyecto', 'Mantención', 'Climatización', 'Proyecto eléctrico', 'Emergencia', 'Garantía', 'Venta de repuestos', 'Mejoras'];
export const sections = [['Inicio', 'resumen', 'Resumen', 'layout-dashboard', 'AF'], ['Inicio', 'alertas', 'Alertas', 'bell', 'AF'], ['Operación', 'obras', 'Obras', 'briefcase-business', 'AFBSC'], ['Operación', 'hojas', 'Hojas de servicio', 'clipboard-list', 'ASC'], ['Operación', 'inventario', 'Inventario', 'boxes', 'AFBS'], ['Operación', 'cardex', 'Kardex', 'arrow-left-right', 'ABC'], ['Operación', 'cuadraturas', 'Cuadraturas', 'clipboard-check', 'AB'], ['Operación', 'incidencias', 'Discrepancias', 'triangle-alert', 'ABSC'], ['Gestión', 'compras', 'Compras', 'shopping-cart', 'AFB'], ['Gestión', 'solicitudes', 'Requerimientos', 'clipboard-pen', 'AF'], ['Gestión', 'presupuestos', 'Presupuestos', 'receipt-text', 'AFSC'], ['Gestión', 'finanzas', 'Finanzas', 'wallet', 'AFC'], ['Gestión', 'maestros', 'Clientes y proveedores', 'contact', 'AF'], ['Control', 'reportes', 'Reportes', 'chart-no-axes-combined', 'AFC'], ['Control', 'bitacora', 'Bitácora', 'history', 'AC'], ['Control', 'usuarios', 'Usuarios', 'users-round', 'A'], ['Terreno', 'terreno', 'Mis obras', 'briefcase-business', 'T'], ['Terreno', 'cola', 'Envíos', 'cloud-upload', 'T'], ['Cuenta', 'perfil', 'Mi perfil', 'user-round', 'AFBSCT']];
export const allowed = (r, k) => sections.some(s => s[1] === k && s[4].includes(r));
export const home = r => ({
  A: 'resumen',
  F: 'finanzas',
  B: 'inventario',
  S: 'obras',
  C: 'bitacora',
  T: 'terreno'
})[r];
export const money = v => v == null ? '—' : '$' + new Intl.NumberFormat('es-CL', {
  maximumFractionDigits: 0
}).format(v);
export const spent = (cost, budget) => cost == null || !budget ? '—' : (cost * 100 / budget).toLocaleString('es-CL', {
  maximumFractionDigits: 2
}) + ' %';
export const level = (cost, budget) => !budget || cost == null ? 'neutral' : cost > budget ? 'red' : cost >= budget * .8 ? 'amber' : 'green';
export function totals(quantity, price, discounts) {
  const net = Math.round(discounts.reduce((n, d) => n * (1 - Number(d) / 100), quantity * price) * 100) / 100;
  return {
    net,
    iva: Math.round(net * 19) / 100,
    total: Math.round(net * 119) / 100
  };
}
export function transitions(status, role) {
  if (!['A', 'S'].includes(role)) return [];
  return status === 'En proceso' ? ['Finalizada', 'Suspendida', 'Cancelada'] : status === 'Suspendida' ? ['En proceso', 'Cancelada'] : role === 'A' ? ['En proceso'] : [];
}
export const rows = [['038', 'Cámara de frío N° 3', 'Frutícola Las Palmas', 'Chillán', 'Mantención', 12500000, 10875000, 'En proceso', 'Camila Soto', 'Ana Silva', '16 dic', false], ['037', 'Climatización de packing', 'Agrícola El Roble', 'San Carlos', 'Climatización', 10000000, 6100000, 'En proceso', 'Nicolás Díaz', 'Ana Silva', '18 dic', true], ['036', 'Túnel de congelado', 'Exportadora Andina', 'Bulnes', 'Proyecto', 8000000, 8400000, 'En proceso', 'Tomás Ruiz', 'Pablo León', '21 dic', true], ['035', 'Central de compresores', 'Frutícola Las Palmas', 'Chillán', 'Mejoras', 14400000, 7632000, 'En proceso', 'Camila Soto', 'Ana Silva', '23 dic', false], ['034', 'Tablero de control', 'AgroSur', 'Coihueco', 'Proyecto eléctrico', 6200000, 2046000, 'En proceso', 'Nicolás Díaz', 'Pablo León', '28 dic', false], ['033', 'Evaporador de cámara 4', 'Alimentos Itata', 'Quillón', 'Garantía', null, null, 'Suspendida', 'Tomás Ruiz', 'Pablo León', '—', false], ['032', 'Recambio de válvula', 'Agrícola Santa Inés', 'Chillán', 'Emergencia', 850000, 655000, 'Finalizada', 'Camila Soto', 'Ana Silva', '10 dic', true], ['031', 'Sala de máquinas', 'Alimentos Itata', 'Quillón', 'Proyecto', 5500000, 0, 'Cancelada', 'Tomás Ruiz', 'Pablo León', '—', false]].map(([id, name, client, city, type, budget, cost, status, tech, supervisor, end, signed]) => ({
  id,
  name,
  client,
  city,
  type,
  budget,
  cost,
  status,
  tech,
  supervisor,
  end,
  signed
}));
export const stock = [['REF-014', 'Válvula de expansión', 'Refrigeración', 'A-03', 4, 1, 3, 'un'], ['CLI-082', 'Filtro de aire 20 × 20', 'Climatización', 'B-12', 6, 0, 8, 'un'], ['ELE-024', 'Cable EVA 2,5 mm²', 'Electricidad', 'C-04', 120, 14, 30, 'm'], ['REF-051', 'Refrigerante R-134a', 'Refrigeración', 'A-07', 22, 2, 10, 'kg'], ['FIT-022', 'Codo de cobre ⅝″', 'Fitting', 'D-09', 52, 4, 15, 'un']];
export const active = w => w.status === 'En proceso';
export const code = w => w.code ?? 'OB-2026-' + w.id;
export const visibleWorks = (role, list) => list.filter(w => role === 'S' ? w.supervisor === person.S : role === 'B' ? active(w) : role === 'T' ? w.tech === person.T : true);
export const criticalItems = items => items.filter(a => a[4] - a[5] <= a[6]);
export function makeAlerts(items) {
  const critical = criticalItems(items);
  return [['triangle-alert', 'red', 'Presupuesto excedido', 'Túnel de congelado | 105 %', 'obras/036', 'Obras'], ...(critical.length ? [['package-x', 'amber', critical.length === 1 ? 'Un artículo en nivel crítico' : critical.length + ' artículos en nivel crítico', critical.map(a => a[1]).join(' | '), 'inventario/critico', 'Bodega']] : []), ['calendar-days', 'blue', 'Factura por vencer', 'F-4812 | 15 dic | $1.428.000', 'finanzas/pagar', 'Finanzas']];
}
export const alerts = makeAlerts(stock);
