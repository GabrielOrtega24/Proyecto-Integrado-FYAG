import { api } from "./api";
import { clearTokens, saveTokens } from "./authSession";
import type { AuthUser } from "../types";

import { apiBaseUrl } from "./apiConfig";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function firstText(...values: unknown[]): string | undefined {
  for (const value of values) {
    if (typeof value === "string" && value.trim()) return value.trim();
    if (typeof value === "number") return String(value);
  }
  return undefined;
}

function getRoleName(value: unknown): string | undefined {
  if (typeof value === "string" && value.trim()) return value.trim();
  if (isRecord(value)) {
    const name = value.name ?? value.nombre ?? value.code ?? value.codigo ?? value.slug ?? value.display_name;
    if (typeof name === "string" && name.trim()) return name.trim();
  }
  return undefined;
}

/**
 * Normaliza el perfil tanto de `POST /auth/login/` (`{ usuario: {...} }`) como
 * de `GET /auth/me/`, que usan snake_case de Django (`id_usuario`,
 * `nombre_completo`, `rol`).
 */
export function normalizeAuthUser(payload: unknown): AuthUser {
  const profile = isRecord(payload) && isRecord(payload.user) ? payload.user : payload;
  if (!isRecord(profile)) {
    throw new Error("La API de Django devolvió un perfil de usuario inválido.");
  }

  const primaryRole = getRoleName(profile.role ?? profile.rol ?? profile.role_name ?? profile.nombre_rol);
  const groupRoles = Array.isArray(profile.groups)
    ? profile.groups.map(getRoleName).filter((role): role is string => Boolean(role))
    : [];
  const assignedRoles = Array.isArray(profile.roles)
    ? profile.roles.map(getRoleName).filter((role): role is string => Boolean(role))
    : [];
  const roles = [...new Set([primaryRole, ...assignedRoles, ...groupRoles].filter((role): role is string => Boolean(role)))];
  if (roles.length === 0) {
    throw new Error("Tu cuenta inició sesión, pero Django no devolvió ningún rol. Contacta al administrador.");
  }

  const firstName = typeof profile.first_name === "string" ? profile.first_name : "";
  const lastName = typeof profile.last_name === "string" ? profile.last_name : "";
  const fullName = [firstName, lastName].filter(Boolean).join(" ");
  const name = firstText(profile.nombre_completo, profile.nombre, profile.name, profile.full_name, fullName);
  const rut = firstText(profile.rut, profile.username);
  const id = firstText(profile.id_usuario, profile.id, profile.pk, rut);

  if (!rut || !name || !id) {
    throw new Error("La respuesta de perfil debe incluir id, RUT y nombre.");
  }

  return { id, rut, name, roles, rutaDestino: firstText(profile.ruta_destino) };
}

async function responseError(response: Response) {
  let detail = "";
  try {
    const data: unknown = await response.json();
    if (isRecord(data)) {
      const message = data.detail ?? data.non_field_errors ?? data.rut ?? data.username;
      if (typeof message === "string") detail = message;
      else if (Array.isArray(message)) detail = message.join(" ");
    }
  } catch {
    detail = "";
  }

  if (response.status === 401 || response.status === 400) {
    return detail || "RUT o contraseña incorrectos.";
  }
  return detail || `No se pudo iniciar sesión (error ${response.status}).`;
}

/**
 * `POST /api/v1/auth/login/` espera `{ rut, password }` y devuelve
 * `{ access, refresh, usuario }`. El RUT debe venir normalizado (sin puntos),
 * como lo entrega `normalizeRut`.
 */
export async function loginWithRut(rut: string, password: string): Promise<AuthUser> {
  if (!apiBaseUrl) {
    throw new Error("Configura VITE_API_BASE_URL para iniciar sesión con Django.");
  }

  const response = await fetch(`${apiBaseUrl}/auth/login/`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({ rut, password })
  });
  if (!response.ok) {
    throw new Error(await responseError(response));
  }

  const tokens: unknown = await response.json();
  if (!isRecord(tokens) || typeof tokens.access !== "string") {
    throw new Error("La API de Django debe devolver un token JWT de acceso.");
  }

  saveTokens(tokens.access, typeof tokens.refresh === "string" ? tokens.refresh : undefined);
  try {
    // El login ya trae el perfil (`usuario`); evita un round-trip extra a /auth/me/.
    return normalizeAuthUser(isRecord(tokens.usuario) ? tokens.usuario : await api.getCurrentUser());
  } catch (error) {
    clearTokens();
    throw error;
  }
}
