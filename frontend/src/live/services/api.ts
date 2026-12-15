import { demoCategories, demoFieldWorks, demoItems, demoMovements, demoSummary, demoWorkOptions, demoWorks } from "../data/demo";
import { getAccessToken, getRefreshToken, refreshAccessToken } from "./authSession";
import { buildSheetPayload } from "./fieldPayload";
import type {
  AccountProfile,
  AuditEntry,
  BudgetSemaphore,
  CreditNote,
  DashboardSummary,
  FieldCatalogItem,
  FieldReport,
  FieldSyncResult,
  FieldWork,
  InventoryItem,
  Movement,
  MovementDirection,
  MovementReversal,
  NewCreditNote,
  NewDispatch,
  NewInventoryItem,
  NewPurchase,
  NewSpecialMovement,
  NewWork,
  PurchaseDocument,
  PurchaseType,
  ReportFormat,
  ReportType,
  ReturnableLine,
  SelectOption,
  ServiceSheet,
  Work,
  WorkDetail,
  WorkDispatch,
  WorkOptions,
  WorkStatus,
  WorkStatusCode,
  WorkStatusHistory,
  WorkUpdate
} from "../types";

import { apiBaseUrl } from "./apiConfig";
export { isDemoMode } from "./apiConfig";

type RawRecord = Record<string, unknown>;

/**
 * Django resuelve `CommonMiddleware` (APPEND_SLASH) con un 301, y el navegador
 * convierte un 301 de POST en GET. Todas las rutas de la API llevan barra final.
 */
function withTrailingSlash(path: string) {
  const [route, query] = path.split("?", 2);
  const normalized = route.endsWith("/") ? route : `${route}/`;
  return query === undefined ? normalized : `${normalized}?${query}`;
}

/** DRF serializa `Decimal` como string cuando no usa `coerce_to_string=False`. */
function toNumber(value: unknown): number {
  if (typeof value === "number") return Number.isFinite(value) ? value : 0;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  return 0;
}

function toText(value: unknown, fallback = ""): string {
  if (typeof value === "string") return value;
  if (typeof value === "number") return String(value);
  return fallback;
}

/** Campos que el backend oculta por permisos llegan como `null`, no como cero. */
function toNullableNumber(value: unknown): number | null {
  return value == null ? null : toNumber(value);
}

/** Fechas opcionales: cadena vacía y `null` se tratan igual. */
function toNullableText(value: unknown): string | null {
  const text = toText(value).trim();
  return text === "" ? null : text;
}

const WORK_STATUS_BY_CODE: Record<string, WorkStatus> = {
  EN_PROCESO: "En proceso",
  FINALIZADA: "Finalizada",
  SUSPENDIDA: "Suspendida",
  CANCELADA: "Cancelada"
};

const BUDGET_SEMAPHORES = ["VERDE", "AMARILLO", "ROJO", "SIN_PRESUPUESTO"] as const;

/** El semáforo llega como código; cualquier otro valor se descarta. */
function toBudgetSemaphore(value: unknown): BudgetSemaphore | null {
  const raw = toText(value).trim().toUpperCase();
  return (BUDGET_SEMAPHORES as readonly string[]).includes(raw) ? (raw as BudgetSemaphore) : null;
}

/** `ObraDesktopSerializer` devuelve el código crudo (`EN_PROCESO`), no la etiqueta. */
function toWorkStatus(value: unknown): WorkStatus {
  const raw = toText(value).trim().toUpperCase();
  return WORK_STATUS_BY_CODE[raw] ?? "En proceso";
}

const MOVEMENT_TYPE_BY_CODE: Record<string, { label: string; direction: MovementDirection }> = {
  INGRESO: { label: "Ingreso", direction: "Ingreso" },
  EGRESO_OBRA: { label: "Egreso obra", direction: "Egreso" },
  REVERSA: { label: "Reversa", direction: "Ingreso" },
  MERMA: { label: "Merma", direction: "Egreso" },
  DEVOLUCION_PROVEEDOR: { label: "Devolución", direction: "Egreso" },
  USO_INTERNO: { label: "Uso interno", direction: "Egreso" },
  CAMBIO_OBRA: { label: "Cambio de obra", direction: "Egreso" },
  AJUSTE_INVENTARIO: { label: "Ajuste inventario", direction: "Egreso" }
};

/** `MovimientoCardex.TIPOS_MOVIMIENTO` llega como código; el kardex muestra la etiqueta. */
function toMovementType(value: unknown, quantity: number) {
  const raw = toText(value).trim().toUpperCase();
  const mapped = MOVEMENT_TYPE_BY_CODE[raw] ?? {
    label: raw ? raw.replace(/_/g, " ").toLowerCase() : "Movimiento",
    direction: "Egreso" as MovementDirection
  };
  // El ajuste de inventario lleva el signo en `cantidad`, no en el tipo.
  const direction: MovementDirection =
    quantity < 0 ? "Egreso" : quantity > 0 ? "Ingreso" : mapped.direction;
  return { label: mapped.label, direction };
}

const movementDateFormatter = new Intl.DateTimeFormat("es-CL", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit"
});

/** El kardex entrega ISO-8601; la tabla del prototipo muestra fecha y hora local. */
function toMovementDate(value: unknown): string {
  const raw = toText(value).trim();
  if (!raw) return "";
  const parsed = new Date(raw);
  return Number.isNaN(parsed.getTime()) ? raw : movementDateFormatter.format(parsed);
}

type InventoryItemResponse = Omit<InventoryItem, "imageUrl"> & {
  imageUrl?: string | null;
  image_url?: string | null;
  image?: string | null;
};

function normalizeInventoryItem(item: InventoryItemResponse): InventoryItem {
  const { imageUrl, image_url, image, ...fields } = item;
  return {
    ...fields,
    id: toText(fields.id),
    stock: toNumber(fields.stock),
    stockComprometido: fields.stockComprometido == null ? undefined : toNumber(fields.stockComprometido),
    stockDisponible: fields.stockDisponible == null ? undefined : toNumber(fields.stockDisponible),
    stockStatus:
      fields.stockStatus === "CRITICAL" || fields.stockStatus === "LOW" || fields.stockStatus === "OK"
        ? fields.stockStatus
        : undefined,
    minimumStock: toNumber(fields.minimumStock),
    imageUrl: imageUrl ?? image_url ?? image ?? undefined
  };
}

function normalizeWork(raw: RawRecord): Work {
  return {
    id: toText(raw.id),
    code: toText(raw.code),
    name: toText(raw.name),
    client: toText(raw.client),
    clientId: raw.clientId == null ? undefined : toNumber(raw.clientId),
    status: toWorkStatus(raw.status),
    assignedTo: toText(raw.assignedTo) || "Sin asignar",
    budget: raw.budget == null ? null : toNumber(raw.budget),
    actualCost: raw.actualCost == null ? null : toNumber(raw.actualCost),
    budgetConsumedPct: raw.budgetConsumedPct == null ? null : toNumber(raw.budgetConsumedPct),
    budgetSemaphore: toBudgetSemaphore(raw.budgetSemaphore)
  };
}

/** `ObraTecnicoSerializer` expone `assignedTo` (técnico responsable) sin costos. */
function normalizeFieldWork(raw: RawRecord, assignedTo: string): FieldWork {
  return {
    id: toText(raw.id),
    code: toText(raw.code),
    name: toText(raw.name),
    client: toText(raw.client),
    clientId: raw.clientId == null ? undefined : toNumber(raw.clientId),
    status: toWorkStatus(raw.status),
    assignedTo: toText(raw.assignedTo) || assignedTo || "Sin asignar"
  };
}

/** `GET /works/<id>/` — `ObraDetalleSerializer` con checklist de cierre RN-07. */
function normalizeWorkDetail(raw: RawRecord): WorkDetail {
  const checklist = (raw.closureChecklist ?? {}) as RawRecord;
  const missing = Array.isArray(checklist.missingRequirements) ? checklist.missingRequirements : [];
  return {
    ...normalizeWork(raw),
    serviceType: toText(raw.serviceType),
    location: toText(raw.location),
    supervisor: toText(raw.supervisor),
    manHours: toNumber(raw.manHours),
    actualCost: toNullableNumber(raw.actualCost),
    listMaterialValue: toNullableNumber(raw.listMaterialValue),
    estimatedMargin: toNullableNumber(raw.estimatedMargin),
    createdAt: toText(raw.createdAt),
    startDate: toNullableText(raw.startDate),
    estimatedEndDate: toNullableText(raw.estimatedEndDate),
    clientId: toNumber(raw.clientId),
    supervisorId: toNumber(raw.supervisorId),
    technicianId: toNullableNumber(raw.technicianId),
    closureChecklist: {
      hasTechnician: checklist.hasTechnician === true,
      hasManHours: checklist.hasManHours === true,
      hasCosts: checklist.hasCosts === true,
      hasSignedSheet: checklist.hasSignedSheet === true,
      readyToFinalize: checklist.readyToFinalize === true,
      missingRequirements: (missing as unknown[]).map((item) => toText(item))
    }
  };
}

/** `EgresoObraResumenSerializer` — material despachado; costos ocultos llegan como `null`. */
function normalizeWorkDispatch(raw: RawRecord): WorkDispatch {
  return {
    id: toNumber(raw.id),
    sku: toText(raw.sku),
    itemName: toText(raw.itemName),
    quantity: toNumber(raw.quantity),
    pmpCost: toNullableNumber(raw.pmpCost),
    listValue: toNullableNumber(raw.listValue),
    receiver: toText(raw.receiver),
    dispatchedAt: toText(raw.dispatchedAt)
  };
}

function toRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}

function toRecordList(value: unknown): RawRecord[] {
  return Array.isArray(value) ? (value as RawRecord[]) : [];
}

/** `HojaServicioDetalleSerializer` — checklist, consumos y evidencias de la hoja. */
function normalizeServiceSheet(raw: RawRecord): ServiceSheet {
  return {
    id: toNumber(raw.id_hoja_servicio),
    workCode: toText(raw.obra_codigo),
    workName: toText(raw.obra_nombre),
    technician: toText(raw.tecnico_nombre),
    startedAt: toText(raw.fecha_inicio),
    finishedAt: toNullableText(raw.fecha_termino),
    manHours: toNumber(raw.horas_hombre_registradas),
    syncedOffline: raw.sincronizado_offline === true,
    notes: toText(raw.observaciones),
    checklists: toRecordList(raw.checklists).map((item) => ({
      id: toNumber(item.id_checklist),
      equipmentType: toText(item.tipo_equipo_frigorifico),
      answers: toRecord(item.respuestas_botones_json),
      approved: item.aprobado_operativo === true,
      recordedAt: toText(item.fecha_registro)
    })),
    consumptions: toRecordList(raw.consumos).map((item) => ({
      id: toNumber(item.id_consumo),
      itemId: toNumber(item.id_articulo),
      sku: toText(item.sku),
      itemName: toText(item.articulo_nombre),
      quantity: toNumber(item.cantidad_utilizada),
      discrepancy: item.alerta_discrepancia_stock === true,
      discrepancyNote: toText(item.observacion_discrepancia)
    })),
    evidences: toRecordList(raw.evidencias).map((item) => ({
      id: toNumber(item.id_evidencia),
      type: toText(item.tipo_evidencia),
      uri: toText(item.s3_object_key_uri),
      sha256: toText(item.hash_sha256_integridad),
      sizeKb: toNumber(item.peso_kb),
      signerName: toText(item.firmante_nombre),
      signerRut: toText(item.firmante_rut),
      uploadedAt: toText(item.fecha_subida)
    }))
  };
}

/** `GET /auth/me/` — perfil del usuario con su rol y permisos. */
function normalizeAccountProfile(raw: RawRecord): AccountProfile {
  const permissions = toRecord(raw.permisos);
  return {
    id: toText(raw.id_usuario),
    rut: toText(raw.rut),
    name: toText(raw.nombre_completo),
    email: toText(raw.email),
    role: toText(raw.rol),
    accessLevel: toNumber(raw.nivel_acceso),
    permissions: Object.fromEntries(
      Object.entries(permissions).map(([key, value]) => [key, value === true])
    ),
    landingRoute: toText(raw.ruta_destino)
  };
}

/** `BitacoraAuditoriaSerializer` — el endpoint devuelve snake_case y paginado. */
function normalizeAuditEntry(raw: RawRecord): AuditEntry {
  return {
    id: toNumber(raw.id_bitacora),
    happenedAt: toText(raw.fecha_hora),
    userName: toText(raw.usuario_nombre),
    userRut: toText(raw.usuario_rut),
    entity: toText(raw.entidad_afectada),
    recordId: toText(raw.id_registro_afectado),
    action: toText(raw.accion),
    previousValue: raw.valor_anterior_json == null ? null : toRecord(raw.valor_anterior_json),
    newValue: toRecord(raw.valor_nuevo_json),
    reason: toText(raw.motivo),
    originIp: toText(raw.ip_origen)
  };
}

function normalizeMovement(raw: RawRecord): Movement {
  const quantity = toNumber(raw.quantity);
  const { label, direction } = toMovementType(raw.type, quantity);
  return {
    id: toText(raw.id),
    date: toMovementDate(raw.date),
    item: toText(raw.item),
    type: label,
    direction,
    quantity: Math.abs(quantity),
    reference: toText(raw.reference),
    work: typeof raw.work === "string" && raw.work ? raw.work : undefined,
    user: toText(raw.user)
  };
}

function normalizeSummary(raw: RawRecord): DashboardSummary {
  // El backend envía `progress: null` en cada obra; solo se conserva el estado real.
  const workProgress = Array.isArray(raw.workProgress)
    ? (raw.workProgress as RawRecord[]).map((entry) => ({
        name: toText(entry.name),
        status: toWorkStatus(entry.status)
      }))
    : [];
  const recentMovements = Array.isArray(raw.recentMovements)
    ? (raw.recentMovements as RawRecord[]).map(normalizeMovement)
    : [];
  return {
    activeWorks: toNumber(raw.activeWorks),
    monthlyRevenue: toNumber(raw.monthlyRevenue),
    monthlyCosts: toNumber(raw.monthlyCosts),
    lowStockCount: toNumber(raw.lowStockCount),
    recentMovements,
    workProgress
  };
}

function normalizeOption(raw: RawRecord): SelectOption {
  return {
    id: toText(raw.id, toText(raw.value)),
    name: toText(raw.name, toText(raw.label))
  };
}

function normalizeOptionList(value: unknown): SelectOption[] {
  return Array.isArray(value) ? (value as RawRecord[]).map(normalizeOption) : [];
}

/** `GET /works/options/` (`OpcionesObraView`) ya devuelve `{ id, name }`. */
function normalizeWorkOptions(raw: RawRecord): WorkOptions {
  return {
    clients: normalizeOptionList(raw.clients),
    supervisors: normalizeOptionList(raw.supervisors),
    technicians: normalizeOptionList(raw.technicians),
    serviceTypes: normalizeOptionList(raw.serviceTypes),
    statuses: normalizeOptionList(raw.statuses)
  };
}

function describeError(payload: unknown): string {
  if (typeof payload === "string") return payload;
  if (Array.isArray(payload)) return payload.map(describeError).filter(Boolean).join(" ");
  if (payload && typeof payload === "object") {
    return Object.entries(payload).map(([field, value]) => {
      const detail = describeError(value);
      return detail && !["detail", "error", "non_field_errors"].includes(field)
        ? `${field}: ${detail}`
        : detail;
    }).filter(Boolean).join(" ");
  }
  return "";
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly fields: Record<string, string> = {}) {
    super(message);
  }
}

async function requestResponse(path: string, init?: RequestInit, retried = false): Promise<Response> {
  if (!apiBaseUrl) throw new Error("Esta acción requiere una conexión con la API.");

  const headers = new Headers(init?.headers);
  if (!headers.has("Accept")) headers.set("Accept", "application/json");
  if (init?.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const accessToken = getAccessToken();
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  const response = await fetch(`${apiBaseUrl}${withTrailingSlash(path)}`, { ...init, headers });

  if (response.status === 401 && !retried && getRefreshToken()) {
    if (accessToken !== getAccessToken() || await refreshAccessToken()) {
      return requestResponse(path, init, true);
    }
  }

  if (!response.ok) {
    const payload: unknown = response.headers.get("content-type")?.includes("json")
      ? await response.json().catch(() => undefined)
      : undefined;
    const fields = payload && typeof payload === "object" && !Array.isArray(payload)
      ? Object.fromEntries(Object.entries(payload).map(([key, value]) => [key, describeError(value)])) : {};
    throw new ApiError(response.status, describeError(payload) || "La API respondió con error " + response.status + ".", fields);
  }
  return response;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await requestResponse(path, init);
  return response.json() as Promise<T>;
}

function post<T>(path: string, payload?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: payload === undefined ? undefined : JSON.stringify(payload)
  });
}

async function download(path: string, fallbackName: string): Promise<void> {
  const response = await requestResponse(path, { headers: { Accept: "*/*" } });
  const blob = await response.blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = response.headers.get("content-disposition")?.match(/filename="([^"]+)"/)?.[1] ?? fallbackName;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export const api = {
  getCurrentUser: () =>
    apiBaseUrl
      ? request<unknown>("/auth/me/")
      : Promise.reject(new Error("Configura VITE_API_BASE_URL para verificar la sesión.")),
  /** Perfil completo (`/auth/me/`): rol, nivel de acceso y permisos RBAC. */
  getAccountProfile: () =>
    apiBaseUrl
      ? request<RawRecord>("/auth/me/").then(normalizeAccountProfile)
      : Promise.reject(new Error("El perfil requiere una conexión con la API.")),
  /** Hojas de servicio visibles para el usuario; el rol técnico solo ve las propias. */
  getFieldSheets: () =>
    apiBaseUrl
      ? request<RawRecord[]>("/field/sheets/").then((rows) => rows.map(normalizeServiceSheet))
      : Promise.reject(new Error("Las hojas de servicio requieren una conexión con la API.")),
  getDashboard: () =>
    apiBaseUrl
      ? request<RawRecord>("/dashboard/summary/").then(normalizeSummary)
      : Promise.resolve(demoSummary),
  getInventory: () =>
    apiBaseUrl
      ? request<InventoryItemResponse[]>("/inventory/items/").then((items) => items.map(normalizeInventoryItem))
      : Promise.resolve(demoItems),
  getCategories: () =>
    apiBaseUrl
      ? request<RawRecord[]>("/inventory/categories/").then((categories) => categories.map(normalizeOption))
      : Promise.resolve(demoCategories),
  getWorkOptions: () =>
    apiBaseUrl
      ? request<RawRecord>("/works/options/").then(normalizeWorkOptions)
      : Promise.resolve(demoWorkOptions),
  getWorks: () =>
    apiBaseUrl
      ? request<RawRecord[]>("/works/").then((works) => works.map(normalizeWork))
      : Promise.resolve(demoWorks),
  getWorkDetail: (id: string) =>
    apiBaseUrl
      ? request<RawRecord>(`/works/${id}/`).then(normalizeWorkDetail)
      : Promise.reject(new Error("La ficha de obra requiere una conexión con la API.")),
  /** Edición controlada de una obra abierta (`PATCH /works/<id>/`, RN-10). */
  updateWork: (id: string, changes: WorkUpdate) =>
    apiBaseUrl
      ? request<RawRecord>(`/works/${id}/`, { method: "PATCH", body: JSON.stringify(changes) }).then(normalizeWorkDetail)
      : Promise.reject(new Error("La edición de obra requiere una conexión con la API.")),
  getFieldWorks: (assignedTo = "") =>
    apiBaseUrl
      ? request<RawRecord[]>("/field/my-works/").then((works) =>
          works.map((work) => normalizeFieldWork(work, assignedTo))
        )
      : Promise.resolve(demoFieldWorks),
  getMovements: () =>
    apiBaseUrl
      ? request<RawRecord[]>("/inventory/movements/").then((movements) => movements.map(normalizeMovement))
      : Promise.resolve(demoMovements),
  createInventoryItem: (item: NewInventoryItem) => {
    if (!apiBaseUrl) {
      const category = demoCategories.find((entry) => Number(entry.id) === item.categoryId)?.name ?? "Sin categoría";
      return Promise.resolve({
        id: crypto.randomUUID(),
        sku: item.sku,
        name: item.name,
        category,
        stock: 0,
        minimumStock: item.minimumStock,
        unit: item.unit,
        location: item.location
      });
    }
    // `ArticuloInventarioSerializer` espera `categoryId` (PK de `Categoria`), no el nombre.
    return request<InventoryItemResponse>("/inventory/items/", {
      method: "POST",
      body: JSON.stringify(item)
    }).then(normalizeInventoryItem);
  },
  createWork: (work: NewWork) => {
    if (!apiBaseUrl) {
      const client = demoWorkOptions.clients.find((option) => Number(option.id) === work.clientId)?.name ?? "Cliente";
      const technician =
        work.technicianId === null || work.technicianId === undefined
          ? undefined
          : demoWorkOptions.technicians.find((option) => Number(option.id) === work.technicianId)?.name;
      return Promise.resolve({
        id: crypto.randomUUID(),
        code: work.code,
        name: work.name,
        client,
        status: "En proceso" as const,
        assignedTo: technician ?? "Sin asignar",
        budget: work.budget ?? 0,
        budgetConsumedPct: 0,
        budgetSemaphore: "VERDE" as const
      });
    }
    return request<RawRecord>("/works/", { method: "POST", body: JSON.stringify(work) }).then(normalizeWork);
  },
  getPurchaseSuppliers: () =>
    request<{ id_proveedor: number; razon_social: string }[]>("/compras/proveedores/").then((suppliers) =>
      suppliers.map(({ id_proveedor, razon_social }) => ({ id: String(id_proveedor), name: razon_social }))
    ),
  getPurchases: (type: PurchaseType) =>
    request<PurchaseDocument[]>(`/compras/documentos/?tipo_doc=${type}`),
  createPurchase: (purchase: NewPurchase) => post<PurchaseDocument>("/compras/documentos/", purchase),
  confirmPurchase: (id: number) => post(`/compras/documentos/${id}/confirmar/`),
  getCreditNotes: () => request<CreditNote[]>("/compras/notas-credito/"),
  searchPurchases: (type: PurchaseType | "NOTA_CREDITO", pagina: number, buscar = "") => {
    const params = new URLSearchParams({pagina:String(pagina), buscar});
    if(type!=="NOTA_CREDITO") params.set("tipo_doc",type);
    return request<{results:(PurchaseDocument | CreditNote)[]; pagina:number; hay_siguiente:boolean}>("/compras/" + (type==="NOTA_CREDITO"?"notas-credito":"documentos") + "/?" + params);
  },
  getPurchaseDraft: (id:number) => request<NewPurchase>("/compras/documentos/"+id+"/"),
  getCreditDraft: (id:number) => request<NewCreditNote>("/compras/notas-credito/"+id+"/"),
  updatePurchaseDraft: (id:number, data:NewPurchase) => request("/compras/documentos/"+id+"/",{method:"PATCH",body:JSON.stringify(data)}),
  updateCreditDraft: (id:number, data:NewCreditNote) => request("/compras/notas-credito/"+id+"/",{method:"PATCH",body:JSON.stringify(data)}),
  getReturnableLines: (id: number) =>
    request<ReturnableLine[]>(`/compras/notas-credito/facturas/${id}/lineas/`),
  createCreditNote: (note: NewCreditNote) => post<CreditNote>("/compras/notas-credito/", note),
  confirmCreditNote: (id: number) => post(`/compras/notas-credito/${id}/confirmar/`),
  getWorkHistory: (id: string) => request<WorkStatusHistory[]>(`/works/${id}/history/`),
  /** Materiales despachados e imputados a la obra (`EgresoObraResumenSerializer`). */
  getWorkDispatches: (id: string) =>
    request<RawRecord[]>(`/works/${id}/dispatches/`).then((rows) => rows.map(normalizeWorkDispatch)),
  /** Hojas de servicio de la obra con checklist, consumos y evidencias. */
  getWorkSheets: (id: string) =>
    request<RawRecord[]>(`/field/sheets/?obra=${encodeURIComponent(id)}`).then((rows) =>
      rows.map(normalizeServiceSheet)
    ),
  /**
   * Bitácora forense de la obra (RN-06). El filtro por registro es del backend;
   * se vuelve a filtrar en cliente para no mostrar filas de otras entidades.
   */
  getWorkAudit: (id: string, page = 1) =>
    request<RawRecord>(
      `/auditoria/bitacora/?entidad=obras&id_registro_afectado=${encodeURIComponent(id)}&page=${page}`
    ).then((payload) => ({
      entries: toRecordList(payload.results)
        .map(normalizeAuditEntry)
        .filter((entry) => entry.entity.toLowerCase() === "obras" && entry.recordId === id),
      hasMore: payload.next != null
    })),
  changeWorkStatus: (id: string, status: WorkStatusCode, reason: string) =>
    post<RawRecord>(`/works/${id}/status/`, { status, reason }).then(normalizeWork),
  createDispatch: (movement: NewDispatch) => post("/inventory/movements/dispatch/", movement),
  createSpecialMovement: (movement: NewSpecialMovement) => post("/inventory/movements/special/", movement),
  getReversals: () => request<MovementReversal[]>("/inventory/reversals/"),
  requestReversal: (id: string, reason: string) => post<MovementReversal>("/inventory/reversals/", {
    id_movimiento_orig: Number(id), motivo: reason
  }),
  resolveReversal: (id: number, approve: boolean, reason: string) =>
    post<MovementReversal>(`/inventory/reversals/${id}/resolve/`, { aprobar: approve, observacion: reason }),
  downloadReport: (type: ReportType, format: ReportFormat, filters: Record<string, string>) => {
    const params = new URLSearchParams({ format });
    for (const [field, value] of Object.entries(filters)) {
      if (value) params.set(field, value);
    }
    return download(`/reportes/${type}/?${params}`, `fyag-${type}.${format}`);
  },
  downloadFieldReceipt: (id: number) => download(`/field/sheets/${id}/receipt/`, `comprobante-hoja-${id}.pdf`),
  getFieldCatalog: () =>
    apiBaseUrl
      ? request<FieldCatalogItem[]>("/field/catalog/")
      : Promise.resolve([]),
  submitFieldReport: async (report: FieldReport) => {
    const response = await post<{ resultados: FieldSyncResult[] }>("/field/sheets/sync/", {
      hojas: [buildSheetPayload(report)]
    });
    const result = response.resultados?.find((sheet) => sheet.uuid_offline_pwa === report.id);
    if (!result?.id_hoja_servicio) {
      throw new Error("El backend no devolvió el resultado de la hoja sincronizada.");
    }
    const skippedEvidence = await uploadReportEvidence(result.id_hoja_servicio, report);
    return { id: result.id_hoja_servicio, discrepancies: result.discrepancias_stock, skippedEvidence };
  }
};

/** RNF-03: las fotos WebP deben pesar menos de 300 KB. */
const MAX_EVIDENCE_BYTES = 300 * 1024;

function canvasToBlob(canvas: HTMLCanvasElement, type: string, quality?: number): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob((blob) => resolve(blob), type, quality));
}

/**
 * El backend valida WebP real y `< 300 KB`, y la cámara entrega JPEG. Se reescala y
 * recomprime en el cliente. Un archivo que el navegador no puede decodificar (HEIC,
 * archivo truncado) o que no baja de 300 KB se descarta y se informa al técnico:
 * nunca debe escapar como excepción, porque eso dejaría la cola bloqueada.
 */
export async function toWebpUnderLimit(blob: Blob): Promise<Blob | null> {
  if (typeof createImageBitmap !== "function") return null;
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(blob);
  } catch {
    return null;
  }
  try {
    const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext("2d");
    if (!context) return null;
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);

    for (const quality of [0.82, 0.7, 0.55, 0.4, 0.25]) {
      const output = await canvasToBlob(canvas, "image/webp", quality);
      if (!output || output.type !== "image/webp") return null;
      if (output.size <= MAX_EVIDENCE_BYTES) return output;
    }
    return null;
  } finally {
    bitmap.close?.();
  }
}

/** SHA-256 en hex, igual que `hash_sha256_integridad` del backend. */
async function sha256Hex(blob: Blob): Promise<string | null> {
  if (!globalThis.crypto?.subtle) return null;
  const digest = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/**
 * Hashes de las evidencias que la hoja ya tiene. La creación de la hoja es
 * idempotente por `uuid_offline_pwa`, pero `Evidencia.objects.create` no: si un
 * envío falla a mitad de camino, el reintento volvería a subir la firma y las
 * fotos ya enviadas, duplicando filas y reenviando el comprobante PDF a Finanzas.
 */
async function existingEvidenceHashes(sheetId: number): Promise<Set<string>> {
  const sheet = await request<RawRecord>(`/field/sheets/${sheetId}/`);
  const evidence = Array.isArray(sheet.evidencias) ? (sheet.evidencias as RawRecord[]) : [];
  return new Set(evidence.map((item) =>
    `${toText(item.tipo_evidencia)}:${toText(item.hash_sha256_integridad).trim().toLowerCase()}`
  ));
}

/** Sube firma y fotos; devuelve los nombres que no se pudieron comprimir. */
async function uploadReportEvidence(sheetId: number, report: FieldReport): Promise<string[]> {
  const pending: { tipo: "FIRMA_PNG" | "FOTO_WEBP"; blob: Blob; name: string; fields: string[][] }[] = [];
  const skipped: string[] = [];

  const acceptance = report.customerAcceptance;
  if (report.completed && acceptance) {
    pending.push({
      tipo: "FIRMA_PNG",
      blob: acceptance.signature,
      name: "firma-cliente.png",
      // Ley N° 19.799: la firma exige nombre y RUT válido del receptor.
      fields: [
        ["firmante_nombre", acceptance.name],
        ["firmante_rut", acceptance.rut]
      ]
    });
  }

  for (const item of report.evidence) {
    const webp = item.blob.type === "image/webp" && item.blob.size <= MAX_EVIDENCE_BYTES
      ? item.blob
      : await toWebpUnderLimit(item.blob);
    if (!webp) {
      skipped.push(item.name);
      continue;
    }
    pending.push({ tipo: "FOTO_WEBP", blob: webp, name: "evidencia.webp", fields: [] });
  }

  if (pending.length === 0) return skipped;
  const alreadyUploaded = await existingEvidenceHashes(sheetId);
  for (const evidence of pending) {
    const hash = await sha256Hex(evidence.blob);
    const key = hash ? `${evidence.tipo}:${hash}` : null;
    if (key && alreadyUploaded.has(key)) continue;

    const form = new FormData();
    form.append("tipo_evidencia", evidence.tipo);
    form.append(
      "archivo",
      new File([evidence.blob], evidence.name, { type: evidence.tipo === "FIRMA_PNG" ? "image/png" : "image/webp" })
    );
    for (const [key, value] of evidence.fields) form.append(key, value);
    await request(`/field/sheets/${sheetId}/evidence/`, { method: "POST", body: form });
    if (key) alreadyUploaded.add(key);
  }

  return skipped;
}
