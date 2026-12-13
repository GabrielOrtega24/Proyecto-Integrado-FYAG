import type { WorkStatus } from "../types";

/** Etiquetas de `Obra.TIPOS_SERVICIO` (Anexo C); el backend envía el código. */
const SERVICE_TYPE_LABELS: Record<string, string> = {
  PROYECTO: "Proyecto",
  MANTENCION: "Mantención",
  CLIMATIZACION: "Climatización",
  ELECTRICO: "Proyecto eléctrico",
  EMERGENCIA: "Emergencia",
  GARANTIA: "Garantía",
  REPUESTOS: "Venta de repuestos",
  MEJORAS: "Mejoras"
};

export function serviceTypeLabel(code: string) {
  return SERVICE_TYPE_LABELS[code] ?? code;
}

/** `fecha_creacion` llega como `YYYY-MM-DD`; se muestra sin corrimiento de zona horaria. */
export function formatDateOnly(value: string) {
  if (!value) return "—";
  const [year, month, day] = value.split("-").map(Number);
  if (!year || !month || !day) return value;
  return new Date(year, month - 1, day).toLocaleDateString("es-CL");
}

export function workStatusClass(status: WorkStatus) {
  if (status === "En proceso") return "status-active";
  if (status === "Finalizada") return "status-ok";
  if (status === "Suspendida") return "status-review";
  return "status-low";
}
