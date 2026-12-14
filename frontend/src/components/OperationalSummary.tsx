import { useState } from "react";
import type { DashboardSummary, InventoryItem, Work } from "../types";
import { money, moneyOrDash } from "../utils/format";
import { isStockAlert } from "../utils/inventory";
import { isDemoMode } from "../services/apiConfig";
import { PublicIcon } from "./public/PublicControls";

interface OperationalSummaryProps {
  summary: DashboardSummary;
  items: InventoryItem[];
  works: Work[];
  onWorks: () => void;
  onStock: () => void;
  onMovements?: () => void;
  onNewWork?: () => void;
}

function costFor(work: Work) {
  if (work.actualCost != null) return work.actualCost;
  if (!isDemoMode || work.budget == null || work.budgetConsumedPct == null) return null;
  return work.budget * work.budgetConsumedPct / 100;
}

export default function OperationalSummary({ summary, items, works, onWorks, onStock, onMovements, onNewWork }: OperationalSummaryProps) {
  const [chart, setChart] = useState(true);
  const [selection, setSelection] = useState<string>();
  const today = new Intl.DateTimeFormat("es-CL", {
    day: "numeric", month: "long", year: "numeric", timeZone: "America/Santiago"
  }).format(new Date());
  const ongoing = works.filter((work) => work.status === "En proceso");
  const top = ongoing.filter((work) => work.budget != null && costFor(work) != null)
    .sort((a, b) => (costFor(b) ?? 0) - (costFor(a) ?? 0)).slice(0, 5);
  const selected = top.find((work) => work.id === selection) ?? top[0];
  const alerts = items.filter(isStockAlert).slice(0, 3);
  const max = Math.max(1, ...top.flatMap((work) => [work.budget ?? 0, costFor(work) ?? 0]));
  const base = 10 ** Math.floor(Math.log10(max / 5));
  const step = base * ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((value) => value * base * 5 >= max) ?? 10);
  const unit = step >= 1e6 ? 1e6 : step >= 1e3 ? 1e3 : 1;
  const number = new Intl.NumberFormat("es-CL", { maximumFractionDigits: 3 });
  const height = (value: number | null) => 100 * Math.min(1, Math.max(0, (value ?? 0) / (step * 5))) + "%";

  const tiles = [
    { label: "Obras en proceso", value: number.format(summary.activeWorks), note: "De " + works.length + " obras registradas", icon: "briefcase-business", tone: "blue", action: onWorks },
    { label: "Cobros del mes", value: money(summary.monthlyRevenue), note: "Cobros de clientes registrados", icon: "arrow-down-left", tone: "green" },
    { label: "Pagos del mes", value: money(summary.monthlyCosts), note: "Pagos a proveedores registrados", icon: "arrow-up-right", tone: "violet" },
    { label: "Stock bajo", value: number.format(summary.lowStockCount), note: "Artículos bajo el mínimo", icon: "package-x", tone: "amber", action: onStock }
  ] as const;

  return <div className="fy-summary-page">
    <div className="fy-summary-heading">
      <div><h1>Resumen operativo</h1><p>Corte al {today}</p></div>
      {onNewWork && <button className="button button-primary" type="button" onClick={onNewWork}><PublicIcon n="plus" /> Nueva obra</button>}
    </div>
    <section className="workMetrics" aria-label="Indicadores principales">
      {tiles.map(({ label, value, note, icon, tone, ...tile }) => {
        const action = "action" in tile ? tile.action : undefined;
        const content = <>
          <span><span className={"fy-symbol " + tone}><PublicIcon n={icon} /></span>{label}
            {action && <PublicIcon n="arrow-up-right" s={16} />}</span>
          <strong>{value}</strong><small>{note}</small>
        </>;
        return action
          ? <button key={label} type="button" className="panel" onClick={action}>{content}</button>
          : <div key={label} className="panel">{content}</div>;
      })}
    </section>
    <div className="workOverview">
      <section className="panel">
        <div className="fy-summary-top"><h2>Presupuesto y costo por obra</h2>
          <button className="button button-light" onClick={() => setChart(!chart)} type="button">
            <PublicIcon n={chart ? "rows-3" : "chart-column-big"} s={16} />{chart ? "Tabla" : "Gráfico"}
          </button>
        </div>
        <small className="workCaption">Obras en proceso ordenadas por costo acumulado</small>
        {!selected ? <p className="fy-summary-empty">Sin obras en proceso con cifras disponibles.</p> : chart ? (
          <div className="budgetViz">
            <div className="budgetKey"><span>Presupuesto</span><span>Costo acumulado</span><small>{unit === 1e6 ? "Millones" : unit === 1e3 ? "Miles" : ""}</small></div>
            <div className="budgetPlot">
              {[0, 1, 2, 3, 4, 5].map((n) => <span aria-hidden="true" key={n} className="budgetTick" style={{ bottom: n * 20 + "%" }}>
                <small>{number.format(n * step / unit)}</small>
              </span>)}
              {top.map((work) => (
                <button type="button" key={work.id} aria-pressed={selected.id === work.id}
                  aria-label={work.name + ", presupuesto " + moneyOrDash(work.budget) + ", costo " + moneyOrDash(costFor(work))}
                  onMouseEnter={() => setSelection(work.id)} onFocus={() => setSelection(work.id)} onClick={() => setSelection(work.id)}>
                  <i style={{ height: height(work.budget) }} /><i style={{ height: height(costFor(work)) }} /><span>{work.code}</span>
                </button>
              ))}
            </div>
            <div className="budgetReadout">
              <span><b>{selected.name}</b><small>{moneyOrDash(costFor(selected))} de {moneyOrDash(selected.budget)}
                {selected.budgetConsumedPct != null && " | " + number.format(selected.budgetConsumedPct) + "% consumido"}</small></span>
              <button type="button" className="fy-link-button" onClick={onWorks}>Ver obras <PublicIcon n="arrow-up-right" s={16} /></button>
            </div>
          </div>
        ) : (
          <div className="table-scroll"><table aria-label="Cifras comparadas">
            <thead><tr><th>Obra</th><th>Presupuesto</th><th>Costo</th><th>Consumo</th></tr></thead>
            <tbody>{top.map((work) => <tr key={work.id}><td>{work.name}</td><td>{moneyOrDash(work.budget)}</td>
              <td>{moneyOrDash(costFor(work))}</td><td>{work.budgetConsumedPct == null ? "—" : number.format(work.budgetConsumedPct) + "%"}</td></tr>)}</tbody>
          </table></div>
        )}
      </section>
      <section className="panel">
        <div className="fy-summary-top"><h2>Requiere atención</h2>
          <button type="button" className="fy-link-button" onClick={onStock}>Ver alertas <PublicIcon n="arrow-right" s={15} /></button>
        </div>
        <div className="workAlerts">
          {alerts.map((item) => (
            <button type="button" key={item.id} onClick={onStock}><span className="fy-symbol amber"><PublicIcon n="triangle-alert" /></span>
              <span><small>Bodega</small><b>{item.name}</b><small>{item.stock} {item.unit} | Mínimo {item.minimumStock}</small></span>
              <PublicIcon n="chevron-right" s={17} />
            </button>
          ))}
          {!alerts.length && <p className="fy-summary-empty">Sin alertas activas de inventario.</p>}
        </div>
      </section>
    </div>
    <section className="panel">
      <div className="fy-summary-top"><h2>Últimos movimientos de bodega</h2>
        {onMovements && <button className="fy-link-button" type="button" onClick={onMovements}>Ver Kardex <PublicIcon n="arrow-right" s={15} /></button>}
      </div>
      <div className="table-scroll"><table aria-label="Últimos movimientos de bodega">
        <thead><tr><th>Folio</th><th>Tipo</th><th>Artículo</th><th>Origen o destino</th><th>Cantidad</th></tr></thead>
        <tbody>{summary.recentMovements.slice(0, 5).map((movement) =>
          <tr key={movement.id}><td>{movement.id}</td><td>{movement.type}</td><td>{movement.item}</td>
            <td>{movement.work || movement.reference}</td><td>{movement.direction === "Ingreso" ? "+" : "−"}{number.format(movement.quantity)}</td></tr>
        )}</tbody>
      </table></div>
      {!summary.recentMovements.length && <p className="fy-summary-empty">Todavía no hay movimientos registrados.</p>}
    </section>
  </div>;
}
