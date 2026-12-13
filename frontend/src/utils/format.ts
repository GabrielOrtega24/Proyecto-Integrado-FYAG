export function money(value: number) {
  return new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 }).format(value);
}

/** Montos ocultos por permisos (Bodega) llegan como `null`; no se inventa un cero. */
export function moneyOrDash(value: number | null) {
  return value === null ? "—" : money(value);
}

export function quantity(value: number) {
  return new Intl.NumberFormat("es-CL", { maximumFractionDigits: 2 }).format(value);
}

const dateTimeFormatter = new Intl.DateTimeFormat("es-CL", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit"
});

/** El backend entrega ISO-8601; se muestra en fecha y hora local. */
export function formatDateTime(value: string) {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : dateTimeFormatter.format(parsed);
}

/** Códigos técnicos (`CAMBIO_ESTADO_OBRA`) legibles para una tabla. */
export function humanizeCode(value: string) {
  if (!value) return "—";
  const text = value.replace(/_/g, " ").toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

