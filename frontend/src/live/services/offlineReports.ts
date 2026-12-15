import type { AuthUser, FieldCatalogItem, FieldReport, FieldWork } from "../types";
import { apiBaseUrl } from "./apiConfig";

const databaseName = "fyag-field-reports";
const storeName = "pending-reports";
const draftStore = "field-drafts";
const draftKey = (owner: string, workId: string) => JSON.stringify([owner, workId]);

function openDatabase(): Promise<IDBDatabase> {
  if (typeof indexedDB === "undefined") {
    return Promise.reject(new Error("Este navegador no permite guardar partes sin conexión."));
  }

  return new Promise((resolve, reject) => {
    const request = indexedDB.open(databaseName, 2);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(storeName)) db.createObjectStore(storeName, { keyPath: "id" });
      if (!db.objectStoreNames.contains(draftStore)) db.createObjectStore(draftStore);
    };
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close();
      resolve(request.result);
    };
    request.onerror = () => reject(request.error ?? new Error("No se pudo abrir el almacenamiento local."));
  });
}

export async function listPendingReports(owner: string): Promise<FieldReport[]> {
  const database = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(storeName, "readonly");
    const request = transaction.objectStore(storeName).getAll();
    request.onsuccess = () => resolve((request.result as FieldReport[]).filter((row) => row.owner === owner));
    request.onerror = () => reject(request.error ?? new Error("No se pudieron leer los partes pendientes."));
    transaction.oncomplete = () => database.close();
    transaction.onerror = () => {
      database.close();
      reject(transaction.error ?? new Error("No se pudieron leer los partes pendientes."));
    };
  });
}

export async function savePendingReport(report: FieldReport): Promise<void> {
  const database = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = database.transaction([storeName, draftStore], "readwrite");
    transaction.objectStore(storeName).put(report);
    transaction.objectStore(draftStore).delete(draftKey(report.owner, report.workId));
    transaction.oncomplete = () => {
      database.close();
      resolve();
    };
    transaction.onerror = () => {
      database.close();
      reject(transaction.error ?? new Error("No se pudo guardar el parte en este dispositivo."));
    };
    transaction.onabort = () => {
      database.close();
      reject(transaction.error ?? new Error("Se canceló el guardado del parte."));
    };
  });
}

export async function removePendingReport(id: string): Promise<void> {
  const database = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(storeName, "readwrite");
    transaction.objectStore(storeName).delete(id);
    transaction.oncomplete = () => {
      database.close();
      resolve();
    };
    transaction.onerror = () => {
      database.close();
      reject(transaction.error ?? new Error("No se pudo actualizar la cola de sincronización."));
    };
    transaction.onabort = () => {
      database.close();
      reject(transaction.error ?? new Error("Se canceló la actualización de la cola."));
    };
  });
}


const profileKey = "fyag.offline.profile";
const apiNamespace = apiBaseUrl ? new URL(apiBaseUrl, window.location.href).href : "demo";

export function fieldOwner(userId: string) {
  return `${apiNamespace}:${userId}`;
}

export function saveFieldProfile(user: AuthUser) {
  sessionStorage.setItem(profileKey, JSON.stringify({ apiNamespace, user }));
}

export function readFieldProfile(): AuthUser | null {
  try {
    const cached = JSON.parse(sessionStorage.getItem(profileKey) ?? "null");
    return cached?.apiNamespace === apiNamespace ? cached.user : null;
  } catch {
    return null;
  }
}

export type FieldCache = { works: FieldWork[]; catalog: FieldCatalogItem[] };

export function readFieldCache(owner: string): FieldCache {
  try {
    return JSON.parse(sessionStorage.getItem(`fyag.offline.data.${owner}`) ?? "null") ?? { works: [], catalog: [] };
  } catch {
    return { works: [], catalog: [] };
  }
}

export function saveFieldCache(owner: string, data: FieldCache) {
  sessionStorage.setItem(`fyag.offline.data.${owner}`, JSON.stringify(data));
}

async function draftTransaction<T>(mode: IDBTransactionMode, run: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(draftStore, mode);
    const request = run(transaction.objectStore(draftStore));
    transaction.oncomplete = () => { db.close(); resolve(request.result); };
    transaction.onabort = () => { db.close(); reject(transaction.error ?? new Error("No se pudo guardar el avance.")); };
  });
}

export const readFieldDraft = <T>(owner: string, workId: string) =>
  draftTransaction<T | undefined>("readonly", store => store.get(draftKey(owner, workId)));
export const saveFieldDraft = <T>(owner: string, workId: string, draft: T) =>
  draftTransaction("readwrite", store => store.put(draft, draftKey(owner, workId)));
