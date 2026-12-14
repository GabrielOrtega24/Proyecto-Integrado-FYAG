import { apiBaseUrl } from "./apiConfig";

const accessKey = "fyag.access";
const refreshKey = "fyag.refresh";

let presentationAccess: string | null = null;

export function getPrimaryAccessToken() {
  return sessionStorage.getItem(accessKey);
}

export function setPresentationAccess(access: string | null) {
  presentationAccess = access;
  sessionStorage.removeItem("fyag.offline.profile");
}

export function getAccessToken() {
  return presentationAccess ?? getPrimaryAccessToken();
}

export function getRefreshToken() {
  return presentationAccess ? null : sessionStorage.getItem(refreshKey);
}

export function saveTokens(access: string, refresh?: string) {
  sessionStorage.setItem(accessKey, access);
  if (refresh) sessionStorage.setItem(refreshKey, refresh);
}

export function clearTokens() {
  setPresentationAccess(null);
  sessionStorage.removeItem(accessKey);
  sessionStorage.removeItem(refreshKey);
}

export async function closeSession() {
  const access = getAccessToken();
  const refresh = getRefreshToken();
  clearTokens();
  if (apiBaseUrl && access && refresh && navigator.onLine) {
    await fetch(`${apiBaseUrl}/auth/logout/`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${access}` },
      body: JSON.stringify({ refresh })
    });
  }
}

let refreshInProgress: Promise<boolean> | undefined;

export function refreshAccessToken(): Promise<boolean> {
  if (!refreshInProgress) {
    refreshInProgress = renewToken().finally(() => { refreshInProgress = undefined; });
  }
  return refreshInProgress;
}

async function renewToken() {
  const refresh = getRefreshToken();
  if (!refresh || !apiBaseUrl) return false;

  // `TokenRefreshView` está montado en /auth/refresh/ (no en /auth/token/refresh/).
  const response = await fetch(`${apiBaseUrl}/auth/refresh/`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({ refresh })
  });
  if (refresh !== getRefreshToken()) return false;
  if (!response.ok) {
    if (response.status === 400 || response.status === 401 || response.status === 403) clearTokens();
    return false;
  }

  const tokens: unknown = await response.json();
  if (!tokens || typeof tokens !== "object" || !("access" in tokens) || typeof tokens.access !== "string") {
    clearTokens();
    throw new Error("La API devolvió un token de renovación inválido.");
  }
  const rotatedRefresh = "refresh" in tokens && typeof tokens.refresh === "string" ? tokens.refresh : refresh;
  if (refresh !== getRefreshToken()) return false;
  saveTokens(tokens.access, rotatedRefresh);
  return true;
}
