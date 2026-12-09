export const isDemoMode = import.meta.env.VITE_DEMO_MODE === "true";

export const apiBaseUrl = isDemoMode
  ? ""
  : (import.meta.env.VITE_API_BASE_URL?.trim() || "/api/v1").replace(/\/+$/, "");
