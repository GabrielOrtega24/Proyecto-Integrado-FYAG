import { useEffect, useRef, useState, type ReactNode } from "react";
import type { AuthUser } from "../types";
import { useAppearance } from "./Appearance";
import { BrandMark, PublicIcon } from "./public/PublicControls";

interface Destination {
  id: string;
  label: string;
  glyph: ReactNode;
}

interface OperationalNavigationProps {
  current: string;
  pages: Destination[];
  user: AuthUser;
  role: string;
  stockAlerts: number;
  onNavigate: (page: string) => void;
  onProfile: () => void;
  onSignOut: () => void;
  children: ReactNode;
}

const groups = [
  { label: "Operación", ids: ["dashboard", "works", "field"] },
  { label: "Logística", ids: ["inventory", "movements", "purchases"] },
  { label: "Control", ids: ["reports"] }
];

function matches(q: string, value: string) {
  const normalize = (text: string) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
  return normalize(value).includes(normalize(q.trim()));
}

export default function OperationalNavigation(props: OperationalNavigationProps) {
  const { current, pages, user, role, stockAlerts, onNavigate, onProfile, onSignOut, children } = props;
  const { preference, theme, setTheme } = useAppearance();
  const [query, setQuery] = useState("");
  const search = useRef<HTMLDialogElement>(null);
  const drawer = useRef<HTMLDialogElement>(null);
  const account = useRef<HTMLDetailsElement>(null);
  const alerts = useRef<HTMLDetailsElement>(null);
  const shortRole = /^Administrador General|^administrador$/i.test(role) ? "Dirección" :
    /finanzas/i.test(role) ? "Finanzas" : /bodega/i.test(role) ? "Bodega" :
    /supervisor/i.test(role) ? "Supervisión" : /terreno/i.test(role) ? "Terreno" : "Consulta";
  const initials = user.name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("");
  const mobileField = pages.length === 1 && current === "field";

  function openSearch() {
    setQuery("");
    if (search.current && !search.current.open) search.current.showModal();
  }

  useEffect(() => {
    function command(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        openSearch();
      }
    }
    document.addEventListener("keydown", command);
    return () => document.removeEventListener("keydown", command);
  }, []);

  function navigate(destination: string) {
    drawer.current?.close();
    search.current?.close();
    if (alerts.current) alerts.current.open = false;
    onNavigate(destination);
  }

  function accountAction(action: () => void) {
    if (account.current) account.current.open = false;
    action();
  }

  function rail() {
    return <nav className="fy-railnav" aria-label="Navegación principal">
      {groups.map((group) => {
        const entries = group.ids.flatMap((id) => pages.filter((page) => page.id === id));
        if (!entries.length) return null;
        return <div key={group.label} role="group" aria-label={group.label}>
          <div className="fy-rail-group">{group.label}</div>
          {entries.map(({ id, label, glyph }) => (
            <button key={id} type="button" aria-current={current === id ? "page" : undefined}
              aria-label={label} title={label} onClick={() => navigate(id)}>
              {glyph}<span>{label}</span>
            </button>
          ))}
        </div>;
      })}
    </nav>;
  }

  return <div className="app-shell fy-workspace fy-operational" data-theme={theme} data-field={mobileField}>
    <a className="fy-operational-skip" href="#principal">Saltar al contenido</a>
    {!mobileField && <aside className="fy-rail">
      <div className="fy-rail-brand"><BrandMark /></div>
      {rail()}
      <div className="fy-railfoot"><b>{shortRole}</b><small>{user.id === "demo" ? "Entorno de demostración" : "Frío y Agroindustria"}</small></div>
    </aside>}
    <div className="fy-operational-main">
      <header className="fy-deskhead">
        {mobileField ? <BrandMark /> : <>
          <button type="button" className="fy-nav-open" aria-label="Abrir menú" onClick={() => drawer.current?.showModal()}>
            <PublicIcon n="menu" s={22} />
          </button>
          <strong className="fy-compact-brand">FYAG</strong>
          <button type="button" className="fy-finder" aria-label="Buscar" aria-keyshortcuts="Control+k Meta+k" onClick={openSearch}>
            <PublicIcon n="search" /><span>Buscar o ejecutar una acción</span><kbd>Ctrl K</kbd>
          </button>
        </>}
        <div className="fy-account">
          {pages.some((page) => page.id === "inventory") && (
            <details ref={alerts} className="fy-account-popup">
              <summary className="fy-ring" aria-label="Notificaciones">
                <PublicIcon n="bell" s={21} />{stockAlerts > 0 && <span>{stockAlerts}</span>}
              </summary>
              <div className="fy-flyout">
                <strong>Notificaciones</strong>
                <p>{stockAlerts ? stockAlerts + " artículos con alerta de stock." : "Sin avisos de inventario."}</p>
                <button type="button" onClick={() => navigate("inventory")}>Ver bodega <PublicIcon n="arrow-right" s={15} /></button>
              </div>
            </details>
          )}
          <details ref={account} className="fy-account-popup">
            <summary className="fy-person" aria-label={"Cuenta de " + user.name}>
              <span className="avatar">{initials}</span>
              <span className="fy-account-name">{user.name}<small>{shortRole}</small></span>
              <PublicIcon n="chevron-down" s={15} />
            </summary>
            <div className="fy-flyout">
              <strong>{user.name}</strong><small>{role}</small>
              <fieldset className="fy-appearance">
                <legend>Apariencia</legend>
                {([["light", "Claro"], ["dark", "Oscuro"], ["auto", "Sistema"]] as const).map(([value, label]) => (
                  <button key={value} type="button" className="button button-outline" aria-pressed={preference === value}
                    onClick={() => setTheme(value)}>{label}</button>
                ))}
              </fieldset>
              <button type="button" onClick={() => accountAction(onProfile)}><PublicIcon n="user-round" /> Mi perfil</button>
              <button type="button" onClick={() => accountAction(onSignOut)}><PublicIcon n="log-out" /> Cerrar sesión</button>
            </div>
          </details>
        </div>
      </header>
      <main id="principal" tabIndex={-1}>
        {current !== "dashboard" && pages.some((page) => page.id === "dashboard") && (
          <nav className="fy-breadcrumb" aria-label="Ruta de navegación">
            <button type="button" onClick={() => navigate("dashboard")}>Inicio</button>
            <PublicIcon n="chevron-right" s={14} /><b aria-current="page">{pages.find((page) => page.id === current)?.label}</b>
          </nav>
        )}
        {children}
      </main>
    </div>
    <dialog className="fy-layout-dialog fy-nav-drawer" ref={drawer} aria-label="Menú">
      <div className="fy-dialog-head"><strong>Menú</strong><button type="button" aria-label="Cerrar menú" onClick={() => drawer.current?.close()}><PublicIcon n="x" /></button></div>
      {rail()}
    </dialog>
    <dialog className="fy-layout-dialog" ref={search} aria-label="Buscar">
      <div className="fy-dialog-head"><strong>Buscar</strong><button type="button" aria-label="Cerrar búsqueda" onClick={() => search.current?.close()}><PublicIcon n="x" /></button></div>
      <input aria-label="Buscar secciones" type="search" autoFocus value={query}
        placeholder="Buscar secciones" onChange={(event) => setQuery(event.target.value)} />
      <div className="fy-search-results">
        {pages.filter((page) => matches(query, page.label)).map(({ id, label, glyph }) => (
          <button type="button" key={id} onClick={() => navigate(id)}>{glyph}{label}</button>
        ))}
        {!pages.some((page) => matches(query, page.label)) && <p role="status">Sin secciones coincidentes.</p>}
      </div>
    </dialog>
  </div>;
}
