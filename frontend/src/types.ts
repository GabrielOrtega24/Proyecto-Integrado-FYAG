export interface DashboardSummary {
  activeWorks: number;
  monthlyRevenue: number;
  monthlyCosts: number;
  lowStockCount: number;
  recentMovements: Movement[];
  /** `GET /dashboard/summary/` → `workProgress`; ver `DashboardWork`. */
  workProgress: DashboardWork[];
}

export interface InventoryItem {
  id: string;
  sku: string;
  name: string;
  category: string;
  stock: number;
  minimumStock: number;
  unit: string;
  location: string;
  imageUrl?: string;
}

/** Estados oficiales de `Obra.ESTADOS_OBRA`; el backend no define otros. */
export type WorkStatus = "En proceso" | "Finalizada" | "Suspendida" | "Cancelada";

/** Semáforo presupuestario de `ObraDesktopSerializer.budgetSemaphore` (RN-14). */
export type BudgetSemaphore = "VERDE" | "AMARILLO" | "ROJO" | "SIN_PRESUPUESTO";

export interface Work {
  id: string;
  code: string;
  name: string;
  client: string;
  status: WorkStatus;
  assignedTo: string;
  /** `null` cuando el rol no puede ver montos (por ejemplo, Bodega). */
  budget: number | null;
  /** % del presupuesto ya consumido; `null` sin presupuesto o sin visibilidad de costos. */
  budgetConsumedPct: number | null;
  budgetSemaphore: BudgetSemaphore | null;
}

export interface FieldWork {
  id: string;
  code: string;
  name: string;
  client: string;
  status: WorkStatus;
  assignedTo: string;
}

/** `ObraDetalleSerializer.closureChecklist` — requisitos RN-07 para finalizar. */
export interface WorkClosureChecklist {
  hasTechnician: boolean;
  hasManHours: boolean;
  hasCosts: boolean;
  hasSignedSheet: boolean;
  readyToFinalize: boolean;
  missingRequirements: string[];
}

/** `GET /works/<id>/` — ficha completa (`ObraDetalleSerializer`). */
export interface WorkDetail extends Work {
  serviceType: string;
  location: string;
  supervisor: string;
  manHours: number;
  actualCost: number | null;
  listMaterialValue: number | null;
  estimatedMargin: number | null;
  /** `fecha_creacion` (`YYYY-MM-DD`). */
  createdAt: string;
  /** `fecha_inicio` planificada (`YYYY-MM-DD`); `null` si la obra no está planificada. */
  startDate: string | null;
  /** `fecha_estimada_termino` (`YYYY-MM-DD`); `null` si la obra no está planificada. */
  estimatedEndDate: string | null;
  clientId: number;
  supervisorId: number;
  technicianId: number | null;
  closureChecklist: WorkClosureChecklist;
}

export type MovementDirection = "Ingreso" | "Egreso";

export interface Movement {
  id: string;
  date: string;
  item: string;
  /** Etiqueta legible del tipo de movimiento del kardex (`EGRESO_OBRA`, `MERMA`, ...). */
  type: string;
  /** Signo del movimiento; el backend entrega cantidades positivas y el tipo describe la dirección. */
  direction: MovementDirection;
  quantity: number;
  reference: string;
  work?: string;
  user: string;
}

/**
 * Elemento de `workProgress` en `GET /dashboard/summary/`.
 * El backend envía `progress: null` siempre: la obra no almacena porcentaje de avance,
 * así que el estado es el único indicador operativo real.
 */
export interface DashboardWork {
  name: string;
  status: WorkStatus;
}

export interface FieldReport {
  id: string;
  workId: string;
  workCode: string;
  workName: string;
  notes: string;
  hours: number;
  inventoryIssue: string;
  owner?: string;
  consumos?: FieldConsumption[];
  savedAt: string;
  evidence: { name: string; type: string; blob: Blob }[];
  checklist?: ChecklistAnswer[];
  completed?: boolean;
  customerAcceptance?: CustomerAcceptance;
}

export type ChecklistChoice = "yes" | "no" | "not_applicable";

export interface ChecklistAnswer {
  id: string;
  question: string;
  answer: ChecklistChoice;
}

export interface CustomerAcceptance {
  name: string;
  rut: string;
  signedAt: string;
  signature: Blob;
}

export interface AuthUser {
  id: string;
  rut: string;
  name: string;
  roles: string[];
  /** `ruta_destino` que envía Django para decidir la pantalla inicial del rol. */
  rutaDestino?: string;
}

export interface SelectOption {
  id: string;
  name: string;
}

/** Opciones de `GET /works/options/` (`OpcionesObraView`). */
export interface WorkOptions {
  clients: SelectOption[];
  supervisors: SelectOption[];
  technicians: SelectOption[];
  serviceTypes: SelectOption[];
  statuses: SelectOption[];
}

/** Payload exacto de `POST /inventory/items/` (`ArticuloInventarioSerializer`). */
export interface NewInventoryItem {
  sku: string;
  name: string;
  categoryId: number;
  minimumStock: number;
  unit: string;
  location: string;
}

/** Payload exacto de `POST /works/` (`ObraCreacionSerializer`). */
export interface NewWork {
  code: string;
  name: string;
  clientId: number;
  location: string;
  serviceType: string;
  supervisorId?: number;
  technicianId?: number | null;
  budget?: number;
}

/** Payload exacto de `POST /field/sheets/` (`HojaServicioCreacionSerializer`). */
export interface SheetTripChecklist {
  /** `ChecklistInputSerializer.tipo_equipo_frigorifico` (max_length=80). */
  tipo_equipo_frigorifico: string;
  /** `aprobado_operativo` se calcula en el backend desde estos valores. */
  respuestas_botones_json: Record<string, string>;
}

export interface SheetPayload {
  id_obra: number;
  /** Idempotencia del backend: un reintento con el mismo UUID no duplica la hoja. */
  uuid_offline_pwa: string;
  fecha_inicio: string;
  fecha_termino?: string;
  horas_hombre_registradas: string;
  sincronizado_offline: boolean;
  observaciones: string;
  checklists: SheetTripChecklist[];
  consumos: FieldConsumption[];
}


export type PurchaseType = "FACTURA" | "BOLETA" | "GUIA_DESPACHO";
export interface PurchaseDocument {
  id_documento_compra: number;
  tipo_doc: PurchaseType;
  folio_documento: string;
  proveedor: string;
  fecha_emision: string;
  estado_documento: string;
  monto_neto_final: string;
  monto_iva_total: string;
  monto_total: string;
  ids_guias?: number[];
  id_factura_conciliada?: number;
}
export interface PurchaseLine {
  id_articulo: number;
  cantidad: string;
  precio_unitario_lista: string;
  desc_1_pct?: string;
  desc_2_pct?: string;
  desc_3_pct?: string;
}
export interface NewPurchase {
  tipo_doc: PurchaseType;
  id_proveedor: number;
  folio_documento: string;
  fecha_emision: string;
  fecha_vencimiento?: string;
  descuento_general_pct?: string;
  desc_pronto_pago_pct?: string;
  lineas: PurchaseLine[];
  ids_guias?: number[];
}

export interface ReturnableLine {
  id_linea_factura: number;
  articulo: string;
  saldo_devolvible: string;
  costo_unitario_tasado: string;
}
export interface CreditNote {
  id_documento_compra: number;
  id_factura: number | null;
  folio_documento: string;
  estado_documento: string;
  monto_neto_final: string;
  monto_iva_total: string;
  monto_total: string;
  id_usuario_creador?: number;
  id_confirmador_nc?: number | null;
}
export interface NewCreditNote {
  id_factura: number;
  folio_documento: string;
  fecha_emision: string;
  motivo: string;
  lineas: { id_linea_factura: number; cantidad: string }[];
}

export type WorkStatusCode = "EN_PROCESO" | "FINALIZADA" | "SUSPENDIDA" | "CANCELADA";
export interface WorkStatusHistory {
  id: number;
  previousStatus: WorkStatusCode | null;
  newStatus: WorkStatusCode;
  reason: string;
  changedBy: string;
  changedAt: string;
}

export type SpecialMovementType = "MERMA" | "DEVOLUCION_PROVEEDOR" | "USO_INTERNO" | "AJUSTE_INVENTARIO";
export interface NewSpecialMovement {
  id_articulo: number;
  cantidad: string;
  tipo_movimiento: SpecialMovementType;
  motivo: string;
  destino_uso_interno?: string;
  id_obra?: number;
}
export interface NewDispatch {
  id_articulo: number;
  id_obra: number;
  cantidad: string;
  receptor_nombre?: string;
}
export interface MovementReversal {
  id: number;
  originalMovementId: number;
  compensatoryMovementId: number | null;
  sku: string;
  itemName: string;
  reason: string;
  status: "PENDIENTE" | "APROBADA" | "RECHAZADA";
  requestedBy: string;
  authorizedBy: string | null;
}

export type ReportType = "operativo" | "financiero" | "mermas" | "cuadraturas" | "rentabilidad";
export type ReportFormat = "pdf" | "xlsx";

export interface FieldCatalogItem {
  id_articulo: number;
  codigo_sku: string;
  nombre: string;
  unidad_medida: string;
  stock_disponible: number | string;
}
export interface FieldConsumption {
  id_articulo: number;
  cantidad_utilizada: string;
}
export interface FieldSyncResult {
  id_hoja_servicio: number;
  uuid_offline_pwa: string;
  discrepancias_stock: number;
}
