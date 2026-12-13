import { useEffect, useRef, useState } from "react";
import { api } from "../services/api";
import { moneyOrDash, quantity } from "../utils/format";
import { formatDateOnly, serviceTypeLabel, workStatusClass } from "../utils/work";
import type { Work, WorkDetail as WorkDetailData } from "../types";
import BudgetConsumption from "./BudgetConsumption";
import WorkAuditLog from "./WorkAuditLog";
import WorkDispatches from "./WorkDispatches";
import WorkEditForm from "./WorkEditForm";
import WorkSheets from "./WorkSheets";
import WorkStatusPanel from "./WorkStatusPanel";

interface WorkDetailProps {
  workId: string;
  canChangeStatus: boolean;
  isAdmin: boolean;
  /** `PATCH /works/<id>/` admite Administrador General, Finanzas y Supervisor. */
  canEdit: boolean;
  /** El presupuesto solo lo acepta el backend para Administración o Finanzas. */
  canEditBudget: boolean;
  /** El supervisor solo lo reasigna el Administrador General. */
  canReassignSupervisor: boolean;
  canReassignTechnician: boolean;
  /** `GET /field/sheets/` restringe la lectura a técnico, supervisor, admin y consulta. */
  canViewSheets: boolean;
  /** `GET /auditoria/bitacora/` solo admite Administrador General y Perfil de Consulta. */
  canViewAudit: boolean;
  onClose: () => void;
  onChanged: (work: Work) => void;
}

/**
 * Ficha de obra: consume `GET /works/<id>/` y muestra lo que el backend ya
 * devuelve (responsables, presupuesto, costo real, margen y checklist RN-07),
 * más la trazabilidad de la obra: despachos, hojas de servicio y bitácora.
 */
export default function WorkDetail({ workId, canChangeStatus, isAdmin, canEdit, canEditBudget, canReassignSupervisor, canReassignTechnician, canViewSheets, canViewAudit, onClose, onChanged }: WorkDetailProps) {
  const [detail, setDetail] = useState<WorkDetailData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [editing, setEditing] = useState(false);
  const containerRef = useRef<HTMLElement>(null);

  // La ficha se abre encima de la tabla; sin esto puede quedar fuera de vista.
  useEffect(() => {
    containerRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [workId]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    void api.getWorkDetail(workId)
      .then((data) => { if (active) setDetail(data); })
      .catch((reason: Error) => { if (active) setError(reason.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [workId, revision]);

  function handleStatusChanged(updated: Work) {
    onChanged(updated);
    setRevision((current) => current + 1);
  }

  if (!detail) {
    return <section className="panel work-detail" aria-label="Ficha de obra" ref={containerRef}>
      {error
        ? <div className="work-detail-empty"><p className="field-error" role="alert">{error}</p><button className="button button-outline" onClick={() => setRevision((current) => current + 1)}>Reintentar</button></div>
        : <div className="work-detail-empty">{loading ? "Cargando ficha de obra…" : "No se pudo cargar la ficha de obra."}</div>}
    </section>;
  }

  const checklist = detail.closureChecklist;
  const isClosed = detail.status === "Finalizada" || detail.status === "Cancelada";
  const requirements = [
    { key: "hasTechnician", label: "Técnico responsable asignado", done: checklist.hasTechnician },
    { key: "hasManHours", label: "Horas-hombre registradas", done: checklist.hasManHours },
    { key: "hasCosts", label: "Costos de materiales o ejecución imputados", done: checklist.hasCosts },
    { key: "hasSignedSheet", label: "Hoja de servicio firmada por el cliente (FIRMA_PNG)", done: checklist.hasSignedSheet }
  ];

  return <section className="panel work-detail" aria-label={`Ficha de la obra ${detail.code}`} aria-busy={loading} ref={containerRef}>
    <div className="table-toolbar">
      <div>
        <h2>{detail.code} · {detail.name}</h2>
        <p>{detail.client} · {detail.location}</p>
      </div>
      <div className="work-detail-actions">
        <span className={`status-pill ${workStatusClass(detail.status)}`}>{detail.status}</span>
        {canEdit && !isClosed && !editing && <button className="button button-outline" onClick={() => setEditing(true)}>Editar obra</button>}
        <button className="button button-outline" onClick={onClose}>Cerrar ficha</button>
      </div>
    </div>

    {error && <p className="field-error integration-message" role="alert">{error}</p>}

    <div className="work-detail-body">
      {canEdit && isClosed && <p className="detail-note">
        La obra está {detail.status.toLowerCase()}: no admite ediciones (RN-10). Para modificarla, primero hay que reabrirla.
      </p>}

      {editing && <WorkEditForm
        detail={detail}
        canSetBudget={canEditBudget}
        canReassignSupervisor={canReassignSupervisor}
        canReassignTechnician={canReassignTechnician}
        onSaved={(updated) => {
          setEditing(false);
          setRevision((current) => current + 1);
          onChanged(updated);
        }}
        onCancel={() => setEditing(false)}
      />}
      <div className="detail-meta">
        <span className="detail-chip"><b>Cliente</b>{detail.client}</span>
        <span className="detail-chip"><b>Servicio</b>{serviceTypeLabel(detail.serviceType)}</span>
        <span className="detail-chip"><b>Ubicación</b>{detail.location}</span>
      </div>

      <div className="detail-grid">
        <article className="detail-card">
          <h3>Responsables y ejecución</h3>
          <dl className="detail-list">
            <div><dt>Supervisor</dt><dd>{detail.supervisor || "—"}</dd></div>
            <div><dt>Técnico responsable</dt><dd>{detail.assignedTo}</dd></div>
            <div><dt>Horas-hombre</dt><dd>{quantity(detail.manHours)} h</dd></div>
          </dl>
        </article>

        <article className="detail-card">
          <h3>Planificación</h3>
          <dl className="detail-list">
            <div><dt>Inicio planificado</dt><dd>{formatDateOnly(detail.startDate ?? "")}</dd></div>
            <div><dt>Término estimado</dt><dd>{formatDateOnly(detail.estimatedEndDate ?? "")}</dd></div>
            <div><dt>Creada</dt><dd>{formatDateOnly(detail.createdAt)}</dd></div>
          </dl>
          {!detail.startDate && !detail.estimatedEndDate && <p className="detail-note">Esta obra todavía no tiene fechas planificadas.</p>}
        </article>

        <article className="detail-card">
          <h3>Presupuesto y costos</h3>
          <dl className="detail-list">
            <div><dt>Presupuesto asignado</dt><dd>{moneyOrDash(detail.budget)}</dd></div>
            <div><dt>Costo real acumulado</dt><dd>{moneyOrDash(detail.actualCost)}</dd></div>
            <div><dt>Margen estimado</dt><dd>{moneyOrDash(detail.estimatedMargin)}</dd></div>
            <div><dt>Materiales valorizados</dt><dd>{moneyOrDash(detail.listMaterialValue)}</dd></div>
            <div><dt>Consumo de presupuesto</dt><dd><BudgetConsumption percentage={detail.budgetConsumedPct} semaphore={detail.budgetSemaphore} /></dd></div>
          </dl>
          {detail.budget === null && <p className="detail-note">Tu rol no tiene visibilidad de montos para esta obra.</p>}
        </article>
      </div>

      <article className={`detail-card closure-card${checklist.readyToFinalize ? " ready" : ""}`}>
        <div className="detail-card-heading">
          <h3>Requisitos para finalizar (RN-07)</h3>
          <span className={`status-pill ${checklist.readyToFinalize ? "status-ok" : "status-review"}`}>{checklist.readyToFinalize ? "Listo para finalizar" : "Pendiente"}</span>
        </div>
        <ul className="closure-list">
          {requirements.map((requirement) => <li key={requirement.key} className={`closure-item ${requirement.done ? "done" : "pending"}`}>
            <span className="closure-mark" aria-hidden="true">{requirement.done ? "✓" : "✕"}</span>
            <span className="closure-label">{requirement.label}</span>
            <small>{requirement.done ? "Cumplido" : "Pendiente"}</small>
          </li>)}
        </ul>
        {!checklist.readyToFinalize && checklist.missingRequirements.length > 0 && <div className="detail-missing">
          <strong>Falta para cerrar</strong>
          <ul>{checklist.missingRequirements.map((requirement) => <li key={requirement}>{requirement}</li>)}</ul>
        </div>}
      </article>

      <WorkDispatches workId={detail.id} />

      {canViewSheets && <WorkSheets workId={detail.id} />}

      <WorkStatusPanel work={detail} canChange={canChangeStatus} isAdmin={isAdmin} onChanged={handleStatusChanged} />

      {canViewAudit && <WorkAuditLog key={`${detail.id}-${revision}`} workId={detail.id} />}
    </div>
  </section>;
}
