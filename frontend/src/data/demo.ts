import type { DashboardSummary, FieldWork, InventoryItem, Movement, SelectOption, Work, WorkOptions } from "../types";

export const demoItems: InventoryItem[] = [
  { id: "1", sku: "REF-001", name: "Gas refrigerante R-404A", category: "Refrigeración", stock: 8, minimumStock: 5, unit: "cilindro", location: "Bodega A · Est. 03" },
  { id: "2", sku: "ELE-014", name: "Contactor trifásico 32A", category: "Electricidad", stock: 3, minimumStock: 6, unit: "unidad", location: "Bodega A · Est. 08" },
  { id: "3", sku: "HER-006", name: "Filtro deshidratador 1/2”", category: "Refrigeración", stock: 14, minimumStock: 8, unit: "unidad", location: "Bodega B · Est. 02" },
  { id: "4", sku: "ELE-021", name: "Cable EVA 3 x 2,5 mm", category: "Electricidad", stock: 2, minimumStock: 4, unit: "rollo", location: "Bodega A · Est. 11" },
  { id: "5", sku: "REF-018", name: "Válvula solenoide 3/8”", category: "Refrigeración", stock: 11, minimumStock: 4, unit: "unidad", location: "Bodega B · Est. 05" },
  { id: "6", sku: "HER-012", name: "Aislante elastomérico 1/2”", category: "Materiales", stock: 22, minimumStock: 10, unit: "metro", location: "Bodega C · Est. 01" }
];

export const demoWorks: Work[] = [
  { id: "1", code: "OB-2025-024", name: "Mantención cámaras frigoríficas", client: "Agrícola Los Robles", status: "En proceso", assignedTo: "Carlos Muñoz", budget: 12800000, budgetConsumedPct: 64, budgetSemaphore: "VERDE" },
  { id: "2", code: "OB-2025-021", name: "Instalación sistema de frío", client: "Frutícola San Pedro", status: "En proceso", assignedTo: "Daniela Rojas", budget: 8600000, budgetConsumedPct: 88, budgetSemaphore: "AMARILLO" },
  { id: "3", code: "OB-2025-019", name: "Reparación unidad condensadora", client: "Packing Valle Verde", status: "Finalizada", assignedTo: "Luis Herrera", budget: 4200000, budgetConsumedPct: 104, budgetSemaphore: "ROJO" },
  { id: "4", code: "OB-2025-028", name: "Diagnóstico equipo industrial", client: "AgroSur Ltda.", status: "Suspendida", assignedTo: "Sin asignar", budget: 3150000, budgetConsumedPct: null, budgetSemaphore: "SIN_PRESUPUESTO" },
  { id: "5", code: "OB-2025-030", name: "Reposición de repuestos eléctricos", client: "Agrícola Los Robles", status: "Cancelada", assignedTo: "Daniela Rojas", budget: 1450000, budgetConsumedPct: 41, budgetSemaphore: "VERDE" }
];

export const demoFieldWorks: FieldWork[] = demoWorks
  .filter((work) => work.assignedTo !== "Sin asignar" && work.status === "En proceso")
  .map(({ id, code, name, client, status, assignedTo }) => ({ id, code, name, client, status, assignedTo }));

export const demoMovements: Movement[] = [
  { id: "1", date: "Hoy, 10:42", item: "Gas refrigerante R-404A", type: "Egreso obra", direction: "Egreso", quantity: 2, reference: "Vale #VE-0084", work: "OB-2025-024", user: "Carlos Muñoz" },
  { id: "2", date: "Hoy, 09:18", item: "Filtro deshidratador 1/2”", type: "Ingreso", direction: "Ingreso", quantity: 10, reference: "Compra #OC-0312", user: "María González" },
  { id: "3", date: "Ayer, 16:35", item: "Contactor trifásico 32A", type: "Egreso obra", direction: "Egreso", quantity: 1, reference: "Vale #VE-0083", work: "OB-2025-021", user: "Daniela Rojas" },
  { id: "4", date: "Ayer, 14:02", item: "Aislante elastomérico 1/2”", type: "Ingreso", direction: "Ingreso", quantity: 15, reference: "Compra #OC-0310", user: "María González" }
];

/** `GET /inventory/categories/` en modo demostración. */
export const demoCategories: SelectOption[] = [
  { id: "1", name: "Refrigeración" },
  { id: "2", name: "Electricidad" },
  { id: "3", name: "Herramientas" },
  { id: "4", name: "Materiales" }
];

const demoPeople = Array.from(new Set(demoWorks.map((work) => work.assignedTo).filter((name) => name !== "Sin asignar")));

/** `GET /works/options/` en modo demostración. */
export const demoWorkOptions: WorkOptions = {
  clients: Array.from(new Set(demoWorks.map((work) => work.client))).map((name, index) => ({
    id: String(index + 1),
    name
  })),
  supervisors: demoPeople.map((name, index) => ({ id: String(index + 1), name })),
  technicians: demoPeople.map((name, index) => ({ id: String(index + 1), name })),
  serviceTypes: [
    { id: "PROYECTO", name: "Proyecto" },
    { id: "MANTENCION", name: "Mantención" },
    { id: "CLIMATIZACION", name: "Climatización" },
    { id: "ELECTRICO", name: "Proyecto eléctrico" },
    { id: "EMERGENCIA", name: "Emergencia" },
    { id: "GARANTIA", name: "Garantía" },
    { id: "REPUESTOS", name: "Venta de repuestos" },
    { id: "MEJORAS", name: "Mejoras" }
  ],
  statuses: [
    { id: "EN_PROCESO", name: "En proceso" },
    { id: "FINALIZADA", name: "Finalizada" },
    { id: "SUSPENDIDA", name: "Suspendida" },
    { id: "CANCELADA", name: "Cancelada" }
  ]
};

export const demoSummary: DashboardSummary = {
  activeWorks: demoWorks.filter((work) => work.status === "En proceso").length,
  monthlyRevenue: 28450000,
  monthlyCosts: 17320000,
  lowStockCount: demoItems.filter((item) => item.stock <= item.minimumStock).length,
  recentMovements: demoMovements.slice(0, 4),
  // `GET /dashboard/summary/` devuelve las últimas obras registradas, sin filtrar por estado.
  workProgress: demoWorks.map(({ name, status }) => ({ name, status }))
};
