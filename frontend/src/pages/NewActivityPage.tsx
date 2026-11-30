import { SearchableSelect } from "../components/SearchableSelect";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { Icon } from "../components/Icon";
import { SidePanel } from "../components/SidePanel";
import type { Activity, CatalogItem } from "../types";

const today = new Date().toISOString().slice(0, 10);
const emailPattern = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

const initialForm = {
  authorization_record: "",
  ops: "",
  authorization_date: today,
  external_activity_number: "",
  company_tax_id: "",
  company_name: "",
  city: "",
  branch: "",
  contact_name: "",
  contact_phone: "",
  contact_email: "",
  eis_name: "",
  eis_contact_name: "",
  eis_contact_email: "",
  activity_code: "",
  activity_description: "",
  authorized_points: "",
  notes: "",
};

type ActivityForm = typeof initialForm;
type ActivityFieldName = keyof ActivityForm;
type FieldName = ActivityFieldName | "alissta_support";
type FieldErrors = Partial<Record<FieldName, string>>;

function ValidationMessage({ children }: { children?: ReactNode }) {
  return children ? <small className="field-error-message">{children}</small> : null;
}

function validate(form: ActivityForm, catalog: CatalogItem[], alisstaSupport: File | null): FieldErrors {
  const errors: FieldErrors = {};
  const requireLength = (field: ActivityFieldName, minimum = 1) => {
    if (form[field].trim().length < minimum) errors[field] = "Este dato es obligatorio.";
  };

  requireLength("authorization_record");
  requireLength("authorization_date");
  requireLength("company_tax_id", 3);
  requireLength("company_name", 2);
  requireLength("city", 2);
  requireLength("contact_name", 2);
  requireLength("eis_name", 2);
  requireLength("eis_contact_name", 2);
  requireLength("eis_contact_email", 5);
  requireLength("activity_code");
  requireLength("activity_description", 3);

  if (form.contact_email && !emailPattern.test(form.contact_email)) {
    errors.contact_email = "Ingrese un correo válido.";
  }
  if (form.eis_contact_email && !emailPattern.test(form.eis_contact_email)) {
    errors.eis_contact_email = "Ingrese un correo EIS válido.";
  }
  if (!catalog.some((item) => item.code === form.activity_code)) {
    errors.activity_code = "Seleccione un código del catálogo.";
  }
  const points = Number(form.authorized_points);
  if (!form.authorized_points) {
    errors.authorized_points = "Los puntos autorizados son obligatorios.";
  } else if (!Number.isInteger(points) || points <= 0) {
    errors.authorized_points = "Ingrese un número entero mayor que cero.";
  }
  if (!alisstaSupport) {
    errors.alissta_support = "El soporte PDF de ALISSTA es obligatorio.";
  } else if (!alisstaSupport.name.toLowerCase().endsWith(".pdf")) {
    errors.alissta_support = "Seleccione un archivo PDF válido.";
  }
  return errors;
}

function serverErrors(error: unknown): FieldErrors {
  if (!(error instanceof ApiError) || !Array.isArray(error.details?.fields)) return {};
  const parsed: FieldErrors = {};
  for (const issue of error.details.fields) {
    const field = String(issue.location.at(-1)) as FieldName;
    if (field in initialForm || field === "alissta_support") {
      parsed[field] = field === "authorized_points"
        ? "Ingrese un número entero mayor que cero."
        : issue.message || "Dato inválido.";
    }
  }
  return parsed;
}

export function NewActivityPage() {
  const { session, projectId } = useAuth();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const activeProject = session?.projects?.find((project) => project.id === projectId);
  const canManageCatalog = Boolean(activeProject?.permission_codes.includes("catalog.manage"));
  const [form, setForm] = useState<ActivityForm>(initialForm);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [validationNotice, setValidationNotice] = useState(false);
  const [alisstaSupport, setAlisstaSupport] = useState<File | null>(null);
  const [registeringCode, setRegisteringCode] = useState(false);
  const [catalogDraft, setCatalogDraft] = useState({ code: "", description: "", minimum_points: "" });
  const catalog = useQuery({
    queryKey: ["catalog", projectId],
    queryFn: () => api<CatalogItem[]>(`/catalog/activities?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId),
  });
  const create = useMutation({
    mutationFn: () => {
      const body = new FormData();
      body.append("payload", JSON.stringify({
        ...form,
        contact_email: form.contact_email || null,
        authorized_points: Number(form.authorized_points),
      }));
      body.append("alissta_support", alisstaSupport!);
      return api<Activity>(`/activities?project_id=${projectId}`, {
        method: "POST",
        body,
      }, session!.access_token);
    },
    onSuccess: (activity) => navigate(`/actividades/${activity.id}`),
    onError: (error) => {
      const parsed = serverErrors(error);
      setFieldErrors(parsed);
      setValidationNotice(Object.keys(parsed).length > 0);
    },
  });
  const createCatalogItem = useMutation({
    mutationFn: () => api<CatalogItem>(
      `/catalog/activities?project_id=${projectId}`,
      {
        method: "POST",
        body: JSON.stringify({
          code: catalogDraft.code.trim(),
          description: catalogDraft.description.trim(),
          declared_minimum_points: catalogDraft.minimum_points ? Number(catalogDraft.minimum_points) : null,
          written_minimum_points: catalogDraft.minimum_points ? Number(catalogDraft.minimum_points) : null,
        }),
      },
      session!.access_token,
    ),
    onSuccess: (item) => {
      queryClient.setQueryData<CatalogItem[]>(["catalog", projectId], (current) => (
        [...(current ?? []), item].sort((left, right) => left.code.localeCompare(right.code, "es"))
      ));
      setForm((current) => ({
        ...current,
        activity_code: item.code,
        activity_description: item.description ?? "",
      }));
      setCatalogDraft({ code: "", description: "", minimum_points: "" });
      setRegisteringCode(false);
    },
  });

  function update(name: ActivityFieldName, value: string) {
    create.reset();
    setForm((current) => ({ ...current, [name]: value }));
    setFieldErrors((current) => {
      const next = { ...current };
      delete next[name];
      return next;
    });
  }

  function selectActivityCode(code: string) {
    const item = catalog.data?.find((candidate) => candidate.code === code);
    setForm((current) => ({
      ...current,
      activity_code: code,
      activity_description: item?.description ?? "",
    }));
    setFieldErrors((current) => {
      const next = { ...current };
      delete next.activity_code;
      delete next.activity_description;
      return next;
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const errors = validate(form, catalog.data ?? [], alisstaSupport);
    setFieldErrors(errors);
    setValidationNotice(Object.keys(errors).length > 0);
    if (Object.keys(errors).length) {
      const firstField = Object.keys(errors)[0];
      document.querySelector<HTMLElement>(`[name="${firstField}"]:not([type="hidden"]), [data-field-name="${firstField}"]`)?.focus();
      return;
    }
    create.mutate();
  }

  const fieldClass = (name: FieldName) => fieldErrors[name] ? "field-invalid" : undefined;
  const invalid = (name: FieldName) => Boolean(fieldErrors[name]);

  return (
    <div className="stack-xl">
      <div className="page-heading">
        <div><span className="eyebrow">Alta nativa</span><h1>Nueva actividad</h1><p>Registre la autorización, la empresa y el alcance de la actividad.</p></div>
        <button type="button" className="secondary-button" onClick={() => navigate("/actividades")}>Descartar y cerrar</button>
      </div>
      <form className="stack-lg" onSubmit={submit} noValidate>
        <section className="panel form-grid">
          <div className="form-section-title"><span className="eyebrow">1. Autorización</span><h2>Identificación del servicio</h2></div>
          <label className={fieldClass("authorization_record")}>Registro de autorización<input name="authorization_record" aria-invalid={invalid("authorization_record")} value={form.authorization_record} onChange={(event) => update("authorization_record", event.target.value)} /><ValidationMessage>{fieldErrors.authorization_record}</ValidationMessage></label>
          <label>OPS<input name="ops" value={form.ops} onChange={(event) => update("ops", event.target.value)} /></label>
          <label className={fieldClass("authorization_date")}>Fecha de autorización<input name="authorization_date" aria-invalid={invalid("authorization_date")} type="date" value={form.authorization_date} onChange={(event) => update("authorization_date", event.target.value)} /><ValidationMessage>{fieldErrors.authorization_date}</ValidationMessage></label>
          <label>Número de actividad<input name="external_activity_number" value={form.external_activity_number} onChange={(event) => update("external_activity_number", event.target.value)} /></label>
          <label>ID externo de actividad<input disabled value="Se habilita al asignar el higienista" /><small className="form-note">Se registra durante la asignación, no al crear la orden.</small></label>
        </section>
        <section className="panel form-grid">
          <div className="form-section-title"><span className="eyebrow">2. Empresa</span><h2>Empresa, sede y contactos</h2></div>
          <label className={fieldClass("company_tax_id")}>NIT<input name="company_tax_id" aria-invalid={invalid("company_tax_id")} value={form.company_tax_id} onChange={(event) => update("company_tax_id", event.target.value)} /><ValidationMessage>{fieldErrors.company_tax_id}</ValidationMessage></label>
          <label className={fieldClass("company_name")}>Razón social<input name="company_name" aria-invalid={invalid("company_name")} value={form.company_name} onChange={(event) => update("company_name", event.target.value)} /><ValidationMessage>{fieldErrors.company_name}</ValidationMessage></label>
          <label className={fieldClass("city")}>Ciudad<input name="city" aria-invalid={invalid("city")} value={form.city} onChange={(event) => update("city", event.target.value)} /><ValidationMessage>{fieldErrors.city}</ValidationMessage></label>
          <label>Sucursal<input name="branch" value={form.branch} onChange={(event) => update("branch", event.target.value)} /></label>
          <label className={fieldClass("contact_name")}>Contacto empresa<input name="contact_name" aria-invalid={invalid("contact_name")} value={form.contact_name} onChange={(event) => update("contact_name", event.target.value)} /><ValidationMessage>{fieldErrors.contact_name}</ValidationMessage></label>
          <label>Teléfono empresa<input name="contact_phone" value={form.contact_phone} onChange={(event) => update("contact_phone", event.target.value)} /></label>
          <label className={fieldClass("contact_email")}>Correo empresa<input name="contact_email" aria-invalid={invalid("contact_email")} type="email" value={form.contact_email} onChange={(event) => update("contact_email", event.target.value)} /><ValidationMessage>{fieldErrors.contact_email}</ValidationMessage></label>
          <label className={fieldClass("eis_name")}>Nombre EIS<input name="eis_name" aria-invalid={invalid("eis_name")} value={form.eis_name} onChange={(event) => update("eis_name", event.target.value)} /><ValidationMessage>{fieldErrors.eis_name}</ValidationMessage></label>
          <label className={fieldClass("eis_contact_name")}>Contacto EIS<input name="eis_contact_name" aria-invalid={invalid("eis_contact_name")} value={form.eis_contact_name} onChange={(event) => update("eis_contact_name", event.target.value)} /><ValidationMessage>{fieldErrors.eis_contact_name}</ValidationMessage></label>
          <label className={fieldClass("eis_contact_email")}>Correo EIS<input name="eis_contact_email" aria-invalid={invalid("eis_contact_email")} type="email" value={form.eis_contact_email} onChange={(event) => update("eis_contact_email", event.target.value)} /><ValidationMessage>{fieldErrors.eis_contact_email}</ValidationMessage></label>
        </section>
        <section className="panel form-grid">
          <div className="form-section-title"><span className="eyebrow">3. Alcance</span><h2>Actividad autorizada</h2></div>
          {catalog.isLoading && <div className="loading span-2">Cargando códigos de actividad…</div>}
          {catalog.error && <div className="alert alert-error span-2" role="alert">No fue posible cargar el catálogo. <button type="button" className="link-button" onClick={() => void catalog.refetch()}>Reintentar</button></div>}
          {!catalog.isLoading && !catalog.error && !catalog.data?.length && <div className="alert alert-warning contract-alert span-2" role="status"><Icon name="warning" /><div><strong>No hay códigos registrados</strong><span>El catálogo quedó vacío. Registre un código autorizado para poder crear actividades.</span>{canManageCatalog && <button type="button" className="secondary-button compact-button" onClick={() => setRegisteringCode(true)}><Icon name="plus" />Registrar código</button>}</div></div>}
          <label className={fieldClass("activity_code")}>Código de actividad<SearchableSelect name="activity_code" aria-invalid={invalid("activity_code")} value={form.activity_code} onChange={(event) => selectActivityCode(event.target.value)}><option value="">Seleccione un código</option>{catalog.data?.map((item) => <option key={item.id} value={item.code}>{item.code}</option>)}</SearchableSelect><ValidationMessage>{fieldErrors.activity_code}</ValidationMessage></label>
          <label className={fieldClass("authorized_points")}>Puntos autorizados<input name="authorized_points" aria-invalid={invalid("authorized_points")} inputMode="numeric" type="number" min="1" step="1" value={form.authorized_points} onChange={(event) => update("authorized_points", event.target.value)} /><ValidationMessage>{fieldErrors.authorized_points}</ValidationMessage></label>
          <label className={`span-2 ${fieldClass("activity_description") ?? ""}`}>Descripción<textarea name="activity_description" aria-invalid={invalid("activity_description")} readOnly rows={3} value={form.activity_description} /><small className="form-note">Se completa automáticamente desde el catálogo interno.</small><ValidationMessage>{fieldErrors.activity_description}</ValidationMessage></label>
          <label className={`span-2 ${fieldClass("alissta_support") ?? ""}`}>Soporte PDF de ALISSTA<input name="alissta_support" aria-invalid={invalid("alissta_support")} type="file" accept="application/pdf,.pdf" onChange={(event) => { setAlisstaSupport(event.target.files?.[0] ?? null); setFieldErrors((current) => { const next = { ...current }; delete next.alissta_support; return next; }); }} /><small className="form-note">Este soporte consolida y completa los 12 controles de recepción y validación.</small><ValidationMessage>{fieldErrors.alissta_support}</ValidationMessage></label>
          <label className="span-2">Observaciones<textarea name="notes" rows={3} value={form.notes} onChange={(event) => update("notes", event.target.value)} /></label>
        </section>
        {validationNotice && <div className="alert alert-error" role="alert">Revise los campos marcados en rojo.</div>}
        {create.error && !validationNotice && <div className="alert alert-error" role="alert">{create.error.message}</div>}
        <div className="button-row form-actions"><button type="button" className="secondary-button" onClick={() => navigate("/actividades")}>Cancelar</button><button className="primary-button" disabled={create.isPending}>{create.isPending ? "Creando…" : "Crear actividad"}</button></div>
      </form>
      <SidePanel open={registeringCode} onClose={() => { if (!createCatalogItem.isPending) setRegisteringCode(false); }} title="Registrar código de actividad" subtitle="El código quedará disponible inmediatamente en la asignación" footer={<><span className="panel-limit-note"><Icon name="info" />El registro queda marcado como provisional para revisión administrativa.</span><button type="submit" form="catalog-code-form" className="primary-button" disabled={createCatalogItem.isPending}><Icon name="check" />{createCatalogItem.isPending ? "Guardando…" : "Guardar código"}</button></>}>
        <form id="catalog-code-form" className="drawer-form" onSubmit={(event) => { event.preventDefault(); createCatalogItem.mutate(); }}>
          {createCatalogItem.error && <div className="alert alert-error" role="alert">{createCatalogItem.error.message}</div>}
          <fieldset><legend>Datos del catálogo</legend><div className="form-grid"><label className="span-2">Código<input required maxLength={100} value={catalogDraft.code} onChange={(event) => setCatalogDraft((current) => ({ ...current, code: event.target.value.toUpperCase() }))} placeholder="Ej. HIG-001" /></label><label className="span-2">Descripción<textarea required minLength={3} rows={4} value={catalogDraft.description} onChange={(event) => setCatalogDraft((current) => ({ ...current, description: event.target.value }))} /></label><label className="span-2">Mínimo de puntos<input type="number" min="0.01" step="0.01" value={catalogDraft.minimum_points} onChange={(event) => setCatalogDraft((current) => ({ ...current, minimum_points: event.target.value }))} /><small className="form-note">Opcional. Se aplicará como mínimo operativo y técnico inicial.</small></label></div></fieldset>
        </form>
      </SidePanel>
    </div>
  );
}
