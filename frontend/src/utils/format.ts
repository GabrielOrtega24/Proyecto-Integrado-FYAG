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
