import useLoader from "../hooks/useLoader";
import { api } from "../services/api";
import { formatDateTime, moneyOrDash, quantity } from "../utils/format";

/**
 * Materiales despachados a la obra (`GET /works/<id>/dispatches/`). Los costos
 * llegan en `null` para los roles sin visibilidad de montos.
 */
export default function WorkDispatches({ workId }: { workId: string }) {
  const { data, loading, error, retry } = useLoader(() => api.getWorkDispatches(workId), workId);
  const rows = data ?? [];

  return <div className="detail-section">
    <div className="detail-section-heading">
      <div>
        <h3>Materiales despachados</h3>
        <p>Egresos de bodega imputados a esta obra, valorizados por costo promedio.</p>
      </div>
    </div>
    {error && <div className="trace-error">
      <p className="field-error" role="alert">{error}</p>
      <button className="button button-outline" onClick={retry}>Reintentar</button>
    </div>}
    <div className="table-scroll">
      <table>
        <thead>
          <tr><th>ARTÍCULO</th><th>CANTIDAD</th><th>COSTO PMP</th><th>VALOR LISTA</th><th>RECEPTOR</th><th>FECHA</th></tr>
        </thead>
        <tbody>
          {rows.map((row) => <tr key={row.id}>
            <td><div className="table-item"><div><strong>{row.itemName}</strong><span>{row.sku}</span></div></div></td>
            <td>{quantity(row.quantity)}</td>
            <td>{moneyOrDash(row.pmpCost)}</td>
            <td>{moneyOrDash(row.listValue)}</td>
            <td>{row.receiver || "—"}</td>
            <td className="muted-cell">{formatDateTime(row.dispatchedAt)}</td>
          </tr>)}
        </tbody>
      </table>
      {rows.length === 0 && <div className="empty-table">
        {loading ? "Cargando materiales…" : "Esta obra no tiene materiales despachados."}
      </div>}
    </div>
  </div>;
}
