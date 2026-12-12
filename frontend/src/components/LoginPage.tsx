import { useState, type FormEvent } from "react";
import { isDemoMode } from "../services/api";
import { loginWithRut } from "../services/auth";
import { qaAccounts, qaPassword, qaQuickLoginEnabled, type QaAccount } from "../services/qaAccounts";
import { formatRut, isValidRut, normalizeRut } from "../utils/rut";
import type { AuthUser } from "../types";

interface LoginPageProps {
  onAuthenticated: (user: AuthUser) => Promise<void>;
  onDemo: () => void;
}

export default function LoginPage({ onAuthenticated, onDemo }: LoginPageProps) {
  const [rut, setRut] = useState(() => localStorage.getItem("fyag.lastRut") ?? "");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberRut, setRememberRut] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const cleanedRut = normalizeRut(rut);
    if (!isValidRut(cleanedRut)) {
      setError("Ingresa un RUT válido, por ejemplo 12.345.678-5.");
      return;
    }
    if (!password) {
      setError("Ingresa tu contraseña para continuar.");
      return;
    }

    setSubmitting(true);
    try {
      const user = await loginWithRut(cleanedRut, password);
      if (rememberRut) localStorage.setItem("fyag.lastRut", cleanedRut);
      else localStorage.removeItem("fyag.lastRut");
      await onAuthenticated(user);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo iniciar sesión. Inténtalo nuevamente.");
    } finally {
      setSubmitting(false);
    }
  }

  async function quickLogin(account: QaAccount) {
    setError("");
    if (!qaPassword) {
      setRut(formatRut(account.rut));
      setError("Falta VITE_QA_PASSWORD en frontend/.env.local para usar los accesos rápidos.");
      return;
    }
    setSubmitting(true);
    try {
      const user = await loginWithRut(account.rut, qaPassword);
      if (rememberRut) localStorage.setItem("fyag.lastRut", account.rut);
      else localStorage.removeItem("fyag.lastRut");
      await onAuthenticated(user);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo iniciar sesión. Inténtalo nuevamente.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-screen">
      <div className="login-background-shape login-shape-one" />
      <div className="login-background-shape login-shape-two" />
      <section className="login-brand-panel">
        <div className="login-brand-top">
          <div className="login-logo-card"><img src="/assets/frio-spa-logo.png" alt="Logo de Frío y Agroindustria" /></div>
          <span>PLATAFORMA DE GESTIÓN</span>
        </div>
        <div className="login-hero">
          <div className="login-hero-kicker"><span /> OPERACIONES CONECTADAS</div>
          <h1>Todo en orden.<br /><span>Todo en marcha.</span></h1>
          <p>Inventario, obras y equipos en terreno. Una sola plataforma para trabajar mejor, desde donde estés.</p>
        </div>
        <div className="login-feature-row">
          <div><span className="login-feature-icon">01</span><span><strong>Control de inventario</strong><small>Movimientos trazables en bodega</small></span></div>
          <div><span className="login-feature-icon">02</span><span><strong>Equipos en terreno</strong><small>Partes y avances desde tu móvil</small></span></div>
        </div>
        <img className="login-watermark" src="/assets/frio-spa-logo.png" alt="" aria-hidden="true" />
        <div className="login-brand-footer"><span>FRÍO Y AGROINDUSTRIA SpA</span><span>COMPROMETIDOS CON TU OPERACIÓN</span></div>
      </section>

      <section className="login-form-panel">
        <div className="login-form-card">
          <div className="login-mobile-brand"><img src="/assets/frio-spa-logo.png" alt="Frío y Agroindustria SpA" /><span>PLATAFORMA DE GESTIÓN</span></div>
          <div className="login-form-eyebrow"><span className="login-lock-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="4" y="10" width="16" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /><path d="M12 14v3" /></svg></span> ACCESO SEGURO</div>
          <h2>Bienvenido</h2>
          <p className="login-intro">Ingresa con tu RUT corporativo para continuar.</p>

          <form className="login-form" onSubmit={(event) => void submit(event)} noValidate>
            <label htmlFor="login-rut">RUT</label>
            <div className="login-input-wrap rut-input-wrap">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="8" r="4" /><path d="M5 21a7 7 0 0 1 14 0" /></svg>
              <input id="login-rut" name="username" type="text" inputMode="text" autoComplete="username" placeholder="12.345.678-5" value={rut} onChange={(event) => setRut(formatRut(event.target.value))} required />
            </div>

            <div className="login-label-row"><label htmlFor="login-password">Contraseña</label></div>
            <div className="login-input-wrap">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><rect x="4" y="10" width="16" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /></svg>
              <input id="login-password" name="password" type={showPassword ? "text" : "password"} autoComplete="current-password" placeholder="Ingresa tu contraseña" value={password} onChange={(event) => setPassword(event.target.value)} required />
              <button className="password-toggle" type="button" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}>{showPassword ? "Ocultar" : "Mostrar"}</button>
            </div>

            <label className="remember-rut"><input type="checkbox" checked={rememberRut} onChange={(event) => setRememberRut(event.target.checked)} /><span>Recordar mi RUT en este dispositivo</span></label>

            {error && <div className="login-error" role="alert"><span>!</span>{error}</div>}

            <button className="login-submit" type="submit" disabled={submitting}>
              <span>{submitting ? "Verificando acceso..." : "Ingresar a la plataforma"}</span>
              {!submitting && <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></svg>}
            </button>
          </form>

          {isDemoMode && <div className="login-demo">
            <span className="login-demo-divider"><i /> DESARROLLO LOCAL <i /></span>
            <p>El backend aún no está conectado. Puedes explorar la interfaz con datos de demostración.</p>
            <button type="button" onClick={onDemo}>Explorar modo demostración <span>→</span></button>
          </div>}

          {qaQuickLoginEnabled && <div className="login-qa">
            <span className="login-demo-divider"><i /> ACCESOS RÁPIDOS · QA <i /></span>
            <p>Entorno de revisión. Entra con un perfil de prueba sin escribir credenciales.</p>
            <div className="login-qa-grid">
              {qaAccounts.map((account) => <button key={account.rut} type="button" onClick={() => void quickLogin(account)} disabled={submitting}>
                <strong>{account.name}</strong>
                <span>{account.role}</span>
                <small>{formatRut(account.rut)}</small>
              </button>)}
            </div>
          </div>}

          <div className="login-privacy"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z" /><path d="m9 12 2 2 4-4" /></svg>Tu acceso está protegido y vinculado a tu perfil de trabajo.</div>
        </div>
        <div className="login-form-footer">¿Necesitas ayuda? Contacta al administrador del sistema.</div>
      </section>
    </main>
  );
}
