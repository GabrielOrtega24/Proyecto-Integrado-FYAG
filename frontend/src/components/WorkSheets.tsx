import useLoader from "../hooks/useLoader";
import { api } from "../services/api";
import type { ServiceSheet } from "../types";
import { formatDateTime, humanizeCode, quantity } from "../utils/format";

function SheetEvidenceList({ sheet }: { sheet: ServiceSheet }) {
  if (sheet.evidences.length === 0) return <p className="detail-note">Sin evidencias adjuntas.</p>;
  return <ul className="evidence-list">
    {sheet.evidences.map((evidence) => <li key={evidence.id}>
      <span className="evidence-type">{humanizeCode(evidence.type)}</span>
      <span className="evidence-meta">
        {evidence.signerName
          ? `${evidence.signerName}${evidence.signerRut ? ` · ${evidence.signerRut}` : ""}`
          : "Sin firmante registrado"}
      </span>
      <small>{formatDateTime(evidence.uploadedAt)} · {quantity(evidence.sizeKb)} KB</small>
      {evidence.sha256 && <code className="evidence-hash" title={evidence.sha256}>{evidence.sha256.slice(0, 16)}…</code>}
    </li>)}
  </ul>;
}

function SheetConsumptions({ sheet }: { sheet: ServiceSheet }) {
  if (sheet.consumptions.length === 0) return <p className="detail-note">El técnico no declaró materiales utilizados.</p>;
  return <div className="table-scroll">
    <table>
      <thead><tr><th>ARTÍCULO</th><th>CANTIDAD</th><th>DISCREPANCIA</th></tr></thead>
      <tbody>
        {sheet.consumptions.map((consumption) => <tr key={consumption.id}>
          <td><div className="table-item"><div><strong>{consumption.itemName}</strong><span>{consumption.sku}</span></div></div></td>
          <td>{quantity(consumption.quantity)}</td>
          <td>{consumption.discrepancy
            ? <span className="trace-flag danger" title={consumption.discrepancyNote || undefined}>Sobre lo despachado</span>
            : <span className="trace-flag ok">Sin alerta</span>}</td>
        </tr>)}
      </tbody>
    </table>
  </div>;
}

/** `respuestas_botones_json` mezcla respuestas planas con grupos anidados. */
function flattenAnswers(answers: Record<string, unknown>) {
  const rows: { label: string; value: string }[] = [];
  for (const [key, value] of Object.entries(answers)) {
    if (value && typeof value === "object" && !Array.isArray(value)) {
      for (const [childKey, childValue] of Object.entries(value as Record<string, unknown>)) {
        rows.push({ label: `${key} · ${childKey}`, value: String(childValue) });
      }
      continue;
    }
    rows.push({ label: key, value: String(value) });
  }
  return rows;
}

function SheetChecklists({ sheet }: { sheet: ServiceSheet }) {
  if (sheet.checklists.length === 0) return <p className="detail-note">Sin checklist de equipo registrado.</p>;
  return <ul className="checklist-list">
    {sheet.checklists.map((checklist) => {
      const answers = flattenAnswers(checklist.answers);
      return <li key={checklist.id}>
        <div className="checklist-heading">
          <strong>{humanizeCode(checklist.equipmentType) || "Equipo sin tipo"}</strong>
          <span className={`status-pill ${checklist.approved ? "status-ok" : "status-review"}`}>
            {checklist.approved ? "Aprobado" : "Con observaciones"}
          </span>
          <small>{formatDateTime(checklist.recordedAt)}</small>
        </div>
        {answers.length > 0 && <dl className="checklist-answers">
          {answers.map((answer) => <div key={answer.label}>
            <dt>{humanizeCode(answer.label)}</dt>
            <dd>{answer.value}</dd>
          </div>)}
        </dl>}
      </li>;
    })}
  </ul>;
}

/**
 * Hojas de servicio de la obra (`GET /field/sheets/?obra=<id>`) con su
 * checklist, materiales declarados y evidencias. El backend solo expone este
 * endpoint a técnico, supervisor, administrador y perfil de consulta.
 */
export default function WorkSheets({ workId }: { workId: string }) {
  const { data, loading, error, retry } = useLoader(() => api.getWorkSheets(workId), workId);
  const sheets = data ?? [];

  return <div className="detail-section">
    <div className="detail-section-heading">
      <div>
        <h3>Hojas de servicio y evidencias</h3>
        <p>Registro de terreno: checklist del equipo, materiales declarados y respaldos firmados.</p>
      </div>
    </div>
    {error && <div className="trace-error">
      <p className="field-error" role="alert">{error}</p>
      <button className="button button-outline" onClick={retry}>Reintentar</button>
    </div>}
    {sheets.length === 0
      ? <div className="empty-table">{loading ? "Cargando hojas de servicio…" : "Esta obra no tiene hojas de servicio registradas."}</div>
      : <div className="sheet-list">
        {sheets.map((sheet) => <details className="sheet-card" key={sheet.id}>
          <summary>
            <span className="sheet-title">Hoja #{sheet.id} · {sheet.technician || "Técnico sin nombre"}</span>
            <span className="sheet-meta">{formatDateTime(sheet.startedAt)} → {sheet.finishedAt ? formatDateTime(sheet.finishedAt) : "abierta"}</span>
            <span className="sheet-meta">{quantity(sheet.manHours)} h</span>
            {sheet.syncedOffline && <span className="trace-flag neutral">Sincronizada offline</span>}
          </summary>
          <div className="sheet-body">
            {sheet.notes && <p className="detail-note">{sheet.notes}</p>}
            <h4>Checklist del equipo</h4>
            <SheetChecklists sheet={sheet} />
            <h4>Materiales declarados</h4>
            <SheetConsumptions sheet={sheet} />
            <h4>Evidencias</h4>
            <SheetEvidenceList sheet={sheet} />
          </div>
        </details>)}
      </div>}
  </div>;
}
