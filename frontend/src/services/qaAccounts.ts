/**
 * Accesos rápidos de QA para la pantalla de login (revisión y demostración).
 *
 * El panel se renderiza únicamente cuando `VITE_QA_QUICK_LOGIN === "true"`,
 * así que en un despliegue normal no existe. La contraseña **nunca** se escribe
 * en el código: llega por `VITE_QA_PASSWORD` desde `frontend/.env.local`, que
 * está ignorado por git. Los RUT corresponden al seed (`database/02_seed_data.sql`)
 * y no son secretos.
 */
export interface QaAccount {
  rut: string;
  name: string;
  role: string;
}

export const qaQuickLoginEnabled = import.meta.env.VITE_QA_QUICK_LOGIN === "true";

export const qaPassword = (import.meta.env.VITE_QA_PASSWORD ?? "").trim();

export const qaAccounts: QaAccount[] = [
  { rut: "11111111-1", name: "Carlos Mendoza", role: "Admin General" },
  { rut: "12345678-5", name: "Patricia Soto", role: "Finanzas" },
  { rut: "13456789-9", name: "Camila Rojas", role: "Admin Bodega" },
  { rut: "14567890-0", name: "Rodrigo Paredes", role: "Supervisor Obras" },
  { rut: "15678901-1", name: "Jorge Muñoz", role: "Técnico Terreno" },
  { rut: "16789012-1", name: "Elena Fuentes", role: "Perfil Consulta" }
];
