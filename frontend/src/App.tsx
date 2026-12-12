import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import FieldPage from "./components/FieldPage";
import LoginPage from "./components/LoginPage";
import PurchasesPage from "./components/PurchasesPage";
import CardexOperations from "./components/CardexOperations";
import BudgetConsumption from "./components/BudgetConsumption";
import ProfileDialog from "./components/ProfileDialog";
import WorkDetail from "./components/WorkDetail";
import { api, isDemoMode } from "./services/api";
import { money, moneyOrDash } from "./utils/format";
import { workStatusClass as statusClass } from "./utils/work";
import { normalizeAuthUser } from "./services/auth";
import { clearTokens, closeSession, getAccessToken } from "./services/authSession";
import { fieldOwner, readFieldCache, readFieldProfile, saveFieldCache, saveFieldProfile } from "./services/offlineReports";
import type { AuthUser, DashboardSummary, FieldCatalogItem, FieldWork, InventoryItem, Movement, NewInventoryItem, NewWork, ReportFormat, ReportType, SelectOption, Work, WorkOptions } from "./types";

type Page = "dashboard" | "field" | "purchases" | "inventory" | "works" | "movements" | "reports";
type IconName = "grid" | "box" | "briefcase" | "arrows" | "chart" | "bell" | "search" | "plus" | "arrow" | "warning" | "clock" | "money" | "chevron" | "close" | "download" | "clipboard";

const navigation: { id: Page; label: string; icon: IconName }[] = [
  { id: "dashboard", label: "Resumen", icon: "grid" },
  { id: "field", label: "Terreno", icon: "clipboard" },
  { id: "purchases", label: "Compras", icon: "money" },
  { id: "inventory", label: "Inventario", icon: "box" },
  { id: "works", label: "Obras", icon: "briefcase" },
  { id: "movements", label: "Movimientos", icon: "arrows" },
  { id: "reports", label: "Reportes", icon: "chart" }
];

const pageTitles: Record<Page, string> = {
  dashboard: "Resumen general",
  field: "Trabajo en terreno",
  purchases: "Compras",
  inventory: "Inventario",
  works: "Obras y servicios",
  movements: "Kardex de movimientos",
  reports: "Reportes"
};

const iconPaths: Record<IconName, string[]> = {
  grid: ["M3 3h7v7H3z", "M14 3h7v7h-7z", "M14 14h7v7h-7z", "M3 14h7v7H3z"],
  box: ["m21 8-9-5-9 5 9 5 9-5Z", "M3 8v9l9 5 9-5V8", "M12 13v9", "m7.5 5.5 9 5"],
  briefcase: ["M3 7h18v13H3z", "M8 7V4h8v3", "M3 12h18", "M10 12v2h4v-2"],
  arrows: ["M7 7h14l-4-4", "M17 17H3l4 4", "M21 7v5", "M3 17v-5"],
  chart: ["M3 3v18h18", "m19 9-5 5-4-4-5 5", "M19 9h-5", "M19 9v5"],
  bell: ["M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9", "M10 21h4"],
  search: ["m21 21-4.3-4.3", "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Z"],
  plus: ["M12 5v14", "M5 12h14"],
  arrow: ["M7 17 17 7", "M7 7h10v10"],
  warning: ["M10.3 3.9 2.5 17.4A2 2 0 0 0 4.2 20h15.6a2 2 0 0 0 1.7-2.6L13.7 3.9a2 2 0 0 0-3.4 0Z", "M12 9v4", "M12 17h.01"],
  clock: ["M12 8v4l3 2", "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"],
  money: ["M12 2v20", "M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"],
  chevron: ["m9 18 6-6-6-6"],
  close: ["M18 6 6 18", "m6 6 12 12"],
  download: ["M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "m7 10 5 5 5-5", "M12 15V3"],
  clipboard: ["M9 5H5v16h14V5h-4", "M9 3h6v4H9z", "M9 12h6", "M9 16h6"]
};

function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {iconPaths[name].map((path) => <path d={path} key={path} />)}
    </svg>
  );
}



/**
 * Matriz rol → pantallas, alineada a `roles_permitidos` de cada vista del
 * backend. Si agregás una pantalla que golpea un endpoint nuevo, revisá el
 * `roles_permitidos` de esa vista antes de habilitarla: un 403 rompe la carga.
 *
 * Claves = `nombre_rol` normalizado (minúsculas, sin acentos, espacios → `_`).
 */
const PAGES_BY_ROLE: Record<string, Page[]> = {
  // Roles reales (`app_auth/permissions.py`).
  administrador_general: ["dashboard", "field", "purchases", "inventory", "works", "movements", "reports"],
  administrativo_y_finanzas: ["dashboard", "purchases", "inventory", "works", "reports"],
  administrador_de_bodega: ["purchases", "inventory", "works", "movements"],
  supervisor_de_obras: ["inventory", "works"],
  tecnico_de_terreno: ["field"],
  perfil_consulta: ["works", "movements", "reports"],
  // Alias cortos para modo demostración y pruebas locales.
  administrador: ["dashboard", "field", "purchases", "inventory", "works", "movements", "reports"],
  admin: ["dashboard", "field", "purchases", "inventory", "works", "movements", "reports"],
  finanzas: ["dashboard", "purchases", "inventory", "works", "reports"],
  bodega: ["purchases", "inventory", "works", "movements"],
  supervisor: ["inventory", "works"],
  tecnico: ["field"],
  consulta: ["works", "movements", "reports"]
};

function normalizeRole(role: string) {
  return role.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[\s-]+/g, "_");
}

function hasAnyRole(user: AuthUser, keys: string[]) {
  return user.roles.map(normalizeRole).some((role) => keys.includes(role));
}

function allowedPagesFor(user: AuthUser): Page[] {
  const roles = user.roles.map(normalizeRole);
  const pageSet = new Set(roles.flatMap((role) => PAGES_BY_ROLE[role] ?? []));
  return navigation.map(({ id }) => id).filter((page) => pageSet.has(page));
}

/** Proyecta el `ruta_destino` que envía Django sobre las pantallas que existen hoy. */
const LANDING_BY_ROUTE: Record<string, Page> = {
  "/dashboard": "dashboard",
  "/finanzas": "dashboard",
  "/bodega": "inventory",
  "/obras": "works",
  "/pwa/mis-obras": "field",
  "/auditoria": "movements"
};

function defaultPageFor(user: AuthUser, mobile: boolean): Page {
  const pages = allowedPagesFor(user);
  if (pages.length === 0) return "field";
  if (mobile && pages.includes("field")) return "field";
  const landing = user.rutaDestino ? LANDING_BY_ROUTE[user.rutaDestino] : undefined;
  if (landing && pages.includes(landing)) return landing;
  return pages.includes("dashboard") ? "dashboard" : pages[0];
}

function userInitials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0].toLocaleUpperCase("es")).join("");
}

function App() {
  const [isMobileExperience, setIsMobileExperience] = useState(() => window.matchMedia("(max-width: 600px)").matches);
  const [page, setPage] = useState<Page>("dashboard");
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [authRestoring, setAuthRestoring] = useState(() => Boolean(getAccessToken()));
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [works, setWorks] = useState<Work[]>([]);
  const [fieldWorks, setFieldWorks] = useState<FieldWork[]>([]);
  const [fieldCatalog, setFieldCatalog] = useState<FieldCatalogItem[]>([]);
  const [movements, setMovements] = useState<Movement[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [showNewItem, setShowNewItem] = useState(false);
  const [showNewWork, setShowNewWork] = useState(false);
  const [showProfile, setShowProfile] = useState(false);
  const loadGeneration = useRef(0);

  useEffect(() => {
    if (!getAccessToken()) return;
    let active = true;
    const cached = readFieldProfile();
    function restoreField() {
      if (active && cached && allowedPagesFor(cached).includes("field")) {
        setAuthUser(cached);
        setPage("field");
        return true;
      }
      return false;
    }
    if (!navigator.onLine && restoreField()) {
      setAuthRestoring(false);
      return;
    }
    void api.getCurrentUser().then((profile) => {
      if (!active) return;
      const user = normalizeAuthUser(profile);
      if (allowedPagesFor(user).length === 0) {
        clearTokens();
        return;
      }
      if (allowedPagesFor(user).includes("field")) saveFieldProfile(user);
      setAuthUser(user);
      setPage(defaultPageFor(user, window.matchMedia("(max-width: 600px)").matches));
    }).catch((error: unknown) => {
      if (!active) return;
      if (!(error instanceof TypeError && restoreField())) clearTokens();
    }).finally(() => {
      if (active) setAuthRestoring(false);
    });
    return () => { active = false; };
  }, []);

  async function acceptAuthenticatedUser(user: AuthUser) {
    if (allowedPagesFor(user).length === 0) {
      clearTokens();
      throw new Error(`El rol "${user.roles.join(", ")}" no tiene acceso configurado en esta aplicación.`);
    }
    if (allowedPagesFor(user).includes("field")) saveFieldProfile(user);
    setAuthUser(user);
    setPage(defaultPageFor(user, window.matchMedia("(max-width: 600px)").matches));
  }

  function enterDemo() {
    setAuthUser({ id: "demo", rut: "12.345.678-5", name: "María González", roles: ["administrador"] });
    setPage(defaultPageFor({ id: "demo", rut: "12.345.678-5", name: "María González", roles: ["administrador"] }, window.matchMedia("(max-width: 600px)").matches));
  }

  function signOut() {
    loadGeneration.current += 1;
    void closeSession().catch(() => undefined);
    setAuthUser(null);
    setSummary(null);
    setItems([]);
    setWorks([]);
    setFieldWorks([]);
    setFieldCatalog([]);
    setMovements([]);
    setError("");
    setShowNewItem(false);
    setShowNewWork(false);
    setPage("dashboard");
  }

  async function loadData() {
    if (!authUser) return;
    const generation = ++loadGeneration.current;
    setLoading(true);
    setError("");
    const allowedPages = allowedPagesFor(authUser);
    // Cada bandera depende solo de la pantalla que la usa: si `dashboard`
    // arrastrara el kardex, un rol sin acceso a movimientos recibiría un 403
    // que tumbaba toda la carga.
    const canViewSummary = allowedPages.includes("dashboard");
    const canViewInventory = allowedPages.includes("inventory") || allowedPages.includes("dashboard");
    const canViewWorks = allowedPages.includes("works") || allowedPages.includes("reports");
    const canViewMovements = allowedPages.includes("movements");
    const canViewField = allowedPages.includes("field");
    const owner = fieldOwner(authUser.id);
    const fieldCache = canViewField ? readFieldCache(owner) : { works: [], catalog: [] };
    if (!isDemoMode && !navigator.onLine) {
      setFieldWorks(fieldCache.works);
      setFieldCatalog(fieldCache.catalog);
      setLoading(false);
      return;
    }

    const failures: string[] = [];
    function settle<T>(result: PromiseSettledResult<T>, fallback: T): T {
      if (result.status === "fulfilled") return result.value;
      failures.push(result.reason instanceof Error ? result.reason.message : "No se pudieron cargar los datos.");
      return fallback;
    }

    try {
      const [summaryResult, itemsResult, worksResult, fieldResult, catalogResult, movementsResult] = await Promise.allSettled([
        canViewSummary ? api.getDashboard() : Promise.resolve(null),
        canViewInventory ? api.getInventory() : Promise.resolve([]),
        canViewWorks ? api.getWorks() : Promise.resolve([]),
        canViewField ? api.getFieldWorks(authUser.name) : Promise.resolve([]),
        canViewField ? api.getFieldCatalog() : Promise.resolve([]),
        canViewMovements ? api.getMovements() : Promise.resolve([])
      ]);
      if (generation !== loadGeneration.current) return;
      setSummary(settle(summaryResult, null));
      setItems(settle(itemsResult, []));
      setWorks(settle(worksResult, []));
      const assignments = settle(fieldResult, fieldCache.works);
      const catalog = settle(catalogResult, fieldCache.catalog);
      setFieldWorks(assignments);
      setFieldCatalog(catalog);
      if (canViewField && !isDemoMode) saveFieldCache(owner, { works: assignments, catalog });
      setMovements(settle(movementsResult, []));
      if (failures.length > 0) setError(failures[0]);
    } finally {
      if (generation === loadGeneration.current) setLoading(false);
    }
  }

  useEffect(() => {
    if (!authUser) return;
    void loadData();
    const reconnect = () => { void loadData(); };
    window.addEventListener("online", reconnect);
    return () => { window.removeEventListener("online", reconnect); };
  }, [authUser]);

  useEffect(() => {
    const mediaQuery = window.matchMedia("(max-width: 600px)");
    const updateExperience = (event: MediaQueryListEvent) => {
      if (event.matches === isMobileExperience) return;
      setIsMobileExperience(event.matches);
      if (authUser) {
        const allowedPages = allowedPagesFor(authUser);
        if (!allowedPages.includes(page)) setPage(defaultPageFor(authUser, event.matches));
      }
    };
    mediaQuery.addEventListener("change", updateExperience);
    return () => mediaQuery.removeEventListener("change", updateExperience);
  }, [authUser, isMobileExperience, page]);

  if (authRestoring) {
    return <main className="auth-loading"><span className="login-spinner" /><p>Verificando tu sesión segura...</p></main>;
  }
  if (!authUser) {
    return <LoginPage onAuthenticated={acceptAuthenticatedUser} onDemo={enterDemo} />;
  }

  const allowedPages = allowedPagesFor(authUser);
  // Escritura real del backend: catálogo solo Admin General y Bodega
  // (`ROLES_ESCRITURA_CATALOGO`); obras solo Admin General y Supervisor
  // (`ROLES_CREACION_OBRA`). Mostrar el botón a un rol sin permiso termina en 403.
  const canCreateItem = hasAnyRole(authUser, ["administrador_general", "administrador_de_bodega", "administrador", "admin", "bodega"]);
  const canCreateWork = hasAnyRole(authUser, ["administrador_general", "supervisor_de_obras", "administrador", "admin", "supervisor"]);
  const canSetWorkBudget = hasAnyRole(authUser, ["administrador_general", "administrador", "admin"]);
  const isAdmin = hasAnyRole(authUser, ["administrador_general", "administrador", "admin"]);
  const canConfirmPurchase = isAdmin || hasAnyRole(authUser, ["administrativo_y_finanzas", "finanzas"]);
  // Lectura de terreno y bitácora: espejo de `roles_permitidos` del backend.
  const canViewWorkSheets = hasAnyRole(authUser, ["administrador_general", "supervisor_de_obras", "tecnico_de_terreno", "perfil_consulta", "administrador", "admin", "supervisor", "tecnico", "consulta"]);
  const canViewWorkAudit = hasAnyRole(authUser, ["administrador_general", "perfil_consulta", "administrador", "admin", "consulta"]);
  // Edición de obra (`ROLES_EDICION_OBRA`) y los límites que aplica el servicio.
  const canEditWork = hasAnyRole(authUser, ["administrador_general", "administrativo_y_finanzas", "supervisor_de_obras", "administrador", "admin", "finanzas", "supervisor"]);
  const canEditWorkBudget = hasAnyRole(authUser, ["administrador_general", "administrativo_y_finanzas", "administrador", "admin", "finanzas"]);
  const canReassignWorkSupervisor = isAdmin;
  const canReassignWorkTechnician = hasAnyRole(authUser, ["administrador_general", "supervisor_de_obras", "administrador", "admin", "supervisor"]);
  // `/field/my-works/` solo devuelve las obras del técnico autenticado para ese rol.
  const canViewFieldActivity = hasAnyRole(authUser, ["tecnico_de_terreno", "tecnico"]);
  const visibleNavigation = navigation.filter((item) => allowedPages.includes(item.id) && (!isDemoMode || item.id !== "purchases"));
  const visibleMobileNavigation = visibleNavigation.filter((item) => item.id !== "reports");
  const roleLabel = authUser.roles.map((role) => role.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toLocaleUpperCase("es"))).join(" · ");

  async function addItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const newItem: NewInventoryItem = {
      sku: String(form.get("sku")).trim(),
      name: String(form.get("name")).trim(),
      categoryId: Number(form.get("categoryId")),
      minimumStock: Number(form.get("minimumStock")),
      unit: String(form.get("unit")),
      location: String(form.get("location")).trim()
    };
    try {
      const created = await api.createInventoryItem(newItem);
      const nextItems = [created, ...items];
      setItems(nextItems);
      setSummary((currentSummary) => currentSummary ? {
        ...currentSummary,
        lowStockCount: nextItems.filter((item) => item.stock <= item.minimumStock).length
      } : currentSummary);
      setError("");
      setShowNewItem(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo crear el artículo.");
    }
  }

  async function addWork(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const technicianRaw = String(form.get("technicianId") ?? "").trim();
    const budgetRaw = form.get("budget");
    const newWork: NewWork = {
      code: String(form.get("code")).trim(),
      name: String(form.get("name")).trim(),
      clientId: Number(form.get("clientId")),
      location: String(form.get("location")).trim(),
      serviceType: String(form.get("serviceType")),
      supervisorId: Number(form.get("supervisorId")),
      technicianId: technicianRaw ? Number(technicianRaw) : null,
      ...(budgetRaw !== null && String(budgetRaw).trim() !== "" ? { budget: Number(budgetRaw) } : {})
    };
    try {
      const created = await api.createWork(newWork);
      setWorks((current) => [created, ...current]);
      if (created.status === "En proceso") {
        setSummary((current) => current ? { ...current, activeWorks: current.activeWorks + 1 } : current);
      }
      setError("");
      setShowNewWork(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo crear la obra.");
    }
  }

  const openNewItem = () => setShowNewItem(true);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <img src="/assets/frio-spa-logo.png" alt="Frío y Agroindustria SpA" />
        </div>
        <div className="workspace-label">GESTIÓN OPERACIONAL</div>
        <nav className="side-nav" aria-label="Navegación principal">
          {visibleNavigation.map((item) => (
            <button className={`nav-link ${page === item.id ? "active" : ""}`} key={item.id} onClick={() => { setPage(item.id); setQuery(""); }}>
              <Icon name={item.icon} /><span>{item.label}</span>
              {item.id === "inventory" && summary && summary.lowStockCount > 0 && <span className="nav-count">{summary.lowStockCount}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="user-card">
            <div className="avatar">{userInitials(authUser.name)}</div>
            <div><strong>{authUser.name}</strong><span>{roleLabel}</span></div>
          </div>
          <div className="sidebar-footnote">Frío y Agroindustria SpA <span>v0.1.0</span></div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb"><span>FYAG</span><Icon name="chevron" size={15} /><strong>{pageTitles[page]}</strong></div>
          <div className="topbar-actions">
            <span className={`connection-status ${authUser.id === "demo" ? "demo" : ""}`}><span className="status-dot" />{authUser.id === "demo" ? "Modo demostración" : "Sesión segura"}</span>
            <button className="profile-button" onClick={() => setShowProfile(true)} aria-label="Mi perfil">
              <div className="topbar-user"><strong>{authUser.name}</strong><span>{roleLabel}</span></div>
              <div className="avatar top-avatar">{userInitials(authUser.name)}</div>
            </button>
            <button className="logout-button" onClick={signOut} aria-label="Cerrar sesión"><Icon name="close" size={16} /><span>Salir</span></button>
          </div>
        </header>

        <div className="page-content">
          {error && <div className="error-banner" role="alert"><span>{error}</span><button onClick={() => void loadData()}>Reintentar</button></div>}
          {loading && <div className="loading-line">Cargando información...</div>}
          {page === "dashboard" && summary && allowedPages.includes("dashboard") && <Dashboard summary={summary} items={items} onNavigate={setPage} userName={authUser.name} />}
          {page === "field" && allowedPages.includes("field") && <FieldPage key={authUser.id} works={fieldWorks} catalog={fieldCatalog} owner={fieldOwner(authUser.id)} />}
          {page === "purchases" && allowedPages.includes("purchases") && !isDemoMode && <PurchasesPage items={items} canConfirm={canConfirmPurchase} onConfirmed={() => { void loadData(); }} />}
          {page === "inventory" && allowedPages.includes("inventory") && <Inventory items={items} query={query} onQuery={setQuery} onAdd={canCreateItem ? openNewItem : undefined} />}
          {page === "works" && allowedPages.includes("works") && <Works works={works} query={query} onQuery={setQuery} onAdd={canCreateWork ? () => setShowNewWork(true) : undefined}
            isAdmin={isAdmin} canViewSheets={canViewWorkSheets} canViewAudit={canViewWorkAudit}
            canEdit={canEditWork} canEditBudget={canEditWorkBudget}
            canReassignSupervisor={canReassignWorkSupervisor} canReassignTechnician={canReassignWorkTechnician}
            onChanged={(work) => { setWorks((current) => current.map((item) => item.id === work.id ? work : item)); void loadData(); }} />}
          {page === "movements" && allowedPages.includes("movements") && <Movements movements={movements} query={query} onQuery={setQuery}>
            {!isDemoMode && <CardexOperations items={items} works={works} movements={movements} canWrite={canCreateItem} isAdmin={isAdmin} onChanged={() => { void loadData(); }} />}
          </Movements>}
          {page === "reports" && allowedPages.includes("reports") && <Reports summary={summary} works={works} />}
        </div>
        <footer className="mobile-footer">FYAG · Gestión operacional</footer>
      </main>

      {showNewItem && <NewItemDialog onClose={() => setShowNewItem(false)} onSubmit={addItem} />}
      {showNewWork && <NewWorkDialog onClose={() => setShowNewWork(false)} onSubmit={addWork} canSetBudget={canSetWorkBudget} />}
      {showProfile && <ProfileDialog user={authUser} showActivity={canViewFieldActivity} onClose={() => setShowProfile(false)} />}
      {visibleMobileNavigation.length > 1 && <nav className="mobile-nav" aria-label="Navegación móvil" style={{ gridTemplateColumns: `repeat(${visibleMobileNavigation.length}, minmax(0, 1fr))` }}>
        {visibleMobileNavigation.map((item) => (
          <button key={item.id} className={page === item.id ? "selected" : ""} onClick={() => { setPage(item.id); setQuery(""); }}>
            <Icon name={item.icon} size={21} /><span>{item.id === "movements" ? "Kardex" : item.label}</span>
          </button>
        ))}
      </nav>}
    </div>
  );
}

function PageHeading({ eyebrow, title, description, action }: { eyebrow?: string; title: string; description: string; action?: ReactNode }) {
  return (
    <div className="page-heading">
      <div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1><p>{description}</p></div>
      {action && <div className="heading-action">{action}</div>}
    </div>
  );
}

function Dashboard({ summary, items, onNavigate, userName }: { summary: DashboardSummary; items: InventoryItem[]; onNavigate: (page: Page) => void; userName: string }) {
  const alerts = items.filter((item) => item.stock <= item.minimumStock);
  const margin = summary.monthlyRevenue > 0 ? Math.round((summary.monthlyRevenue - summary.monthlyCosts) / summary.monthlyRevenue * 100) : 0;
  const now = new Date();
  const greeting = now.getHours() < 12 ? "Buenos días" : now.getHours() < 20 ? "Buenas tardes" : "Buenas noches";
  const today = now.toLocaleDateString("es-CL", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  return (
    <>
      <PageHeading eyebrow={today} title={`${greeting}, ${userName.split(" ")[0]}`} description="Aquí tienes el estado de las operaciones de hoy." action={<button className="button button-outline" onClick={() => onNavigate("reports")}><Icon name="download" size={17} /> Ver reportes</button>} />
      {isDemoMode && <div className="demo-banner"><span className="demo-spark">i</span><div><strong>Estás viendo datos de demostración</strong><span>Desactiva VITE_DEMO_MODE para usar el backend.</span></div><button onClick={() => onNavigate("inventory")}>Explorar inventario <Icon name="arrow" size={15} /></button></div>}
      <section className="stats-grid" aria-label="Indicadores principales">
        <StatCard label="Obras activas" value={String(summary.activeWorks)} note="Obras en proceso" icon="briefcase" tone="blue" />
        <StatCard label="Cobros del mes" value={money(summary.monthlyRevenue)} note="Cobros de clientes registrados" icon="money" tone="green" />
        <StatCard label="Pagos del mes" value={money(summary.monthlyCosts)} note={`${margin}% margen estimado`} icon="chart" tone="purple" />
        <StatCard label="Stock bajo" value={String(summary.lowStockCount)} note="Artículos bajo mínimo" icon="warning" tone="red" alert onClick={() => onNavigate("inventory")} />
      </section>

      <section className="dashboard-grid">
        <div className="panel works-panel">
          <div className="panel-heading"><div><h2>Obras recientes</h2><p>Últimas obras registradas y su estado oficial</p></div><button className="text-button" onClick={() => onNavigate("works")}>Ver todas <Icon name="arrow" size={15} /></button></div>
          <div className="progress-list">
            {summary.workProgress.map((work, index) => <div className="progress-row" key={`${work.name}-${index}`}>
              <div className="progress-top"><strong>{work.name}</strong><span className={`status-pill ${statusClass(work.status)}`}>{work.status}</span></div>
            </div>)}
            {summary.workProgress.length === 0 && <p className="empty-note">No hay obras registradas.</p>}
          </div>
          <p className="empty-note">La obra no registra porcentaje de avance: el estado oficial es el único indicador operativo.</p>
          <div className="panel-divider" />
          <div className="financial-summary"><div className="financial-copy"><span>Margen estimado del mes</span><strong>{margin}%</strong></div><div className="financial-bar"><span style={{ width: `${Math.min(margin, 100)}%` }} /></div><div className="financial-foot"><span>Ingresos <b>{money(summary.monthlyRevenue)}</b></span><span>Costos <b>{money(summary.monthlyCosts)}</b></span></div></div>
        </div>

        <div className="panel stock-panel">
          <div className="panel-heading"><div><h2>Alertas de inventario</h2><p>{alerts.length} artículos necesitan reposición</p></div><button className="panel-icon" onClick={() => onNavigate("inventory")} aria-label="Ir a inventario"><Icon name="arrow" size={17} /></button></div>
          <div className="alert-list">{alerts.length === 0 ? <p className="empty-note">No hay alertas de stock.</p> : alerts.slice(0, 4).map((item) => <div className="alert-row" key={item.id}>
            <div className="item-mark"><Icon name="box" size={17} /></div><div className="alert-item-copy"><strong>{item.name}</strong><span>{item.sku} · {item.location.split(" · ")[0]}</span></div><div className="stock-level"><strong className="text-red">{item.stock} {item.unit}</strong><span>Mín. {item.minimumStock}</span></div>
          </div>)}</div>
          <button className="button button-light full-button" onClick={() => onNavigate("inventory")}>Revisar inventario <Icon name="arrow" size={15} /></button>
        </div>
      </section>

      <section className="panel movements-panel">
        <div className="panel-heading"><div><h2>Movimientos recientes</h2><p>Últimos ingresos y egresos de bodega</p></div><button className="text-button" onClick={() => onNavigate("movements")}>Ver Kardex <Icon name="arrow" size={15} /></button></div>
        <MovementTable movements={summary.recentMovements.slice(0, 4)} compact />
      </section>
    </>
  );
}

function StatCard({ label, value, note, icon, tone, trend, alert, onClick }: { label: string; value: string; note: string; icon: IconName; tone: string; trend?: string; alert?: boolean; onClick?: () => void }) {
  const contents = <><div className="stat-top"><span>{label}</span><span className={`stat-icon ${tone}`}><Icon name={icon} size={18} /></span></div><strong className={`stat-value ${alert ? "text-red" : ""}`}>{value}</strong><div className="stat-bottom">{trend && <span className="trend">{trend}</span>}<span>{note}</span></div></>;
  return onClick ? <button className="stat-card stat-clickable" onClick={onClick}>{contents}</button> : <div className="stat-card">{contents}</div>;
}

function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (value: string) => void; placeholder: string }) {
  return <label className="search-box"><Icon name="search" size={18} /><input value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} /></label>;
}

function Inventory({ items, query, onQuery, onAdd }: { items: InventoryItem[]; query: string; onQuery: (value: string) => void; onAdd?: () => void }) {
  const term = query.trim().toLocaleLowerCase("es");
  const filtered = items.filter((item) => `${item.sku} ${item.name} ${item.category} ${item.location}`.toLocaleLowerCase("es").includes(term));
  const lowStock = items.filter((item) => item.stock <= item.minimumStock).length;
  const locationCount = new Set(items.map((item) => item.location.split(" · ")[0])).size;
  return <>
    <PageHeading eyebrow="BODEGA Y EXISTENCIAS" title="Inventario" description="Controla tus materiales, niveles de stock y ubicaciones." action={onAdd ? <button className="button button-primary" onClick={onAdd}><Icon name="plus" size={18} /> Nuevo artículo</button> : undefined} />
    <div className="inventory-summary"><div><span className="summary-icon"><Icon name="box" /></span><span><strong>{items.length}</strong><small>Artículos en catálogo</small></span></div><div><span className="summary-icon warning-icon"><Icon name="warning" /></span><span><strong>{lowStock}</strong><small>Requieren reposición</small></span></div><div><span className="summary-icon"><Icon name="briefcase" /></span><span><strong>{locationCount}</strong><small>Ubicaciones de bodega</small></span></div></div>
    <section className="panel table-panel"><div className="table-toolbar"><div><h2>Catálogo de artículos</h2><p>Stock actualizado en tiempo real</p></div><SearchBox value={query} onChange={onQuery} placeholder="Buscar artículo o código..." /></div>
      <div className="table-scroll"><table><thead><tr><th>ARTÍCULO</th><th>CATEGORÍA</th><th>STOCK ACTUAL</th><th>STOCK MÍNIMO</th><th>UBICACIÓN</th><th>ESTADO</th></tr></thead><tbody>
        {filtered.map((item) => { const isLow = item.stock <= item.minimumStock; return <tr key={item.id}><td><div className="table-item"><div className="table-item-icon">{item.imageUrl ? <img className="inventory-item-image" src={item.imageUrl} alt="" loading="lazy" /> : <Icon name="box" size={17} />}</div><div><strong>{item.name}</strong><span>{item.sku}</span></div></div></td><td>{item.category}</td><td><strong className={isLow ? "text-red" : ""}>{item.stock} {item.unit}</strong></td><td>{item.minimumStock} {item.unit}</td><td>{item.location}</td><td><span className={`status-pill ${isLow ? "status-low" : "status-ok"}`}><i />{isLow ? "Stock bajo" : "Disponible"}</span></td></tr>; })}
      </tbody></table>{filtered.length === 0 && <div className="empty-table">No encontramos artículos para esa búsqueda.</div>}</div>
      <div className="table-foot"><span>Mostrando {filtered.length} de {items.length} artículos</span><div className="pagination"><button disabled aria-label="Página anterior">‹</button><button className="current-page">1</button><button disabled aria-label="Página siguiente">›</button></div></div>
    </section>
    <p className="traceability-note"><Icon name="warning" size={16} /> El stock ingresa mediante movimientos trazables. Los movimientos confirmados no se eliminan; las correcciones se registran mediante reversas justificadas.</p>
  </>;
}

function Works({ works, query, onQuery, onAdd, isAdmin, canViewSheets, canViewAudit, canEdit, canEditBudget, canReassignSupervisor, canReassignTechnician, onChanged }: {
  works: Work[]; query: string; onQuery: (value: string) => void; onAdd?: () => void;
  isAdmin: boolean; canViewSheets: boolean; canViewAudit: boolean;
  canEdit: boolean; canEditBudget: boolean;
  canReassignSupervisor: boolean; canReassignTechnician: boolean;
  onChanged: (work: Work) => void;
}) {
  const [selectedId, setSelectedId] = useState("");
  const selected = works.find((work) => work.id === selectedId);
  const filtered = works.filter((work) => `${work.name} ${work.client} ${work.code} ${work.assignedTo}`.toLocaleLowerCase("es").includes(query.trim().toLocaleLowerCase("es")));
  return <>
    <PageHeading eyebrow="SERVICIOS Y PROYECTOS" title="Obras y servicios" description="Seguimiento de ejecución, responsables y presupuesto." action={onAdd ? <button className="button button-primary" onClick={onAdd}><Icon name="plus" size={18} /> Nueva obra</button> : undefined} />
    {!isDemoMode && selected && <WorkDetail key={selected.id} workId={selected.id} canChangeStatus={Boolean(onAdd)} isAdmin={isAdmin}
      canEdit={canEdit} canEditBudget={canEditBudget} canReassignSupervisor={canReassignSupervisor} canReassignTechnician={canReassignTechnician}
      canViewSheets={canViewSheets} canViewAudit={canViewAudit} onChanged={onChanged} onClose={() => setSelectedId("")} />}
    <section className="panel table-panel"><div className="table-toolbar"><div><h2>Obras registradas</h2><p>Las obras cerradas requieren hoja firmada y costos imputados</p></div><SearchBox value={query} onChange={onQuery} placeholder="Buscar obra o cliente..." /></div>
      <div className="table-scroll"><table><thead><tr><th>OBRA</th><th>CLIENTE</th><th>RESPONSABLE</th><th>PRESUPUESTO</th><th>CONSUMO</th><th>ESTADO</th>{!isDemoMode && <th>ACCIÓN</th>}</tr></thead><tbody>
        {filtered.map((work) => <tr key={work.id}><td><div className="table-item"><div className="table-item-icon work-icon"><Icon name="briefcase" size={17} /></div><div><strong>{work.name}</strong><span>{work.code}</span></div></div></td><td>{work.client}</td><td>{work.assignedTo}</td><td>{moneyOrDash(work.budget)}</td><td><BudgetConsumption percentage={work.budgetConsumedPct} semaphore={work.budgetSemaphore} /></td><td><span className={`status-pill ${statusClass(work.status)}`}>{work.status}</span></td>{!isDemoMode && <td><button className="button button-outline" onClick={() => setSelectedId(work.id)} aria-label={`Abrir ficha de ${work.code}`}>Abrir obra</button></td>}</tr>)}
      </tbody></table>{filtered.length === 0 && <div className="empty-table">No encontramos obras para esa búsqueda.</div>}</div><div className="table-foot"><span>Mostrando {filtered.length} obras</span></div>
    </section>
    <div className="info-card"><Icon name="clock" /><div><strong>Requisitos para cerrar una obra</strong><p>Antes de finalizar, confirma que el técnico esté asignado, la hoja de trabajo firmada y todos los costos y horas imputados.</p></div></div>
  </>;
}

function Movements({ movements, query, onQuery, children }: {
  movements: Movement[]; query: string; onQuery: (value: string) => void; children?: ReactNode;
}) {
  const filtered = movements.filter((movement) => `${movement.item} ${movement.reference} ${movement.work ?? ""} ${movement.user}`.toLocaleLowerCase("es").includes(query.trim().toLocaleLowerCase("es")));
  return <>
    <PageHeading eyebrow="TRAZABILIDAD DE BODEGA" title="Kardex de movimientos" description="Registro auditable de ingresos y egresos de inventario." />
    {children}
    <section className="panel table-panel"><div className="table-toolbar"><div><h2>Historial de movimientos</h2><p>Cada movimiento queda asociado a un responsable y documento</p></div><div className="toolbar-actions"><SearchBox value={query} onChange={onQuery} placeholder="Buscar movimiento..." /><button className="button button-outline" onClick={() => exportMovements(filtered)}><Icon name="download" size={16} /> Exportar</button></div></div><MovementTable movements={filtered} /></section>
    <div className="info-card"><Icon name="warning" /><div><strong>Registro inmutable</strong><p>Los ingresos y egresos confirmados no se borran. Para corregir un movimiento, registra una reversa con su motivo y referencia.</p></div></div>
  </>;
}

function MovementTable({ movements, compact = false }: { movements: Movement[]; compact?: boolean }) {
  return <div className="table-scroll"><table><thead><tr><th>FECHA</th><th>ARTÍCULO</th><th>TIPO</th><th>CANTIDAD</th><th>DOCUMENTO / OBRA</th><th>RESPONSABLE</th></tr></thead><tbody>
    {movements.map((movement) => <tr key={movement.id}><td className="muted-cell">{movement.date}</td><td><strong>{movement.item}</strong></td><td><span className={`movement-type ${movement.direction === "Ingreso" ? "income" : "expense"}`}><i />{movement.type}</span></td><td><strong className={movement.direction === "Ingreso" ? "text-green" : ""}>{movement.direction === "Ingreso" ? "+" : "−"}{movement.quantity}</strong></td><td><div className="document-cell"><strong>{movement.reference}</strong><span>{movement.work ?? "Ingreso a bodega"}</span></div></td><td>{movement.user}</td></tr>)}
  </tbody></table>{movements.length === 0 && <div className="empty-table">{compact ? "Todavía no hay movimientos registrados." : "No hay movimientos que coincidan con la búsqueda."}</div>}</div>;
}

function Reports({ summary, works }: { summary: DashboardSummary | null; works: Work[] }) {
  const [activeTab, setActiveTab] = useState<"budget" | "export">("budget");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");

  const [reportType, setReportType] = useState<ReportType>("operativo");
  const [reportFormat, setReportFormat] = useState<ReportFormat>("xlsx");

  async function downloadReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setExporting(true);
    setExportError("");
    try {
      await api.downloadReport(reportType, reportFormat, {
        desde: String(data.get("desde") ?? ""),
        hasta: String(data.get("hasta") ?? ""),
        ...(data.get("obra") ? { obra: String(data.get("obra")) } : {}),
        ...(data.get("articulo") ? { articulo: String(data.get("articulo")) } : {})
      });
    } catch (reason) {
      setExportError(reason instanceof Error ? reason.message : "No se pudo generar el informe.");
    } finally {
      setExporting(false);
    }
  }

  return <>
    <PageHeading eyebrow="ANÁLISIS Y CONTROL" title="Reportes" description="Indicadores para revisar la rentabilidad y operación de tus obras." />
    {summary && <div className="stats-grid report-stats">
      <StatCard label="Cobros del mes" value={money(summary.monthlyRevenue)} note="Cobros de clientes registrados" icon="money" tone="green" />
      <StatCard label="Pagos del mes" value={money(summary.monthlyCosts)} note="Pagos a proveedores registrados" icon="chart" tone="purple" />
      <StatCard label="Flujo neto del mes" value={money(summary.monthlyRevenue - summary.monthlyCosts)} note="Cobros menos pagos" icon="chart" tone="blue" />
    </div>}
    <div className="report-tabs" role="tablist" aria-label="Reportes de obras">
      <button id="budget-tab" className={activeTab === "budget" ? "active" : ""} role="tab" aria-selected={activeTab === "budget"} aria-controls="budget-panel" onClick={() => setActiveTab("budget")}>Presupuesto por obra</button>
      <button id="export-tab" className={activeTab === "export" ? "active" : ""} role="tab" aria-selected={activeTab === "export"} aria-controls="export-panel" onClick={() => setActiveTab("export")}>Exportar informes</button>
    </div>
    {activeTab === "budget" ? (
      <section id="budget-panel" className="panel table-panel" role="tabpanel" aria-labelledby="budget-tab"><div className="table-toolbar"><div><h2>Presupuesto por obra</h2><p>Presupuesto aprobado, consumo real y estado oficial</p></div></div><div className="table-scroll"><table><thead><tr><th>OBRA</th><th>CLIENTE</th><th>PRESUPUESTO APROBADO</th><th>CONSUMO</th><th>ESTADO</th></tr></thead><tbody>{works.map((work) => <tr key={work.id}><td><div className="table-item"><div className="table-item-icon work-icon"><Icon name="briefcase" size={17} /></div><div><strong>{work.name}</strong><span>{work.code}</span></div></div></td><td>{work.client}</td><td>{moneyOrDash(work.budget)}</td><td><BudgetConsumption percentage={work.budgetConsumedPct} semaphore={work.budgetSemaphore} /></td><td><span className={`status-pill ${statusClass(work.status)}`}>{work.status}</span></td></tr>)}</tbody></table>{works.length === 0 && <div className="empty-table">No hay obras para incluir en el reporte.</div>}</div></section>
    ) : (
      <section id="export-panel" className="panel" role="tabpanel" aria-labelledby="export-tab">
        <form className="integration-form" onSubmit={downloadReport}>
          <h2>Exportar informe</h2>
          <fieldset className="form-grid" disabled={exporting || isDemoMode}>
            <label>Informe<select value={reportType} onChange={(event) => setReportType(event.target.value as ReportType)}>
              <option value="operativo">Operativo</option><option value="financiero">Financiero</option>
              <option value="mermas">Mermas</option><option value="cuadraturas">Cuadraturas</option>
              <option value="rentabilidad">Rentabilidad por obra</option>
            </select></label>
            <label>Formato<select value={reportFormat} onChange={(event) => setReportFormat(event.target.value as ReportFormat)}><option value="xlsx">Excel</option><option value="pdf">PDF</option></select></label>
            <label>Desde<input type="date" name="desde" /></label><label>Hasta<input type="date" name="hasta" /></label>
            {(reportType === "operativo" || reportType === "rentabilidad" || reportType === "financiero") && <label>Código de obra<input name="obra" /></label>}
            {(reportType === "mermas" || reportType === "cuadraturas") && <label>SKU del artículo<input name="articulo" /></label>}
          </fieldset>
          {isDemoMode && <p>Conéctate a la API para exportar los informes.</p>}
          {exportError && <p className="field-error" role="alert">{exportError}</p>}
          <button className="button button-primary" disabled={exporting || isDemoMode}><Icon name="download" size={17} />{exporting ? "Generando informe…" : "Descargar informe"}</button>
        </form>
      </section>
    )}
    <p className="traceability-note">El consumo compara el costo real acumulado con el presupuesto aprobado: verde bajo 80%, amarillo entre 80% y 100%, rojo sobre 100%. Un guion indica que el rol no tiene visibilidad de montos.</p>
  </>;
}

function NewItemDialog({ onClose, onSubmit }: { onClose: () => void; onSubmit: (event: FormEvent<HTMLFormElement>) => void }) {
  const [categories, setCategories] = useState<SelectOption[]>([]);
  const [optionsError, setOptionsError] = useState("");
  const [loadingCategories, setLoadingCategories] = useState(true);
  useEffect(() => {
    let active = true;
    setLoadingCategories(true);
    api.getCategories()
      .then((list) => {
        if (active) setCategories(list);
      })
      .catch((reason) => {
        if (active) setOptionsError(reason instanceof Error ? reason.message : "No se pudieron cargar las categorías.");
      })
      .finally(() => {
        if (active) setLoadingCategories(false);
      });
    return () => {
      active = false;
    };
  }, []);
  const categoriesReady = !loadingCategories && categories.length > 0;

  return <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <form className="modal-card" onSubmit={onSubmit}>
      <div className="modal-heading"><div><span className="modal-icon"><Icon name="box" /></span><h2>Nuevo artículo</h2><p>Agrega un producto al catálogo de bodega.</p></div><button type="button" className="icon-button" onClick={onClose} aria-label="Cerrar"><Icon name="close" /></button></div>
      <div className="form-grid">
        <label>Código SKU<input name="sku" required placeholder="Ej. REF-025" /></label>
        <label>Nombre del artículo<input name="name" required placeholder="Nombre descriptivo" /></label>
        <label>Categoría<select name="categoryId" required defaultValue="" disabled={!categoriesReady}><option value="" disabled>{loadingCategories ? "Cargando categorías…" : categories.length === 0 ? "Sin categorías disponibles" : "Selecciona una categoría"}</option>{categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select></label>
        <label>Unidad<select name="unit" defaultValue="unidad"><option>unidad</option><option>metro</option><option>rollo</option><option>cilindro</option><option>litro</option></select></label>
        <label>Stock mínimo<input name="minimumStock" type="number" min="0" step="any" required defaultValue="1" /></label>
        <label className="full-field">Ubicación<input name="location" required placeholder="Ej. Bodega A · Est. 04" /></label>
      </div>
      {optionsError && <p className="report-export-error" role="alert">{optionsError}</p>}
      <div className="modal-footer"><button type="button" className="button button-outline" onClick={onClose}>Cancelar</button><button className="button button-primary" type="submit" disabled={!categoriesReady}>Guardar artículo</button></div>
    </form>
  </div>;
}

function NewWorkDialog({ onClose, onSubmit, canSetBudget }: { onClose: () => void; onSubmit: (event: FormEvent<HTMLFormElement>) => void; canSetBudget: boolean }) {
  const [options, setOptions] = useState<WorkOptions | null>(null);
  const [optionsError, setOptionsError] = useState("");
  const [loadingOptions, setLoadingOptions] = useState(true);
  useEffect(() => {
    let active = true;
    setLoadingOptions(true);
    api.getWorkOptions()
      .then((result) => {
        if (active) setOptions(result);
      })
      .catch((reason) => {
        if (active) setOptionsError(reason instanceof Error ? reason.message : "No se pudieron cargar los datos de la obra.");
      })
      .finally(() => {
        if (active) setLoadingOptions(false);
      });
    return () => {
      active = false;
    };
  }, []);
  const optionsReady = !loadingOptions && options !== null && options.clients.length > 0 && options.supervisors.length > 0;

  return <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <form className="modal-card" onSubmit={onSubmit}>
      <div className="modal-heading"><div><span className="modal-icon"><Icon name="briefcase" /></span><h2>Nueva obra</h2><p>Registra el proyecto y su responsable inicial.</p></div><button type="button" className="icon-button" onClick={onClose} aria-label="Cerrar"><Icon name="close" /></button></div>
      <div className="form-grid">
        <label>Código<input name="code" required placeholder="Ej. OB-2025-029" /></label>
        <label>Tipo de servicio<select name="serviceType" required defaultValue="" disabled={!optionsReady}><option value="" disabled>{loadingOptions ? "Cargando…" : "Selecciona un tipo"}</option>{options?.serviceTypes.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}</select></label>
        <label className="full-field">Nombre de la obra<input name="name" required placeholder="Descripción del servicio" /></label>
        <label>Cliente<select name="clientId" required defaultValue="" disabled={!optionsReady}><option value="" disabled>{loadingOptions ? "Cargando…" : "Selecciona un cliente"}</option>{options?.clients.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}</select></label>
        <label className="full-field">Ubicación<input name="location" required placeholder="Ej. Planta Frigorífica · Rancagua" /></label>
        <label>Supervisor responsable<select name="supervisorId" required defaultValue="" disabled={!optionsReady}><option value="" disabled>{loadingOptions ? "Cargando…" : "Selecciona un supervisor"}</option>{options?.supervisors.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}</select></label>
        <label>Técnico responsable<select name="technicianId" defaultValue="" disabled={!optionsReady}><option value="">Sin asignar</option>{options?.technicians.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}</select></label>
        {canSetBudget && <label>Presupuesto asignado<input name="budget" type="number" min="0" step="1" defaultValue="0" /></label>}
      </div>
      {optionsError && <p className="report-export-error" role="alert">{optionsError}</p>}
      {!loadingOptions && !optionsError && options && (options.clients.length === 0 || options.supervisors.length === 0) && (
        <p className="report-export-error" role="alert">No hay clientes o supervisores activos. Pide a administración que los registre antes de crear una obra.</p>
      )}
      <div className="modal-footer"><button type="button" className="button button-outline" onClick={onClose}>Cancelar</button><button className="button button-primary" type="submit" disabled={!optionsReady}>Guardar obra</button></div>
    </form>
  </div>;
}

function exportMovements(movements: Movement[]) {
  const rows = [
    ["Fecha", "Artículo", "Tipo", "Cantidad", "Documento", "Obra", "Responsable"],
    ...movements.map((movement) => [movement.date, movement.item, movement.type, String(movement.quantity), movement.reference, movement.work ?? "", movement.user])
  ];
  const csv = rows.map((row) => row.map((value) => `"${value.replace(/"/g, '""')}"`).join(";")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "fyag-kardex.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export default App;
