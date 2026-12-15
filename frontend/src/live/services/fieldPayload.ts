import type { FieldReport, SheetPayload } from "../types";

/**
 * `ChecklistInputSerializer.tipo_equipo_frigorifico` tiene `max_length=80`.
 * El backend no modela el checklist de terreno como pregunta/respuesta genérica,
 * así que el checklist de la PWA viaja como un único equipo con sus botoneras.
 */
const CHECKLIST_EQUIPMENT = "Checklist de terreno PWA";

/**
 * `app_terreno.services._evaluar_aprobacion_checklist` marca el checklist como no
 * aprobado solo cuando un valor es literalmente "FALLA". Traducimos las respuestas
 * para que `aprobado_operativo` refleje lo que el técnico respondió y no un falso OK.
 */
const CHECKLIST_VALUE_BY_ANSWER: Record<string, string> = {
  yes: "OK",
  no: "FALLA",
  not_applicable: "NO_APLICA"
};

function composeObservations(report: FieldReport): string {
  return [report.notes, report.inventoryIssue].map((value) => value.trim()).filter(Boolean).join(" | ");
}

/**
 * Traduce el parte local de la PWA al payload exacto de
 * `HojaServicioCreacionSerializer` (`POST /api/v1/field/sheets/`).
 *
 * El backend no tiene `POST /field/reports/`. Las evidencias no viajan aquí: exigen
 * `s3_object_key_uri`, `hash_sha256_integridad` y `peso_kb`, que solo se conocen
 * después de subir el archivo a `POST /field/sheets/<id>/evidence/`.
 */
export function buildSheetPayload(report: FieldReport): SheetPayload {
  const idObra = Number(report.workId);
  if (!Number.isInteger(idObra) || idObra <= 0) {
    throw new Error("El parte no tiene una obra válida asociada.");
  }

  const respuestas = Object.fromEntries(
    (report.checklist ?? []).map((item) => [item.id, CHECKLIST_VALUE_BY_ANSWER[item.answer] ?? "NO_APLICA"])
  );

  const payload: SheetPayload = {
    id_obra: idObra,
    uuid_offline_pwa: report.id,
    fecha_inicio: new Date(new Date(report.savedAt).getTime() - report.hours * 3600000).toISOString(),
    // `DecimalField` acepta string; evita el redondeo binario de un float.
    horas_hombre_registradas: report.hours.toFixed(2),
    // El parte siempre viene de la cola offline de la PWA.
    sincronizado_offline: true,
    observaciones: composeObservations(report),
    consumos: report.consumos ?? [],
    checklists:
      Object.keys(respuestas).length > 0
        ? [{ tipo_equipo_frigorifico: CHECKLIST_EQUIPMENT, respuestas_botones_json: respuestas }]
        : []
  };

  if (report.completed) {
    payload.fecha_termino = report.savedAt;
  }

  return payload;
}
