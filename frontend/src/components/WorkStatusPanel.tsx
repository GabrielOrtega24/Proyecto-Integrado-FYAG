import { useEffect, useState, type FormEvent } from "react";
import { api } from "../services/api";
import type { Work, WorkStatusCode, WorkStatusHistory } from "../types";

const labels: Record<WorkStatusCode, string> = {
  EN_PROCESO: "En proceso",
  FINALIZADA: "Finalizada",
  SUSPENDIDA: "Suspendida",
  CANCELADA: "Cancelada"
};
const nextStates: Record<WorkStatusCode, WorkStatusCode[]> = {
  EN_PROCESO: ["FINALIZADA", "SUSPENDIDA", "CANCELADA"],
  SUSPENDIDA: ["EN_PROCESO", "CANCELADA"],
  FINALIZADA: ["EN_PROCESO"],
  CANCELADA: ["EN_PROCESO"]
};
const closedStates: WorkStatusCode[] = ["FINALIZADA", "CANCELADA"];

/**
 * Estado e historial de la obra. Se renderiza embebido dentro de la ficha
 * (`WorkDetail`) y aplica las mismas transiciones de `TRANSICIONES_PERMITIDAS`.
 */
export default function WorkStatusPanel({ work, canChange, isAdmin, onChanged }: {
  work: Work; canChange: boolean; isAdmin: boolean; onChanged: (work: Work) => void;
}) {
  const [history, setHistory] = useState<WorkStatusHistory[]>([]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const code = (Object.keys(labels) as WorkStatusCode[]).find((item) => labels[item] === work.status);
  const options = code && canChange && (isAdmin || !closedStates.includes(code)) ? nextStates[code] : [];
  const blockedReason = !canChange
    ? "Tu rol solo puede consultar el estado de la obra."
    : code && closedStates.includes(code) && !isAdmin
      ? "Solo el Administrador General puede reabrir una obra finalizada o cancelada."
      : "";

  useEffect(() => {
    let active = true;
    setLoading(true);
    void api.getWorkHistory(work.id).then((data) => { if (active) setHistory(data); })
      .catch((reason: Error) => { if (active) setError(reason.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [work.id, revision]);

  async function changeStatus(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true); setError("");
    try {
      onChanged(await api.changeWorkStatus(work.id, values.get("status") as WorkStatusCode, String(values.get("reason")).trim()));
      form.reset();
      setRevision((current) => current + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo cambiar el estado.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="detail-section">
    <div className="detail-section-heading">
      <div><h3>Estado e historial</h3><p>Transiciones registradas y reglas RN-07 a RN-10.</p></div>
    </div>
    {error && <p className="field-error integration-message" role="alert">{error}</p>}
    {options.length > 0 && <form className="integration-form status-form" onSubmit={(event) => void changeStatus(event)}>
      <fieldset className="form-grid" disabled={busy}>
        <label>Nuevo estado<select name="status" required defaultValue=""><option value="">Selecciona un estado</option>{options.map((item) => <option value={item} key={item}>{labels[item]}</option>)}</select></label>
        <label>Motivo del cambio<input name="reason" maxLength={1000} required /></label>
      </fieldset>
      <button className="button button-primary" disabled={busy}>{busy ? "Cambiando…" : "Cambiar estado"}</button>
    </form>}
    {options.length === 0 && blockedReason && <p className="detail-note">{blockedReason}</p>}
    <div className="table-scroll"><table><thead><tr><th>Fecha</th><th>Estado anterior</th><th>Estado nuevo</th><th>Motivo</th><th>Responsable</th></tr></thead>
      <tbody>{history.map((entry) => <tr key={entry.id}><td>{new Date(entry.changedAt).toLocaleString("es-CL")}</td><td>{entry.previousStatus ? labels[entry.previousStatus] : "—"}</td><td>{labels[entry.newStatus]}</td><td>{entry.reason}</td><td>{entry.changedBy}</td></tr>)}</tbody>
    </table>{!history.length && <div className="empty-table">{loading ? "Cargando historial…" : "No hay cambios de estado registrados."}</div>}</div>
  </div>;
}
