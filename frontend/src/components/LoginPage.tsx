import { BrandButton, PublicIcon, ThemeToggle } from "./public/PublicControls";
import { useState, type FormEvent } from "react";
import { isDemoMode } from "../services/api";
import { loginWithRut } from "../services/auth";
import { qaAccounts, qaPassword, qaQuickLoginEnabled, type QaAccount } from "../services/qaAccounts";
import { formatRut, isValidRut, normalizeRut } from "../utils/rut";
import type { AuthUser } from "../types";

interface LoginPageProps {
  onAuthenticated: (user: AuthUser) => Promise<void>;
  onDemo: () => void;
  onBack: () => void;
}

export default function LoginPage({ onAuthenticated, onDemo, onBack }: LoginPageProps) {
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
    <main className="fy-login">
      <section className="fy-login-panel" aria-labelledby="fy-login-title">
        <div className="fy-session">
          <div className="fy-access-header">
            <BrandButton onClick={onBack} />
            <ThemeToggle />
          </div>
          <h1 id="fy-login-title" tabIndex={-1}>Iniciar sesión</h1>
          <p>Accede a la plataforma de gestión de FYAG.</p>

          <form onSubmit={submit} noValidate aria-busy={submitting}>
            <label htmlFor="login-rut">RUT</label>
            <input id="login-rut" name="username" autoComplete="username" placeholder="12.345.678-5"
              autoCapitalize="characters" spellCheck={false} enterKeyHint="next"
              value={rut} onChange={(event) => setRut(formatRut(event.target.value))} required />

            <label htmlFor="login-password">Contraseña</label>
            <div className="fy-password">
              <input id="login-password" name="password" type={showPassword ? "text" : "password"}
                autoComplete="current-password" enterKeyHint="go"
                value={password} onChange={(event) => setPassword(event.target.value)} required />
              <button type="button" onClick={() => setShowPassword((visible) => !visible)}
                aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}>
                <PublicIcon n={showPassword ? "eye-off" : "eye"} />
              </button>
            </div>

            <label className="fy-remember">
              <input type="checkbox" checked={rememberRut} onChange={(event) => setRememberRut(event.target.checked)} />
              Recordar mi RUT en este dispositivo
            </label>
            {error && <p id="fy-login-error" role="alert">{error}</p>}
            <button className="fy-action" type="submit" disabled={submitting}>
              {submitting ? "Verificando acceso…" : "Ingresar"} <PublicIcon n="arrow-right" />
            </button>
          </form>

          {isDemoMode && <button className="fy-roles" type="button" onClick={onDemo}>Explorar modo demostración</button>}
          {qaQuickLoginEnabled && (
            <details className="fy-access-options">
              <summary>Accesos rápidos de QA</summary>
              <p>Ingresa con un perfil de prueba.</p>
              <div className="fy-qa-grid">
                {qaAccounts.map((account) => (
                  <button key={account.rut} type="button" onClick={() => void quickLogin(account)} disabled={submitting}>
                    <strong>{account.name}</strong>
                    <span>{account.role}</span>
                    <small>{formatRut(account.rut)}</small>
                  </button>
                ))}
              </div>
            </details>
          )}
          <button className="fy-home" type="button" onClick={onBack}>
            <PublicIcon n="arrow-left" s={16} />Volver al inicio
          </button>
        </div>
      </section>
    </main>
  );
}
