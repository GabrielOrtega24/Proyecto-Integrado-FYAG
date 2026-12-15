import { useEffect, useRef, useState, type PointerEvent, type RefObject } from "react";
import { api, isDemoMode, toWebpUnderLimit } from "./services/api";
import { listPendingReports, readFieldDraft, removePendingReport, saveFieldDraft, savePendingReport } from "./services/offlineReports";
import { formatRut, isValidRut, normalizeRut } from "./utils/rut";
import type { ChecklistAnswer, ChecklistChoice, CustomerAcceptance, FieldCatalogItem, FieldConsumption, FieldReport, FieldWork } from "./types";

const checklistQuestions: { id: string; question: string; detail: string; choices: ChecklistChoice[] }[] = [
  { id: "work_completed", question: "¿Terminaste el trabajo solicitado?", detail: "Responde no si queda algo pendiente.", choices: ["yes", "no"] },
  { id: "equipment_checked", question: "¿Revisaste el equipo?", detail: "Estado general y condiciones de funcionamiento.", choices: ["yes", "no", "not_applicable"] },
  { id: "operation_tested", question: "¿Probaste el equipo al terminar?", detail: "Si no fue posible, marca No aplica.", choices: ["yes", "no", "not_applicable"] },
  { id: "area_safe", question: "¿Dejaste el área limpia y segura?", detail: "Retira herramientas y materiales sobrantes.", choices: ["yes", "no"] },
  { id: "customer_informed", question: "¿Explicaste el resultado al cliente?", detail: "Indica lo realizado y cualquier pendiente.", choices: ["yes", "no"] }
];

const choiceLabels: Record<ChecklistChoice, string> = {
  yes: "Sí",
  no: "No",
  not_applicable: "No aplica"
};

const inventoryIssueOptions = ["Sin incidencia", "Falta material", "Diferencia de stock", "Requiere revisión"];

function isValidHours(value: string) {
  const hours = Number(value);
  return Number.isFinite(hours) && hours >= 0.25 && hours <= 24;
}

function EvidencePreview({ file }: { file: File }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    const preview = URL.createObjectURL(file);
    setUrl(preview);
    return () => URL.revokeObjectURL(preview);
  }, [file]);

  return url && <a href={url} target="_blank" rel="noreferrer" title={file.name}>
    <img src={url} alt={file.name} width={100} height={75} style={{ objectFit: "cover", borderRadius: 6 }} />
  </a>;
}

export default function FieldPage({ works, catalog, owner }: {
  works: FieldWork[]; catalog: FieldCatalogItem[]; owner: string;
}) {
  const [finalizedWorkIds, setFinalizedWorkIds] = useState<Set<string>>(() => new Set());
  // Solo las obras en proceso admiten parte de terreno; el resto está cerrado.
  const activeWorks = works.filter(
    (work) => work.status === "En proceso" && !finalizedWorkIds.has(work.id)
  );
  const [selectedWorkId, setSelectedWorkId] = useState("");
  const [queue, setQueue] = useState<FieldReport[]>([]);
  const [online, setOnline] = useState(navigator.onLine);
  const [saving, setSaving] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [queueReady, setQueueReady] = useState(false);
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [hasDraft, setHasDraft] = useState(false);
  const draftBusy = useRef(false);
  const [answers, setAnswers] = useState<Record<string, ChecklistChoice>>({});
  const [hours, setHours] = useState("");
  const [evidence, setEvidence] = useState<File[]>([]);
  const [consumos, setConsumos] = useState<FieldConsumption[]>([]);
  const [material, setMaterial] = useState("");
  const [cantidad, setCantidad] = useState("");
  const [lastReceipt, setLastReceipt] = useState<number | null>(null);
  const [inventoryIssue, setInventoryIssue] = useState("Sin incidencia");
  const [inventoryDetails, setInventoryDetails] = useState("");
  const [observations, setObservations] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerRut, setCustomerRut] = useState("");
  const [customerConfirmed, setCustomerConfirmed] = useState(false);
  const [hasSignature, setHasSignature] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const queueRef = useRef<FieldReport[]>([]);
  const syncingRef = useRef(false);
  const signatureCanvasRef = useRef<HTMLCanvasElement>(null);
  const selectedWork = activeWorks.find((work) => work.id === selectedWorkId) ?? activeWorks[0];
  const allAnswered = checklistQuestions.every(({ id }) => answers[id] !== undefined);
  const workCompleted = answers.work_completed === "yes";
  const hasNegativeAnswer = Object.values(answers).includes("no");
  const checklistAnswers: ChecklistAnswer[] = checklistQuestions
    .filter(({ id }) => answers[id] !== undefined)
    .map(({ id, question }) => ({ id, question, answer: answers[id]! }));

  queueRef.current = queue;

  async function syncReports(reports = queueRef.current) {
    if (isDemoMode || !navigator.onLine || syncingRef.current || reports.length === 0) {
      return;
    }

    syncingRef.current = true;
    setSyncing(true);
    setError("");
    let sent = 0;
    let discrepancies = 0;
    const skippedEvidence: string[] = [];
    const failures: string[] = [];
    try {
      for (const report of reports) {
        try {
          const result = await api.submitFieldReport(report);
          skippedEvidence.push(...result.skippedEvidence);
          discrepancies += result.discrepancies;
          if (report.completed && report.customerAcceptance) setLastReceipt(result.id);
          await removePendingReport(report.id);
          queueRef.current = queueRef.current.filter((item) => item.id !== report.id);
          setQueue(queueRef.current);
          sent += 1;
        } catch (reason) {
          // Un parte que el backend rechaza de forma permanente (obra ya finalizada,
          // obra reasignada, UUID reutilizado) no puede bloquear al resto de la cola.
          failures.push(`${report.workCode}: ${reason instanceof Error ? reason.message : "error desconocido"}`);
        }
      }
      if (sent > 0) {
        const skippedNote =
          skippedEvidence.length > 0
            ? ` ${skippedEvidence.length} ${skippedEvidence.length === 1 ? "foto no se envió" : "fotos no se enviaron"}: no se pudieron comprimir bajo 300 KB.`
            : "";
        const discrepancyNote = discrepancies > 0 ? ` Discrepancias de stock enviadas a Bodega: ${discrepancies}.` : "";
        setNotice(`${sent} ${sent === 1 ? "parte sincronizado" : "partes sincronizados"}.${discrepancyNote}${skippedNote}`);
      }
      if (failures.length > 0) {
        setError(
          `${failures.length} ${failures.length === 1 ? "parte quedó" : "partes quedaron"} pendiente${failures.length === 1 ? "" : "s"} — ${failures.join(" · ")}`
        );
      }
    } finally {
      syncingRef.current = false;
      setSyncing(false);
    }
  }

  useEffect(() => {
    let disposed = false;
    const updateConnection = () => setOnline(navigator.onLine);
    const handleOnline = () => {
      updateConnection();
      void syncReports();
    };
    const handleOffline = () => {
      updateConnection();
      setNotice("Sin conexión. Tus partes quedarán guardados en este dispositivo.");
    };

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    void listPendingReports(owner).then((reports) => {
      if (!disposed) {
        queueRef.current = reports;
        setQueue(reports);
        setFinalizedWorkIds(current => new Set([...current, ...reports.filter(report => report.completed).map(report => report.workId)]));
        setQueueReady(true);
        if (navigator.onLine) void syncReports(reports);
      }
    }).catch((reason: unknown) => {
      if (!disposed) {
        setError(reason instanceof Error ? reason.message : "No se pudo abrir el almacenamiento local.");
        setQueueReady(true);
      }
    });

    return () => {
      disposed = true;
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [owner]);

  function addMaterial() {
    const item = catalog.find(({ id_articulo }) => String(id_articulo) === material);
    const amount = Number(cantidad);
    if (!item || !/^\d{1,10}(?:\.\d{1,2})?$/.test(cantidad) || amount <= 0) {
      setError("Selecciona un material y una cantidad mayor a cero con hasta dos decimales.");
      return;
    }
    setError("");
    setConsumos((previous) => [
      ...previous.filter((row) => row.id_articulo !== item.id_articulo),
      { id_articulo: item.id_articulo, cantidad_utilizada: cantidad }
    ]);
    setMaterial("");
    setCantidad("");
  }

  function validateChecklist() {
    if (!selectedWork) {
      setError("Asigna una obra antes de registrar un parte.");
      return false;
    }
    if (!allAnswered) {
      setError("Responde todas las preguntas del checklist para continuar.");
      return false;
    }
    if (material || cantidad) {
      setError("Agrega el consumo que estás ingresando o limpia los campos antes de guardar.");
      return false;
    }
    if (!isValidHours(hours)) {
      setError("Ingresa las horas trabajadas (desde 0,25 hasta 24).");
      return false;
    }
    return true;
  }

  type Draft = { answers: Record<string, ChecklistChoice>; hours: string; evidence: File[];
    consumos: FieldConsumption[]; material: string; cantidad: string; inventoryIssue: string;
    inventoryDetails: string; observations: string; };
  const workId = selectedWork?.id;
  useEffect(() => {
    let current = true;
    setHasDraft(false);
    if (workId) void readFieldDraft<Draft>(owner,workId).then(draft => { if (current) setHasDraft(Boolean(draft)); })
      .catch(error => { if (current) setError(error.message); });
    return () => {current=false;};
  },[owner,workId]);

  async function saveDraft() {
    if (!workId || draftBusy.current) return;
    draftBusy.current=true; setSaving(true); setError(""); setNotice("");
    try {
      await saveFieldDraft<Draft>(owner,workId,{answers,hours,evidence,consumos,material,cantidad,inventoryIssue,inventoryDetails,observations});
      setHasDraft(true); setNotice("Avance guardado en este dispositivo. Puedes retomarlo en esta obra.");
    } catch(error) {setError(error instanceof Error?error.message:"No se pudo guardar el avance.");}
    finally {draftBusy.current=false;setSaving(false);}
  }
  async function resumeDraft() {
    if (!workId || draftBusy.current) return;
    draftBusy.current=true;setSaving(true);setError("");
    try {
      const draft=await readFieldDraft<Draft>(owner,workId);
      if (!draft) {setHasDraft(false);return;}
      setAnswers(draft.answers);setHours(draft.hours);setEvidence(draft.evidence);setConsumos(draft.consumos);
      setMaterial(draft.material);setCantidad(draft.cantidad);setInventoryIssue(draft.inventoryIssue);
      setInventoryDetails(draft.inventoryDetails);setObservations(draft.observations);setStep(1);
      setNotice("Avance recuperado.");
    } catch(error) {setError(error instanceof Error?error.message:"No se pudo recuperar el avance.");}
    finally {draftBusy.current=false;setSaving(false);}
  }

  function continueToHandover() {
    setError("");
    setNotice("");
    if (!validateChecklist()) return;
    if (!workCompleted || hasNegativeAnswer) {
      setError("El checklist tiene respuestas pendientes. Corrige lo necesario antes de iniciar la entrega final o guarda el avance sin finalizar.");
      return;
    }
    setStep(2);
  }

  async function saveReport(completed: boolean) {
    setError("");
    setNotice("");
    if (!validateChecklist()) return;
    if (completed && !workCompleted) {
      setError("No se puede finalizar: el checklist indica que el trabajo está pendiente.");
      return;
    }
    if (completed && hasNegativeAnswer) {
      setError("No se puede finalizar con respuestas No en el checklist. Corrige las tareas pendientes o guarda el avance sin finalizar.");
      return;
    }

    let customerAcceptance: CustomerAcceptance | undefined;
    if (saving) return;
    if (completed) {
      if (customerName.trim().length < 2) {
        setError("Ingresa el nombre del cliente para la entrega.");
        return;
      }
      if (!isValidRut(customerRut)) {
        setError("Ingresa un RUT válido del cliente, por ejemplo 12.345.678-5.");
        return;
      }
      if (!customerConfirmed) {
        setError("El cliente debe confirmar la recepción antes de firmar.");
        return;
      }
      if (!hasSignature) {
        setError("Solicita la firma del cliente en el recuadro.");
        return;
      }
      const signatureCanvas = signatureCanvasRef.current;
      if (!signatureCanvas) {
        setError("No se pudo leer la firma. Intenta firmar nuevamente.");
        return;
      }
      try {
        const signature = await canvasToBlob(signatureCanvas);
        customerAcceptance = {
          name: customerName.trim(),
          rut: normalizeRut(customerRut),
          signedAt: new Date().toISOString(),
          signature
        };
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "No se pudo guardar la firma.");
        return;
      }
    }

    if (!selectedWork) return;
    setSaving(true);
    try {
      const images: FieldReport["evidence"] = [];
      for (const file of evidence) {
        const blob = await toWebpUnderLimit(file);
        if (!blob) {
          throw new Error(`No se pudo preparar la foto ${file.name}. Selecciona otra foto para guardar el parte.`);
        }
        images.push({ name: file.name, type: blob.type, blob });
      }
      const details = inventoryDetails.trim();
      const report: FieldReport = {
        id: crypto.randomUUID(),
        owner,
        workId: selectedWork.id,
        workCode: selectedWork.code,
        workName: selectedWork.name,
        notes: observations.trim(),
        hours: Number(hours),
        inventoryIssue: [inventoryIssue === "Sin incidencia" ? "" : inventoryIssue, details].filter(Boolean).join(": "),
        savedAt: new Date().toISOString(),
        evidence: images,
        consumos,
        checklist: checklistAnswers,
        completed,
        customerAcceptance
      };
      await savePendingReport(report);
      setHasDraft(false);
      queueRef.current = [report, ...queueRef.current];
      setQueue(queueRef.current);
      if (completed) {
        setFinalizedWorkIds((current) => new Set(current).add(report.workId));
      }
      setNotice(completed ? "Entrega firmada y guardada en este dispositivo." : "Avance guardado sin finalizar el trabajo.");
      setStep(1);
      setAnswers({});
      setHours("");
      setEvidence([]);
      setConsumos([]);
      setMaterial("");
      setCantidad("");
      setInventoryIssue("Sin incidencia");
      setInventoryDetails("");
      setObservations("");
      setCustomerName("");
      setCustomerRut("");
      setCustomerConfirmed(false);
      setHasSignature(false);
      if (navigator.onLine && !isDemoMode) void syncReports([report]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo guardar el parte en este dispositivo.");
    } finally {
      setSaving(false);
    }
  }

  function updateAnswer(id: string, answer: ChecklistChoice) {
    setAnswers((current) => ({ ...current, [id]: answer }));
    setError("");
  }

  return (
    <div className="field-page">
      <header className="field-heading">
        <div><div className="eyebrow">MODO TÉCNICO · SIN COSTOS NI PRECIOS</div><h1>Trabajo en terreno</h1><p>Responde con toques rápidos y registra la entrega del trabajo.</p></div>
        <div className={`field-connect ${online ? "online" : "offline"}`}><i />{online ? "Con conexión" : "Sin conexión"}</div>
      </header>

      <section className="field-work-card">
        <div className="field-work-top"><span className="field-mark">FY</span><div><span>OBRA ASIGNADA</span><strong>{selectedWork ? selectedWork.code : "Sin obras asignadas"}</strong></div><span className={`status-pill ${selectedWork ? "status-active" : "status-planned"}`}>{selectedWork ? selectedWork.status : "Pendiente"}</span></div>
        {selectedWork ? <>
          <h2>{selectedWork.name}</h2><p>{selectedWork.client}</p>
          <div className="field-work-bottom"><div><span>Responsable</span><strong>{selectedWork.assignedTo}</strong></div></div>
          {activeWorks.length > 1 && <label className="work-picker">Cambiar obra<select disabled={saving} value={selectedWork.id} onChange={(event) => { setSelectedWorkId(event.target.value); setStep(1); setAnswers({}); setHours(""); setEvidence([]); setConsumos([]); setMaterial(""); setCantidad(""); setInventoryIssue("Sin incidencia"); setInventoryDetails(""); setObservations(""); setCustomerName(""); setCustomerRut(""); setCustomerConfirmed(false); setHasSignature(false); setError(""); }}>{activeWorks.map((work) => <option value={work.id} key={work.id}>{work.code} · {work.name}</option>)}</select></label>}
        </> : <p className="empty-note">Cuando te asignen una obra activa, podrás registrar el trabajo desde aquí.</p>}
      </section>

      <div className="field-stepper" aria-label="Pasos para completar el trabajo">
        <div className={`field-step-indicator ${step === 1 ? "current" : "done"}`}><span>{step === 1 ? "1" : "✓"}</span><div><strong>Checklist</strong><small>Revisión del trabajo</small></div></div>
        <div className="field-step-line" />
        <div className={`field-step-indicator ${step === 2 ? "current" : step === 3 ? "done" : ""}`}><span>2</span><div><strong>Revisión</strong><small>Materiales y fotos</small></div></div>
        <div className="field-step-line" />
        <div className={`field-step-indicator ${step === 3 ? "current" : ""}`}><span>3</span><div><strong>Entrega</strong><small>Firma del cliente</small></div></div>
      </div>

      {step === 1 && <section className="field-step panel">
        <div className="field-step-title"><div><span className="field-step-kicker">PASO 1 DE 3</span><h2>Checklist de trabajo</h2><p>Toca una respuesta. Los botones grandes son más fáciles de usar con guantes.</p></div><span className="field-answer-count">{Object.keys(answers).length}/{checklistQuestions.length}</span></div>
        <div className="field-checklist">
          {checklistQuestions.map((item, index) => (
            <fieldset className="field-question" key={item.id}>
              <legend className="field-question-title"><span>{index + 1}</span><span>{item.question}<small>{item.detail}</small></span></legend>
              <div className={`field-answer-options ${item.choices.length === 2 ? "two-choices" : ""}`}>
                {item.choices.map((choice) => <button
                  type="button"
                  key={choice}
                  className={`field-answer ${answers[item.id] === choice ? `selected ${choice}` : ""}`}
                  aria-pressed={answers[item.id] === choice}
                  onClick={() => updateAnswer(item.id, choice)}
                >{choiceLabels[choice]}</button>)}
              </div>
            </fieldset>
          ))}
        </div>

        <div className="field-entry-grid">
          <label className="field-input-label">Horas trabajadas<input type="number" min="0.25" max="24" step="0.25" inputMode="decimal" value={hours} onChange={(event) => setHours(event.target.value)} placeholder="Ej. 4" /><small>Desde 0,25 hasta 24 horas</small></label>
          <label className="field-input-label">Fotos de respaldo<input type="file" accept="image/*" capture="environment" multiple onChange={(event) => setEvidence(Array.from(event.target.files ?? []))} /><small>{evidence.length ? `${evidence.length} ${evidence.length === 1 ? "foto seleccionada" : "fotos seleccionadas"}` : "Opcional · puedes agregar varias"}</small></label>
        </div>

        <div className="field-quick-section">
          <h3>Consumo de materiales</h3>
          <div className="field-entry-grid">
            <label className="field-input-label">Material utilizado<select value={material} onChange={(event) => setMaterial(event.target.value)}><option value="">Selecciona material</option>{catalog.map((item) => <option key={item.id_articulo} value={item.id_articulo}>{item.codigo_sku} · {item.nombre}</option>)}</select></label>
            <label className="field-input-label">Cantidad utilizada<input type="number" min="0.01" step="0.01" inputMode="decimal" value={cantidad} onChange={(event) => setCantidad(event.target.value)} /></label>
          </div>
          <button type="button" className="button button-outline" onClick={addMaterial} disabled={!catalog.length}>Agregar consumo</button>
          {!catalog.length && !isDemoMode && <p className="field-form-hint">Conéctate para cargar el catálogo técnico.</p>}
          {consumos.map((row) => <div className="queued-report" key={row.id_articulo}>
            <div><strong>{catalog.find((item) => item.id_articulo === row.id_articulo)?.nombre ?? row.id_articulo}</strong><span>{row.cantidad_utilizada} unidades registradas</span></div>
            <button type="button" className="button button-outline" onClick={() => setConsumos((current) => current.filter((item) => item.id_articulo !== row.id_articulo))}>Quitar consumo</button>
          </div>)}
        </div>

        <div className="field-quick-section">
          <span className="field-input-label">Incidencia de materiales</span>
          <div className="field-quick-options">{inventoryIssueOptions.map((option) => <button key={option} type="button" className={`field-quick-chip ${inventoryIssue === option ? "selected" : ""}`} aria-pressed={inventoryIssue === option} onClick={() => setInventoryIssue(option)}>{option}</button>)}</div>
          {inventoryIssue !== "Sin incidencia" && <label className="field-input-label field-details-label">Detalle opcional<input value={inventoryDetails} onChange={(event) => setInventoryDetails(event.target.value)} placeholder="Ej. filtro de 1/2”" /></label>}
        </div>
        <label className="field-input-label">Observación adicional (opcional)<textarea rows={2} value={observations} onChange={(event) => setObservations(event.target.value)} placeholder="Agrega solo lo necesario..." /></label>
        <p className="field-form-hint">El servidor comprueba las existencias al sincronizar. Si falta stock, deja registrada una discrepancia para Bodega. Agrega solo los materiales utilizados en este parte.</p>

        {error && <div className="field-error" role="alert">{error}</div>}
        {notice && <div className="field-notice" role="status">{notice}</div>}
        {selectedWork && <div className="flex gap-2 flex-wrap"><button type="button" className="button button-outline" disabled={saving} onClick={()=>void saveDraft()}>Guardar avance</button>{hasDraft&&<button type="button" className="button button-outline" disabled={saving} onClick={()=>void resumeDraft()}>Retomar avance</button>}</div>}
        {allAnswered && hasNegativeAnswer && <div className="field-incomplete" role="status"><strong>{workCompleted ? "Hay tareas que requieren seguimiento." : "El trabajo todavía no está completo."}</strong><span>Guarda el avance para retomarlo después. La entrega con firma se habilita cuando todas las tareas queden resueltas.</span><button type="button" className="button button-outline" disabled={!selectedWork || saving || !queueReady} onClick={() => void saveReport(false)}>{saving ? "Guardando..." : "Enviar parte parcial"}</button></div>}
        {workCompleted && !hasNegativeAnswer && <button type="button" className="field-primary-action" disabled={!selectedWork || saving || !queueReady} onClick={continueToHandover}>Revisar parte antes de firmar <span>→</span></button>}
      </section>}

      {step === 2 && <section className="field-step panel">
  <div className="field-step-title"><div><span className="field-step-kicker">PASO 2 DE 3</span><h2>Revisar antes de firmar</h2></div></div>
  <p><strong>Obra:</strong> {selectedWork?.code} | {selectedWork?.name}</p>
  <p><strong>Cliente:</strong> {selectedWork?.client}</p>
  <p><strong>Horas:</strong> {hours}</p>
  <p><strong>Materiales:</strong> {consumos.length ? consumos.map(item=>{const record=catalog.find(a=>a.id_articulo===item.id_articulo);return [record?.nombre??item.id_articulo,item.cantidad_utilizada].join(" × ");}).join(", ") : "Sin consumos"}</p>
  <p><strong>Fotos:</strong> {evidence.length ? evidence.length : "Sin fotos"}</p>
  {evidence.length > 0 && <div className="flex gap-2 flex-wrap">{evidence.map((file, index) => <EvidencePreview key={index} file={file} />)}</div>}
  <p><strong>Observaciones:</strong> {observations.trim()||"Sin observaciones"}</p>
  <div className="flex gap-2 flex-wrap"><button type="button" className="button button-outline" onClick={()=>setStep(1)}>Corregir</button>
  <button type="button" className="button button-primary" onClick={()=>setStep(3)}>Confirmar revisión e ir a firma</button></div>
</section>}
{step === 3 && <section className="field-step panel">
        <div className="field-step-title"><div><span className="field-step-kicker">PASO 3 DE 3</span><h2>Entrega al cliente</h2><p>El cliente revisa los datos y firma en la pantalla.</p></div><span className="field-handover-mark">✓ Trabajo listo</span></div>
        <div className="field-handover-summary"><strong>{selectedWork?.code} · {selectedWork?.name}</strong><span>{selectedWork?.client} · Checklist completado</span></div>
        <div className="field-customer-fields">
          <label className="field-input-label">Nombre del cliente<input autoComplete="name" value={customerName} onChange={(event) => setCustomerName(event.target.value)} placeholder="Nombre y apellido" /></label>
          <label className="field-input-label">RUT del cliente<input inputMode="text" autoComplete="off" value={customerRut} onChange={(event) => setCustomerRut(formatRut(event.target.value))} placeholder="12.345.678-5" /></label>
        </div>
        <div className="field-signature-heading"><div><strong>Firma de conformidad de recepción</strong><span>Firma con el dedo dentro del recuadro.</span></div><span className={hasSignature ? "signature-state signed" : "signature-state"}>{hasSignature ? "Firma capturada" : "Firma pendiente"}</span></div>
        <SignaturePad canvasRef={signatureCanvasRef} onChange={setHasSignature} signed={hasSignature} />
        <label className="field-customer-confirm"><input type="checkbox" checked={customerConfirmed} onChange={(event) => setCustomerConfirmed(event.target.checked)} /><span>El cliente confirma que recibió la explicación del trabajo realizado.</span></label>
        <p className="field-form-hint">La firma, el RUT y la fecha se adjuntan al parte y se envían al backend junto con el checklist.</p>
        {error && <div className="field-error" role="alert">{error}</div>}
        {notice && <div className="field-notice" role="status">{notice}</div>}
        <div className="field-handover-actions"><button type="button" className="button button-outline field-back-button" disabled={saving} onClick={() => { setError(""); setHasSignature(false); setCustomerConfirmed(false); setStep(2); }}>← Volver a la revisión</button><button type="button" className="field-primary-action" disabled={!selectedWork || saving || !queueReady} onClick={() => void saveReport(true)}>{saving ? "Guardando entrega..." : "Finalizar trabajo y guardar firma"}<span>{saving ? "" : "✓"}</span></button></div>
      </section>}

      <section className="field-queue panel">
        {lastReceipt !== null && online && <button className="button button-outline" type="button" onClick={() => {
          void api.downloadFieldReceipt(lastReceipt).catch((reason: Error) => setError(reason.message));
        }}>Descargar último comprobante PDF</button>}
        <div className="field-queue-heading"><div><h2>Sincronización pendiente</h2><p>{queue.length === 0 ? "No hay partes en espera." : `${queue.length} ${queue.length === 1 ? "parte guardado" : "partes guardados"} en este dispositivo`}</p></div><button className="button button-outline" onClick={() => void syncReports()} disabled={isDemoMode || !online || syncing || queue.length === 0}>{syncing ? "Sincronizando..." : "Sincronizar"}</button></div>
        {isDemoMode && queue.length > 0 && <p className="field-demo-note">Modo demostración: los partes de esta sesión se guardan en el dispositivo.</p>}
        {queue.map((report) => <div className="queued-report" key={report.id}><span className="queue-dot" /><div><strong>{report.workCode} · {report.workName}</strong><span>{new Date(report.savedAt).toLocaleString("es-CL")} · {report.hours} h{report.evidence.length > 0 ? ` · ${report.evidence.length} fotos` : ""}{report.completed ? " · entrega firmada" : " · avance"}</span></div><span className="queue-pending">Pendiente</span></div>)}
      </section>
    </div>
  );
}

function SignaturePad({ canvasRef, onChange, signed }: { canvasRef: RefObject<HTMLCanvasElement>; onChange: (signed: boolean) => void; signed: boolean }) {
  const drawing = useRef(false);

  function getPoint(event: PointerEvent<HTMLCanvasElement>) {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const bounds = canvas.getBoundingClientRect();
    return {
      x: (event.clientX - bounds.left) * canvas.width / bounds.width,
      y: (event.clientY - bounds.top) * canvas.height / bounds.height
    };
  }

  function startDrawing(event: PointerEvent<HTMLCanvasElement>) {
    event.preventDefault();
    const canvas = canvasRef.current;
    const point = getPoint(event);
    const context = canvas?.getContext("2d");
    if (!canvas || !point || !context) return;
    canvas.setPointerCapture(event.pointerId);
    drawing.current = true;
    context.beginPath();
    context.moveTo(point.x, point.y);
  }

  function draw(event: PointerEvent<HTMLCanvasElement>) {
    if (!drawing.current) return;
    event.preventDefault();
    const canvas = canvasRef.current;
    const point = getPoint(event);
    const context = canvas?.getContext("2d");
    if (!point || !context) return;
    context.lineWidth = 7;
    context.lineCap = "round";
    context.lineJoin = "round";
    context.strokeStyle = "#183253";
    context.lineTo(point.x, point.y);
    context.stroke();
    onChange(true);
  }

  function finishDrawing() {
    drawing.current = false;
  }

  function clearSignature() {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (canvas && context) context.clearRect(0, 0, canvas.width, canvas.height);
    onChange(false);
  }

  return <div className={`signature-pad ${signed ? "has-signature" : ""}`}>
    <canvas
      ref={canvasRef}
      width={1200}
      height={420}
      aria-label="Área para dibujar la firma del cliente"
      onPointerDown={startDrawing}
      onPointerMove={draw}
      onPointerUp={finishDrawing}
      onPointerCancel={finishDrawing}
      onLostPointerCapture={finishDrawing}
    />
    <span className="signature-placeholder">Firma aquí</span>
    <div className="signature-baseline" />
    <button className="signature-clear" type="button" onClick={clearSignature}>Borrar firma</button>
  </div>;
}

function canvasToBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("No se pudo procesar la firma del cliente."));
    }, "image/png");
  });
}
