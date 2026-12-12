import { useEffect, useState, type FormEvent } from "react";
import { api } from "../services/api";
import type { WorkDetail as WorkDetailData, WorkOptions, WorkUpdate } from "../types";
import { serviceTypeLabel } from "../utils/work";

interface WorkEditFormProps {
  detail: WorkDetailData;
  /** `presupuesto_asignado` solo lo acepta el backend para Administración o Finanzas. */
  canSetBudget: boolean;
  /** `supervisor` solo lo acepta el backend para el Administrador General. */
  canReassignSupervisor: boolean;
  canReassignTechnician: boolean;
  onSaved: (detail: WorkDetailData) => void;
  onCancel: () => void;
}

/**
 * Edición controlada de la obra (`PATCH /works/<id>/`). Envía únicamente los
 * campos que cambiaron y que el rol puede modificar: el backend rechaza el
 * presupuesto o el supervisor aunque el valor sea el mismo.
 *
 * Los responsables se manejan como estado controlado porque sus opciones
 * llegan después del montaje: con `defaultValue` el `<select>` se quedaba en
 * "Sin asignar" y el guardado borraba al técnico de la obra.
 */
export default function WorkEditForm({
  detail,
  canSetBudget,
  canReassignSupervisor,
  canReassignTechnician,
  onSaved,
  onCancel
}: WorkEditFormProps) {
  const [options, setOptions] = useState<WorkOptions | null>(null);
  const [optionsError, setOptionsError] = useState("");
  const [loadingOptions, setLoadingOptions] = useState(canReassignSupervisor || canReassignTechnician);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [serviceType, setServiceType] = useState(detail.serviceType);
  const [supervisorId, setSupervisorId] = useState(String(detail.supervisorId));
  const [technicianId, setTechnicianId] = useState(detail.technicianId === null ? "" : String(detail.technicianId));

  useEffect(() => {
    if (!canReassignSupervisor && !canReassignTechnician) return;
    let active = true;
    setLoadingOptions(true);
    void api.getWorkOptions()
      .then((result) => {
        if (active) setOptions(result);
      })
      .catch((reason: Error) => {
        if (active) setOptionsError(reason.message);
      })
      .finally(() => {
        if (active) setLoadingOptions(false);
      });
    return () => {
      active = false;
    };
  }, [canReassignSupervisor, canReassignTechnician]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const patch: WorkUpdate = {};

    const name = String(values.get("name") ?? "").trim();
    if (name && name !== detail.name) patch.name = name;

    const location = String(values.get("location") ?? "").trim();
    if (location && location !== detail.location) patch.location = location;

    if (serviceType && serviceType !== detail.serviceType) patch.serviceType = serviceType;

    const manHours = Number(values.get("manHours"));
    if (Number.isFinite(manHours) && manHours !== detail.manHours) patch.manHours = manHours;

    if (canReassignSupervisor && supervisorId !== "" && Number(supervisorId) !== detail.supervisorId) {
      patch.supervisorId = Number(supervisorId);
    }

    if (canReassignTechnician) {
      const nextTechnician = technicianId === "" ? null : Number(technicianId);
      if (nextTechnician !== detail.technicianId) patch.technicianId = nextTechnician;
    }

    if (canSetBudget) {
      const raw = String(values.get("budget") ?? "").trim();
      const budget = raw === "" ? null : Number(raw);
      if (budget !== null && Number.isFinite(budget) && budget !== detail.budget) patch.budget = budget;
    }

    const startDate = String(values.get("startDate") ?? "").trim();
    const normalizedStart = startDate === "" ? null : startDate;
    if (normalizedStart !== detail.startDate) patch.startDate = normalizedStart;

    const estimatedEndDate = String(values.get("estimatedEndDate") ?? "").trim();
    const normalizedEnd = estimatedEndDate === "" ? null : estimatedEndDate;
    if (normalizedEnd !== detail.estimatedEndDate) patch.estimatedEndDate = normalizedEnd;

    if (Object.keys(patch).length === 0) {
      setNotice("No hay cambios para guardar.");
      setError("");
      return;
    }

    setSaving(true);
    setError("");
    setNotice("");
    try {
      onSaved(await api.updateWork(detail.id, patch));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo actualizar la obra.");
    } finally {
      setSaving(false);
    }
  }

  const serviceTypes = options?.serviceTypes ?? [];
  const supervisors = options?.supervisors ?? [];
  const technicians = options?.technicians ?? [];
  // Un responsable inactivo no viene en el listado; se muestra igual para no pisarlo.
  const supervisorMissing = !supervisors.some((option) => Number(option.id) === detail.supervisorId);
  const technicianMissing = detail.technicianId !== null
    && !technicians.some((option) => Number(option.id) === detail.technicianId);

  return <article className="detail-card edit-card">
    <div className="detail-card-heading">
      <div>
        <h3>Editar obra</h3>
        <p>Los cambios quedan registrados en la bitácora de auditoría.</p>
      </div>
    </div>
    <form className="integration-form edit-form" onSubmit={(event) => void handleSubmit(event)}>
      <fieldset className="form-grid" disabled={saving}>
        <label>Nombre de la obra<input name="name" required maxLength={150} defaultValue={detail.name} /></label>
        <label>Ubicación<input name="location" required maxLength={200} defaultValue={detail.location} /></label>
        <label>Tipo de servicio
          <select name="serviceType" value={serviceType} onChange={(event) => setServiceType(event.target.value)} disabled={serviceTypes.length === 0}>
            {serviceTypes.length === 0
              ? <option value={detail.serviceType}>{serviceTypeLabel(detail.serviceType)}</option>
              : serviceTypes.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
          </select>
        </label>
        {canReassignSupervisor && <label>Supervisor responsable
          <select name="supervisorId" value={supervisorId} onChange={(event) => setSupervisorId(event.target.value)} disabled={loadingOptions || (supervisors.length === 0 && !supervisorMissing)}>
            {supervisorMissing && <option value={String(detail.supervisorId)}>{detail.supervisor || "Supervisor actual"}</option>}
            {supervisors.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
          </select>
        </label>}
        {canReassignTechnician && <label>Técnico responsable
          <select name="technicianId" value={technicianId} onChange={(event) => setTechnicianId(event.target.value)} disabled={loadingOptions || (technicians.length === 0 && !technicianMissing)}>
            <option value="">Sin asignar</option>
            {technicianMissing && <option value={String(detail.technicianId)}>{detail.assignedTo}</option>}
            {technicians.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
          </select>
        </label>}
        <label>Horas-hombre<input name="manHours" type="number" min="0" step="0.5" defaultValue={detail.manHours} /></label>
        {canSetBudget && <label>Presupuesto asignado<input name="budget" type="number" min="0" step="1" defaultValue={detail.budget ?? 0} /></label>}
        <label>Inicio planificado<input name="startDate" type="date" defaultValue={detail.startDate ?? ""} /></label>
        <label>Término estimado<input name="estimatedEndDate" type="date" defaultValue={detail.estimatedEndDate ?? ""} /></label>
      </fieldset>
      {optionsError && <p className="detail-note">No se pudieron cargar los listados de responsables: {optionsError}. El resto de los campos sigue disponible.</p>}
      {error && <p className="field-error" role="alert">{error}</p>}
      {notice && <p className="detail-note">{notice}</p>}
      <div className="integration-actions">
        <button className="button button-primary" type="submit" disabled={saving}>{saving ? "Guardando…" : "Guardar cambios"}</button>
        <button className="button button-outline" type="button" onClick={onCancel} disabled={saving}>Cancelar</button>
      </div>
    </form>
  </article>;
}
