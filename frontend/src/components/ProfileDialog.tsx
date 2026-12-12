import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { AccountProfile, AuthUser, FieldWork, ServiceSheet } from "../types";
import { formatDateTime, humanizeCode, quantity } from "../utils/format";
import { workStatusClass } from "../utils/work";

interface ProfileDialogProps {
  user: AuthUser;
  /** El bloque de actividad usa `/field/my-works/` y `/field/sheets/`, propios del técnico. */
  showActivity: boolean;
  onClose: () => void;
}

function ProfileStat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return <div className="profile-stat">
    <span>{label}</span>
    <strong>{value}</strong>
    {hint && <small>{hint}</small>}
  </div>;
}

function SheetStatus({ sheet }: { sheet: ServiceSheet }) {
  if (sheet.checklists.length === 0) return <span className="muted-cell">Sin checklist</span>;
  const approved = sheet.checklists.every((checklist) => checklist.approved);
  return <span className={`status-pill ${approved ? "status-ok" : "status-review"}`}>
    {approved ? "Aprobado" : "Con observaciones"}
  </span>;
}

/**
 * Perfil del usuario autenticado (`GET /auth/me/`). Para el técnico de terreno
 * suma su actividad real: obras asignadas y hojas de servicio levantadas.
 */
export default function ProfileDialog({ user, showActivity, onClose }: ProfileDialogProps) {
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [works, setWorks] = useState<FieldWork[]>([]);
  const [sheets, setSheets] = useState<ServiceSheet[]>([]);
  const [profileError, setProfileError] = useState("");
  const [activityError, setActivityError] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadingActivity, setLoadingActivity] = useState(showActivity);

  useEffect(() => {
    let active = true;
    setLoading(true);
    void api.getAccountProfile()
      .then((data) => { if (active) setProfile(data); })
      .catch((reason: Error) => { if (active) setProfileError(reason.message); })
      .finally(() => { if (active) setLoading(false); });

    if (showActivity) {
      setLoadingActivity(true);
      void Promise.all([api.getFieldWorks(user.name), api.getFieldSheets()])
        .then(([workList, sheetList]) => {
          if (!active) return;
          setWorks(workList);
          setSheets(sheetList);
        })
        .catch((reason: Error) => { if (active) setActivityError(reason.message); })
        .finally(() => { if (active) setLoadingActivity(false); });
    }

    return () => { active = false; };
  }, [user.name, showActivity]);

  const totalHours = sheets.reduce((sum, sheet) => sum + sheet.manHours, 0);
  const signedSheets = sheets.filter((sheet) =>
    sheet.evidences.some((evidence) => evidence.type.toUpperCase().includes("FIRMA"))
  ).length;
  const discrepantConsumptions = sheets.reduce(
    (sum, sheet) => sum + sheet.consumptions.filter((consumption) => consumption.discrepancy).length,
    0
  );
  const permissions = Object.entries(profile?.permissions ?? {});
  const recentSheets = [...sheets]
    .sort((left, right) => new Date(right.startedAt).getTime() - new Date(left.startedAt).getTime())
    .slice(0, 5);
  const initials = (profile?.name || user.name)
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toLocaleUpperCase("es"))
    .slice(0, 2)
    .join("");

  return <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="modal-card profile-card" role="dialog" aria-modal="true" aria-label="Mi perfil">
      <div className="modal-heading">
        <div className="profile-heading">
          <span className="avatar profile-avatar">{initials}</span>
          <div>
            <h2>{profile?.name || user.name}</h2>
            <p>{profile?.role || user.roles.join(" · ")}</p>
          </div>
        </div>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Cerrar">✕</button>
      </div>

      {profileError && <p className="field-error" role="alert">{profileError}</p>}
      {loading && !profile && !profileError && <p className="detail-note">Cargando perfil…</p>}

      <section className="profile-section">
        <h3>Datos de la cuenta</h3>
        <dl className="detail-list">
          <div><dt>RUT</dt><dd>{profile?.rut || user.rut}</dd></div>
          <div><dt>Correo</dt><dd>{profile?.email || "—"}</dd></div>
          <div><dt>Rol</dt><dd>{profile?.role || user.roles.join(" · ")}</dd></div>
          <div><dt>Nivel de acceso</dt><dd>{profile ? profile.accessLevel : "—"}</dd></div>
          <div><dt>Pantalla inicial</dt><dd>{profile?.landingRoute || "—"}</dd></div>
        </dl>
      </section>

      {permissions.length > 0 && <section className="profile-section">
        <h3>Permisos del rol</h3>
        <div className="permission-list">
          {permissions.map(([key, allowed]) => <span key={key} className={`permission-chip ${allowed ? "allowed" : "denied"}`}>
            {humanizeCode(key)}
          </span>)}
        </div>
      </section>}

      {showActivity && <section className="profile-section">
        <h3>Actividad en terreno</h3>
        {activityError && <p className="field-error" role="alert">{activityError}</p>}
        {loadingActivity && <p className="detail-note">Cargando actividad…</p>}
        {!activityError && <div className="profile-stats">
          <ProfileStat label="Obras asignadas" value={String(works.length)} hint="En proceso" />
          <ProfileStat label="Hojas levantadas" value={String(sheets.length)} />
          <ProfileStat label="Horas registradas" value={`${quantity(totalHours)} h`} />
          <ProfileStat label="Hojas con firma" value={String(signedSheets)} hint={sheets.length > 0 ? `de ${sheets.length}` : undefined} />
          <ProfileStat label="Discrepancias" value={String(discrepantConsumptions)} hint="Material declarado" />
        </div>}

        {works.length > 0 && <div className="profile-works">
          {works.map((work) => <span className="detail-chip" key={work.id}>
            <b>{work.code}</b>{work.name}
            <span className={`status-pill ${workStatusClass(work.status)}`}>{work.status}</span>
          </span>)}
        </div>}

        {recentSheets.length > 0 && <div className="table-scroll profile-table">
          <table>
            <thead><tr><th>INICIO</th><th>OBRA</th><th>HORAS</th><th>CHECKLIST</th><th>EVIDENCIAS</th></tr></thead>
            <tbody>
              {recentSheets.map((sheet) => <tr key={sheet.id}>
                <td className="muted-cell">{formatDateTime(sheet.startedAt)}</td>
                <td><div className="table-item"><div><strong>{sheet.workName}</strong><span>{sheet.workCode}</span></div></div></td>
                <td>{quantity(sheet.manHours)}</td>
                <td><SheetStatus sheet={sheet} /></td>
                <td>{sheet.evidences.length}</td>
              </tr>)}
            </tbody>
          </table>
        </div>}

        {!loadingActivity && !activityError && works.length === 0 && sheets.length === 0 && (
          <p className="detail-note">No hay obras asignadas ni hojas de servicio registradas.</p>
        )}
      </section>}
    </div>
  </div>;
}
