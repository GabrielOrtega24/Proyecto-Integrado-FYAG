import type { BudgetSemaphore } from "../types";

const SEMAPHORE_LABELS: Record<BudgetSemaphore, string> = {
  VERDE: "Dentro del presupuesto",
  AMARILLO: "Cerca del límite",
  ROJO: "Sobregiro",
  SIN_PRESUPUESTO: "Sin presupuesto"
};

function semaphoreClass(semaphore: BudgetSemaphore | null) {
  if (semaphore === "VERDE") return "bar-ok";
  if (semaphore === "AMARILLO") return "bar-warning";
  if (semaphore === "ROJO") return "bar-danger";
  return "bar-neutral";
}

/**
 * Consumo de presupuesto calculado por el backend (`budgetConsumedPct` + semáforo RN-14).
 * `null` significa sin presupuesto o sin visibilidad de costos para el rol.
 */
export default function BudgetConsumption({ percentage, semaphore }: {
  percentage: number | null;
  semaphore: BudgetSemaphore | null;
}) {
  if (percentage === null) return <span className="muted-cell">—</span>;
  const rounded = Math.round(percentage);
  return <div className="table-progress" title={semaphore ? SEMAPHORE_LABELS[semaphore] : undefined}>
    <div className={`progress-track ${semaphoreClass(semaphore)}`}><span style={{ width: `${Math.min(rounded, 100)}%` }} /></div>
    <b>{rounded}%</b>
  </div>;
}
