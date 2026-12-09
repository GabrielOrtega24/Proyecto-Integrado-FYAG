import { useEffect, useState, type FormEvent } from "react";
import { api } from "../services/api";
import type {
  CreditNote, InventoryItem, NewCreditNote, NewPurchase, PurchaseDocument,
  PurchaseType, ReturnableLine, SelectOption
} from "../types";

const documentLabels: Record<PurchaseType, string> = {
  FACTURA: "Facturas",
  BOLETA: "Boletas",
  GUIA_DESPACHO: "Guías de despacho"
};
const money = new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 2 });
const today = () => new Intl.DateTimeFormat("sv-SE").format(new Date());
type Tab = PurchaseType | "NOTA_CREDITO";

function PurchaseForm({
  type, items, suppliers, guides, onSubmit, busy
}: {
  type: PurchaseType; items: InventoryItem[]; suppliers: SelectOption[];
  guides: PurchaseDocument[]; onSubmit: (purchase: NewPurchase) => void; busy: boolean;
}) {
  const [lines, setLines] = useState([0]);
  const [nextLine, setNextLine] = useState(1);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (field: string) => String(form.get(field) ?? "").trim();
    const idsGuias = form.getAll("ids_guias").map(Number);
    const purchase: NewPurchase = {
      tipo_doc: type,
      id_proveedor: Number(form.get("id_proveedor")),
      folio_documento: text("folio_documento"),
      fecha_emision: text("fecha_emision"),
      fecha_vencimiento: text("fecha_vencimiento") || undefined,
      descuento_general_pct: text("descuento_general_pct") || undefined,
      desc_pronto_pago_pct: text("desc_pronto_pago_pct") || undefined,
      ids_guias: idsGuias.length ? idsGuias : undefined,
      lineas: lines.map((id) => ({
        id_articulo: Number(form.get(`articulo-${id}`)),
        cantidad: text(`cantidad-${id}`),
        precio_unitario_lista: text(`precio-${id}`),
        desc_1_pct: text(`descuento1-${id}`) || undefined,
        desc_2_pct: text(`descuento2-${id}`) || undefined,
        desc_3_pct: text(`descuento3-${id}`) || undefined
      }))
    };
    onSubmit(purchase);
  }

  return <form className="integration-form" onSubmit={submit}>
    <h2>Nuevo borrador</h2>
    <fieldset className="form-grid" disabled={busy}>
      <label>Proveedor<select name="id_proveedor" required defaultValue=""><option value="" disabled>Selecciona un proveedor</option>{suppliers.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>
      <label>Folio<input name="folio_documento" required maxLength={40} /></label>
      <label>Fecha de emisión<input name="fecha_emision" type="date" required defaultValue={today()} /></label>
      <label>Fecha de vencimiento<input name="fecha_vencimiento" type="date" /></label>
      <label>Descuento general (%)<input name="descuento_general_pct" type="number" min="0" max="100" step="0.01" /></label>
      <label>Descuento pronto pago (%)<input name="desc_pronto_pago_pct" type="number" min="0" max="100" step="0.01" /></label>
      {guides.length > 0 && <label className="integration-span">Guías recibidas para conciliar<select name="ids_guias" multiple size={Math.min(4, guides.length)} aria-describedby="linked-guides-help">{guides.map((guide) => <option key={guide.id_documento_compra} value={guide.id_documento_compra}>{guide.folio_documento} · {guide.proveedor}</option>)}</select><small id="linked-guides-help">Selecciona las guías completas que coincidan con el proveedor y las líneas de la factura.</small></label>}
    </fieldset>
    {lines.map((id, index) => <fieldset className="form-grid integration-line" key={id} disabled={busy}>
      <legend>Línea {index + 1}</legend>
      <label className="integration-span">Artículo<select name={`articulo-${id}`} required defaultValue=""><option value="" disabled>Selecciona un artículo</option>{items.map((item) => <option value={item.id} key={item.id}>{item.sku} · {item.name}</option>)}</select></label>
      <label>Cantidad<input name={`cantidad-${id}`} type="number" min="0.01" step="0.01" required /></label>
      <label>Precio unitario neto<input name={`precio-${id}`} type="number" min="0" step="0.01" required /></label>
      {([1, 2, 3] as const).map((discount) => <label key={discount}>Descuento {discount} (%)<input name={`descuento${discount}-${id}`} type="number" min="0" max="100" step="0.01" /></label>)}
      {lines.length > 1 && <button className="button button-outline" type="button" onClick={() => setLines(lines.filter((line) => line !== id))}>Quitar línea {index + 1}</button>}
    </fieldset>)}
    <div className="toolbar-actions integration-actions">
      <button className="button button-outline" type="button" disabled={busy || lines.length >= 100} onClick={() => { setLines([...lines, nextLine]); setNextLine(nextLine + 1); }}>Agregar línea</button>
      <button className="button button-primary" disabled={busy || !items.length || !suppliers.length}>Guardar borrador</button>
    </div>
  </form>;
}

function CreditForm({ invoices, onSubmit, busy }: {
  invoices: PurchaseDocument[]; onSubmit: (note: NewCreditNote) => void; busy: boolean;
}) {
  const [invoice, setInvoice] = useState("");
  const [lines, setLines] = useState<ReturnableLine[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    if (invoice) {
      setLoading(true);
      void api.getReturnableLines(Number(invoice)).then((data) => {
        if (active) setLines(data);
      }).catch((reason: Error) => {
        if (active) setError(reason.message);
      }).finally(() => { if (active) setLoading(false); });
    }
    return () => { active = false; };
  }, [invoice]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const selected = lines.flatMap(({ id_linea_factura }) => {
      const cantidad = String(form.get(`linea-${id_linea_factura}`) ?? "").trim();
      return Number(cantidad) > 0 ? [{ id_linea_factura, cantidad }] : [];
    });
    if (!selected.length) {
      setError("Ingresa la cantidad a devolver en al menos un artículo.");
      return;
    }
    setError("");
    onSubmit({
      id_factura: Number(invoice),
      folio_documento: String(form.get("folio_documento")).trim(),
      fecha_emision: String(form.get("fecha_emision")),
      motivo: String(form.get("motivo")).trim(),
      lineas: selected
    });
  }

  return <form className="integration-form" onSubmit={submit}>
    <h2>Nueva nota de crédito</h2>
    <fieldset className="form-grid" disabled={busy}>
      <label>Factura de origen<select value={invoice} required onChange={(event) => { setInvoice(event.target.value); setLines([]); setError(""); setLoading(false); }}><option value="">Selecciona una factura</option>{invoices.map((document) => <option key={document.id_documento_compra} value={document.id_documento_compra}>{document.folio_documento} · {document.proveedor}</option>)}</select></label>
      <label>Folio<input name="folio_documento" required maxLength={40} /></label>
      <label>Fecha de emisión<input type="date" name="fecha_emision" required defaultValue={today()} /></label>
      <label>Motivo<input name="motivo" required maxLength={1000} /></label>
      {lines.map((line) => <label key={line.id_linea_factura}>{line.articulo} · disponible {line.saldo_devolvible}<input name={`linea-${line.id_linea_factura}`} type="number" min="0" step="0.01" max={line.saldo_devolvible} /></label>)}
    </fieldset>
    {error && <p className="field-error" role="alert">{error}</p>}
    {loading && <p role="status">Cargando líneas de factura…</p>}
    {invoice && !lines.length && !loading && !error && <p>La factura no tiene líneas devolvibles.</p>}
    <button className="button button-primary" disabled={busy || loading || !lines.length}>Guardar borrador</button>
  </form>;
}

export default function PurchasesPage({ items, canConfirm, onConfirmed }: {
  items: InventoryItem[]; canConfirm: boolean; onConfirmed: () => void;
}) {
  const [tab, setTab] = useState<Tab>("FACTURA");
  const [purchases, setPurchases] = useState<PurchaseDocument[]>([]);
  const [notes, setNotes] = useState<CreditNote[]>([]);
  const [suppliers, setSuppliers] = useState<SelectOption[]>([]);
  const [guides, setGuides] = useState<PurchaseDocument[]>([]);
  const [invoices, setInvoices] = useState<PurchaseDocument[]>([]);
  const [edit, setEdit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    const request = tab === "NOTA_CREDITO"
      ? Promise.all([api.getCreditNotes(), api.getPurchases("FACTURA")]).then(([data, invoices]) => {
          if (active) { setNotes(data); setInvoices(invoices.filter((doc) => doc.estado_documento === "CONFIRMADO")); }
        })
      : Promise.all([
          api.getPurchases(tab), api.getPurchaseSuppliers(),
          tab === "FACTURA" && canConfirm ? api.getPurchases("GUIA_DESPACHO") : Promise.resolve([])
        ]).then(([data, vendors, guides]) => {
          if (active) {
            setPurchases(data); setSuppliers(vendors);
            setGuides(guides.filter((doc) => doc.estado_documento === "CONFIRMADO" && !doc.id_factura_conciliada));
          }
        });
    void request.catch((reason: Error) => { if (active) setError(reason.message); }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [tab, canConfirm, reload]);

  function selectTab(value: Tab) {
    setTab(value); setEdit(false); setError(""); setNotice(""); setPurchases([]); setNotes([]); setLoading(true);
  }

  async function run(action: () => Promise<unknown>, message: string, confirmed = false) {
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await action();
      setNotice(message); setEdit(false); setReload((current) => current + 1);
      if (confirmed) onConfirmed();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo completar la operación.");
    } finally {
      setBusy(false);
    }
  }

  function confirm(id: number, folio: string) {
    if (!window.confirm(`¿Confirmar el documento ${folio} y registrar su efecto en inventario?`)) return;
    const action = tab === "NOTA_CREDITO" ? () => api.confirmCreditNote(id) : () => api.confirmPurchase(id);
    void run(action, `Documento ${folio} confirmado. Inventario y Cardex actualizados.`, true);
  }

  const rows = tab === "NOTA_CREDITO" ? notes : purchases;
  return <>
    <header className="page-heading"><div><h1>Compras</h1><p>Registra y confirma documentos de compra.</p></div></header>
    <div className="report-tabs" aria-label="Tipos de documento">
      {Object.entries(documentLabels).map(([key, label]) => <button key={key} className={tab === key ? "active" : ""} aria-pressed={tab === key} disabled={busy} onClick={() => { if (tab !== key) selectTab(key as PurchaseType); }}>{label}</button>)}
      {canConfirm && <button className={tab === "NOTA_CREDITO" ? "active" : ""} aria-pressed={tab === "NOTA_CREDITO"} disabled={busy} onClick={() => { if (tab !== "NOTA_CREDITO") selectTab("NOTA_CREDITO"); }}>Notas de crédito</button>}
    </div>
    <section className="panel table-panel">
      <div className="table-toolbar"><h2>Documentos registrados</h2><button className="button button-primary" disabled={loading || busy} onClick={() => setEdit(!edit)}>{edit ? "Cerrar formulario" : "Nuevo documento"}</button></div>
      {error && <p className="field-error integration-message" role="alert">{error}</p>}
      {notice && <p className="field-notice integration-message" role="status">{notice}</p>}
      {edit && (tab === "NOTA_CREDITO"
        ? <CreditForm invoices={invoices} busy={busy} onSubmit={(note) => void run(() => api.createCreditNote(note), "Borrador de nota de crédito guardado.")} />
        : <PurchaseForm type={tab} items={items} suppliers={suppliers} guides={guides} busy={busy} onSubmit={(purchase) => void run(() => api.createPurchase(purchase), "Borrador guardado.")} />
      )}
      <div className="table-scroll"><table><thead><tr><th>Folio</th><th>Referencia</th><th>Estado</th><th>Neto</th><th>IVA</th><th>Total</th>{canConfirm && <th>Acción</th>}</tr></thead>
        <tbody>{rows.map((row) => <tr key={row.id_documento_compra}>
          <td><strong>{row.folio_documento}</strong></td>
          <td>{"proveedor" in row
            ? <>{row.proveedor}{row.id_factura_conciliada ? ` · Factura #${row.id_factura_conciliada}` : ""}{row.ids_guias?.length ? ` · Guías ${row.ids_guias.join(", ")}` : ""}</>
            : <>Factura #{row.id_factura ?? "—"}{row.id_confirmador_nc ? ` · Confirmada por usuario #${row.id_confirmador_nc}` : ""}</>}
          </td>
          <td>{row.estado_documento === "CONFIRMADO" ? "Confirmado" : row.estado_documento === "BORRADOR" ? "Borrador" : row.estado_documento}</td>
          <td>{money.format(Number(row.monto_neto_final))}</td><td>{money.format(Number(row.monto_iva_total))}</td><td>{money.format(Number(row.monto_total))}</td>
          {canConfirm && <td>{row.estado_documento === "BORRADOR" && <button className="button button-outline" disabled={busy} aria-label={`Confirmar ${row.folio_documento}`} onClick={() => confirm(row.id_documento_compra, row.folio_documento)}>Confirmar</button>}</td>}
        </tr>)}</tbody>
      </table>{!rows.length && <div className="empty-table">{loading ? "Cargando documentos…" : "No hay documentos para mostrar."}</div>}</div>
    </section>
  </>;
}
