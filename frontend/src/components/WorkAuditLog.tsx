import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { AuditEntry } from "../types";
import { formatDateTime, humanizeCode } from "../utils/format";

function AuditValues({ entry }: { entry: AuditEntry }) {
  const hasPrevious = entry.previousValue !== null && Object.keys(entry.previousValue).length > 0;
  const hasNew = Object.keys(entry.newValue).length > 0;
  if (!hasPrevious && !hasNew) return <span className="muted-cell">—</span>;
  return <details className="audit-values">
    <summary>Ver cambios</summary>
    <pre>{JSON.stringify({ anterior: entry.previousValue, nuevo: entry.newValue }, null, 2)}</pre>
  </details>;
}

/**
 * Bitácora forense de la obra (`GET /auditoria/bitacora/?entidad=obras&...`).
 * El backend solo la expone a Administrador General y Perfil de Consulta (RN-06).
 */
export default function WorkAuditLog({ workId }: { workId: string }) {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    void api.getWorkAudit(workId, page)
      .then(({ entries: rows, hasMore: more }) => {
        if (!active) return;
        setEntries((current) => page === 1
          ? rows
          : [...current, ...rows.filter((row) => !current.some((item) => item.id === row.id))]);
        setHasMore(more);
      })
      .catch((reason: Error) => {
        if (active) setError(reason.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [workId, page, revision]);

  return <div className="detail-section">
    <div className="detail-section-heading">
      <div>
        <h3>Bitácora de auditoría</h3>
        <p>Registro inmutable de los cambios sobre esta obra y quién los autorizó.</p>
      </div>
    </div>
    {error && <div className="trace-error">
      <p className="field-error" role="alert">{error}</p>
      <button className="button button-outline" onClick={() => { setPage(1); setEntries([]); setError(""); setRevision((value) => value + 1); }}>Reintentar</button>
    </div>}
    <div className="table-scroll">
      <table>
        <thead><tr><th>FECHA</th><th>USUARIO</th><th>ACCIÓN</th><th>MOTIVO</th><th>CAMBIOS</th></tr></thead>
        <tbody>
          {entries.map((entry) => <tr key={entry.id}>
            <td className="muted-cell">{formatDateTime(entry.happenedAt)}</td>
            <td><div className="table-item"><div><strong>{entry.userName || "Sistema"}</strong><span>{entry.userRut || "—"}</span></div></div></td>
            <td>{humanizeCode(entry.action)}</td>
            <td>{entry.reason || "—"}</td>
            <td><AuditValues entry={entry} /></td>
          </tr>)}
        </tbody>
      </table>
      {entries.length === 0 && <div className="empty-table">
        {loading ? "Cargando bitácora…" : "La bitácora no registra cambios para esta obra."}
      </div>}
    </div>
    <div className="table-foot">
      <span>Mostrando {entries.length} registro(s)</span>
      {hasMore && <button className="button button-outline" disabled={loading} onClick={() => setPage((current) => current + 1)}>
        {loading ? "Cargando…" : "Ver más registros"}
      </button>}
    </div>
  </div>;
}
