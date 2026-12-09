import { useEffect, useState, type FormEvent } from "react";
import { api } from "../services/api";
import type { InventoryItem, Movement, MovementReversal, SpecialMovementType, Work } from "../types";

const specialLabels: Record<SpecialMovementType, string> = {
  MERMA: "Merma", DEVOLUCION_PROVEEDOR: "Devolución a proveedor",
  USO_INTERNO: "Uso interno", AJUSTE_INVENTARIO: "Ajuste de inventario"
};
const reversalLabels = { PENDIENTE: "Pendiente", APROBADA: "Aprobada", RECHAZADA: "Rechazada" };
type Action = "dispatch" | "special" | "reversal" | "list";

export default function CardexOperations({ items, works, movements, canWrite, isAdmin, onChanged }: {
  items: InventoryItem[]; works: Work[]; movements: Movement[]; canWrite: boolean; isAdmin: boolean; onChanged: () => void;
}) {
  const [action, setAction] = useState<Action>("list");
  const [special, setSpecial] = useState<SpecialMovementType>("MERMA");
  const [reversals, setReversals] = useState<MovementReversal[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [revision, setRevision] = useState(0);
  const activeWorks = works.filter((work) => work.status === "En proceso");

  useEffect(() => {
    if (action !== "list") return;
    let active = true;
    void api.getReversals().then((data) => { if (active) setReversals(data); })
      .catch((reason: Error) => { if (active) setError(reason.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [action, revision]);

  function showAction(value: Action) {
    setError(""); setNotice(""); setAction(value);
    if (value === "list") setLoading(true);
  }

  async function run(work: () => Promise<unknown>, success: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      await work();
      setNotice(success);
      setRevision((current) => current + 1);
      onChanged();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo guardar la operación.");
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const text = (key: string) => String(data.get(key) ?? "").trim();
    const id_articulo = Number(data.get("articulo"));
    const cantidad = text("cantidad");
    if (action === "dispatch") {
      await run(() => api.createDispatch({
        id_articulo, cantidad, id_obra: Number(data.get("obra")), receptor_nombre: text("receptor")
      }).then(() => form.reset()), "Despacho registrado en Cardex.");
    } else if (action === "special") {
      await run(() => api.createSpecialMovement({
        id_articulo, cantidad, tipo_movimiento: special, motivo: text("motivo"),
        destino_uso_interno: text("destino") || undefined,
        id_obra: text("obra") ? Number(data.get("obra")) : undefined
      }).then(() => form.reset()), "Movimiento especial registrado.");
    } else if (action === "reversal") {
      await run(() => api.requestReversal(text("movimiento"), text("motivo")).then(() => showAction("list")),
        "Solicitud enviada para revisión de Administración.");
    }
  }

  function resolve(id: number, approve: boolean) {
    const reason = window.prompt(approve ? "Observación de aprobación (opcional)" : "Observación de rechazo (opcional)");
    if (reason === null) return;
    void run(() => api.resolveReversal(id, approve, reason.trim()), approve ? "Reversa aprobada." : "Reversa rechazada.");
  }

  return <section className="panel table-panel integration-section" aria-label="Operaciones de Cardex">
    <div className="table-toolbar"><h2>Operaciones de Cardex</h2></div>
    <div className="report-tabs integration-message" aria-label="Tipo de operación">
      {canWrite && <>
        <button className={action === "dispatch" ? "active" : ""} disabled={busy} onClick={() => showAction("dispatch")}>Despachar a obra</button>
        <button className={action === "special" ? "active" : ""} disabled={busy} onClick={() => showAction("special")}>Movimiento especial</button>
        <button className={action === "reversal" ? "active" : ""} disabled={busy} onClick={() => showAction("reversal")}>Solicitar reversa</button>
      </>}
      <button className={action === "list" ? "active" : ""} disabled={busy} onClick={() => { if (action !== "list") showAction("list"); }}>Solicitudes de reversa</button>
    </div>
    {error && <p className="field-error integration-message" role="alert">{error}</p>}
    {notice && <p className="field-notice integration-message" role="status">{notice}</p>}
    {action === "list" ? <div className="table-scroll"><table>
      <thead><tr><th>Movimiento</th><th>Artículo</th><th>Motivo</th><th>Solicitante</th><th>Resolución</th>{isAdmin && <th>Acción</th>}</tr></thead>
      <tbody>{reversals.map((entry) => <tr key={entry.id}>
        <td>#{entry.originalMovementId}{entry.compensatoryMovementId && ` → #${entry.compensatoryMovementId}`}</td><td>{entry.sku} · {entry.itemName}</td><td>{entry.reason}</td><td>{entry.requestedBy}</td>
        <td>{reversalLabels[entry.status]}{entry.authorizedBy ? ` · ${entry.authorizedBy}` : ""}</td>
        {isAdmin && <td>{entry.status === "PENDIENTE" && <div className="toolbar-actions"><button className="button button-outline" disabled={busy} onClick={() => resolve(entry.id, true)}>Aprobar</button><button className="button button-outline" disabled={busy} onClick={() => resolve(entry.id, false)}>Rechazar</button></div>}</td>}
      </tr>)}</tbody></table>{!reversals.length && <div className="empty-table">{loading ? "Cargando solicitudes…" : "No hay solicitudes de reversa."}</div>}</div>
      : <form className="integration-form" key={action} onSubmit={(event) => void submit(event)}>
        <fieldset className="form-grid" disabled={busy}>
          {action === "reversal" ? <label className="integration-span">Movimiento original<select name="movimiento" required defaultValue=""><option value="">Selecciona un movimiento</option>{movements.filter((item) => item.type !== "Reversa").map((item) => <option key={item.id} value={item.id}>#{item.id} · {item.item} · {item.type} · {item.reference}</option>)}</select></label>
            : <>
              <label>Artículo<select name="articulo" required defaultValue=""><option value="">Selecciona un artículo</option>{items.map((item) => <option value={item.id} key={item.id}>{item.sku} · {item.name}</option>)}</select></label>
              <label>{action === "special" && special === "AJUSTE_INVENTARIO" ? "Cantidad con signo" : "Cantidad"}<input name="cantidad" type="number" step="0.01" min={action === "special" && special === "AJUSTE_INVENTARIO" ? undefined : "0.01"} required /></label>
              <label>Obra{action === "special" && " (opcional)"}<select name="obra" required={action === "dispatch"} defaultValue=""><option value="">Selecciona una obra</option>{activeWorks.map((item) => <option key={item.id} value={item.id}>{item.code} · {item.name}</option>)}</select></label>
            </>}
          {action === "dispatch" && <label>Receptor (opcional)<input name="receptor" maxLength={120} /></label>}
          {action === "special" && <label>Tipo de movimiento<select value={special} onChange={(event) => setSpecial(event.target.value as SpecialMovementType)}>{Object.entries(specialLabels).map(([code, label]) => <option key={code} value={code}>{label}</option>)}</select></label>}
          {action === "special" && special === "USO_INTERNO" && <label>Destino o responsable<input name="destino" required maxLength={120} /></label>}
          {action !== "dispatch" && <label>Motivo<input name="motivo" required maxLength={action === "special" ? 500 : 1000} /></label>}
        </fieldset>
        <button disabled={busy} className="button button-primary">{action === "reversal" ? "Enviar solicitud" : "Registrar movimiento"}</button>
      </form>}
  </section>;
}
