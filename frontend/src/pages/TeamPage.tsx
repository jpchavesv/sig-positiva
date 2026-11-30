import { SearchableSelect } from "../components/SearchableSelect";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge } from "../components/Badge";
import { Icon } from "../components/Icon";
import { Loading } from "../components/Loading";
import { SidePanel } from "../components/SidePanel";
import { DocumentActions } from "../components/DocumentActions";
import { colombianDate } from "../format";
import type { Advisor, AdvisorDetail, AdvisorDocumentType } from "../types";

type AvailabilityFilter = "ALL" | "AVAILABLE" | "UNAVAILABLE";
type DocumentKey = "eps" | "arl" | "license" | "identity";

interface AdvisorDraft {
  city: string;
  competencies: string;
  document_number: string;
  email: string;
  full_name: string;
  license_expires_on: string;
  license_number: string;
}

interface AdvisorEditDraft extends AdvisorDraft {
  is_active: boolean;
  is_available: boolean;
}

interface AdvisorUpdatePayload {
  full_name: string;
  document_number: string;
  email: string;
  city: string | null;
  license_number: string | null;
  license_expires_on: string | null;
  competencies: string[];
  is_available: boolean;
  is_active: boolean;
  expected_version: number;
}

interface AdvisorCreatePayload {
  full_name: string;
  document_number: string;
  email: string;
  city: string | null;
  license_number: string | null;
  license_expires_on: string | null;
  competencies: string[];
}

const EMPTY_DRAFT: AdvisorDraft = {
  city: "",
  competencies: "",
  document_number: "",
  email: "",
  full_name: "",
  license_expires_on: "",
  license_number: "",
};
const PAGE_SIZE = 8;
const MAX_PDF_SIZE = 20 * 1024 * 1024;
const documentSlots: Array<{ key: DocumentKey; label: string; type: AdvisorDocumentType }> = [
  { key: "eps", label: "Certificado EPS", type: "EPS_CERTIFICATE" },
  { key: "arl", label: "Certificado ARL", type: "ARL_CERTIFICATE" },
  { key: "license", label: "Licencia profesional", type: "PROFESSIONAL_LICENSE" },
  { key: "identity", label: "Documento de identidad", type: "IDENTITY_DOCUMENT" },
];

function includesSearch(advisor: Advisor, search: string) {
  const value = search.trim().toLocaleLowerCase("es");
  if (!value) return true;
  return [advisor.full_name, advisor.document_number, advisor.email, advisor.city, advisor.license_number, ...advisor.competencies]
    .some((field) => field?.toLocaleLowerCase("es").includes(value));
}

function DetailItem({ label, value }: { label: string; value: string | null | undefined }) {
  return <div><dt>{label}</dt><dd>{value || "Sin información"}</dd></div>;
}

export function TeamPage() {
  const { session, projectId } = useAuth();
  const queryClient = useQueryClient();
  const activeProject = session?.projects?.find((project) => project.id === projectId);
  const canManage = Boolean(activeProject?.permission_codes.includes("advisor.manage"));
  const [search, setSearch] = useState("");
  const [availability, setAvailability] = useState<AvailabilityFilter>("ALL");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Advisor | null>(null);
  const [editDraft, setEditDraft] = useState<AdvisorEditDraft | null>(null);
  const [registering, setRegistering] = useState(false);
  const [draft, setDraft] = useState(EMPTY_DRAFT);
  const [files, setFiles] = useState<Partial<Record<DocumentKey, File>>>({});
  const [fileErrors, setFileErrors] = useState<Partial<Record<DocumentKey, string>>>({});
  const [registrationNotice, setRegistrationNotice] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["advisors", projectId],
    queryFn: () => api<Advisor[]>(`/advisors?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId),
  });
  const selectedDetail = useQuery({
    queryKey: ["advisor", projectId, selected?.id],
    queryFn: () => api<AdvisorDetail>(`/advisors/${selected!.id}?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId && selected),
  });

  const updateAdvisor = useMutation({
    mutationFn: ({ advisorId, payload }: { advisorId: string; payload: AdvisorUpdatePayload }) => api<Advisor>(
      `/advisors/${advisorId}?project_id=${projectId}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      session!.access_token,
    ),
    onSuccess: (updated) => {
      queryClient.setQueryData<Advisor[]>(["advisors", projectId], (current) => (
        current?.map((advisor) => advisor.id === updated.id ? updated : advisor) ?? [updated]
      ));
      queryClient.setQueryData<AdvisorDetail>(["advisor", projectId, updated.id], (current) => (
        current ? { ...current, ...updated } : current
      ));
      setSelected(updated);
      setEditDraft(null);
    },
  });

  const createAdvisor = useMutation({
    mutationFn: async () => {
      const payload: AdvisorCreatePayload = {
        full_name: draft.full_name.trim(),
        document_number: draft.document_number.trim(),
        email: draft.email.trim(),
        city: draft.city.trim() || null,
        license_number: draft.license_number.trim() || null,
        license_expires_on: draft.license_expires_on || null,
        competencies: draft.competencies.split(",").map((value) => value.trim()).filter(Boolean),
      };
      const advisor = await api<Advisor>(
        `/advisors?project_id=${projectId}`,
        { method: "POST", body: JSON.stringify(payload) },
        session!.access_token,
      );
      const selectedDocuments = documentSlots.filter((slot) => files[slot.key]);
      const uploads = await Promise.allSettled(selectedDocuments.map((slot) => {
        const body = new FormData();
        body.append("file", files[slot.key]!);
        return api<unknown>(
          `/advisors/${advisor.id}/documents/${slot.type}?project_id=${projectId}`,
          { method: "POST", body },
          session!.access_token,
        );
      }));
      const failedDocuments = selectedDocuments
        .filter((_, index) => uploads[index]?.status === "rejected")
        .map((slot) => slot.label);
      return { advisor, failedDocuments };
    },
    onSuccess: ({ advisor, failedDocuments }) => {
      queryClient.setQueryData<Advisor[]>(["advisors", projectId], (current) => (
        current ? [...current, advisor].sort((left, right) => left.full_name.localeCompare(right.full_name, "es")) : [advisor]
      ));
      setRegistrationNotice(failedDocuments.length
        ? `El asesor fue registrado. No fue posible cargar: ${failedDocuments.join(", ")}. Puede adjuntarlos después.`
        : "El asesor fue registrado correctamente.");
      setDraft(EMPTY_DRAFT);
      setFiles({});
      setFileErrors({});
      setRegistering(false);
    },
  });

  const activeAdvisor = selectedDetail.data ?? selected;

  const filtered = useMemo(() => (query.data ?? []).filter((advisor) => {
    if (!includesSearch(advisor, search)) return false;
    if (availability === "AVAILABLE") return advisor.is_available;
    if (availability === "UNAVAILABLE") return !advisor.is_available;
    return true;
  }), [availability, query.data, search]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const visible = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const dirty = Object.values(draft).some(Boolean) || Object.keys(files).length > 0;

  function updateDraft(field: keyof AdvisorDraft, value: string) {
    setDraft((current) => ({ ...current, [field]: value }));
  }

  function openAdvisor(advisor: Advisor) {
    updateAdvisor.reset();
    setEditDraft(null);
    setSelected(advisor);
  }

  function startAdvisorEdit() {
    const current = selectedDetail.data ?? selected;
    if (!current) return;
    updateAdvisor.reset();
    setSelected(current);
    setEditDraft({
      city: current.city ?? "",
      competencies: current.competencies.join(", "),
      document_number: current.document_number ?? "",
      email: current.email,
      full_name: current.full_name,
      is_active: current.is_active,
      is_available: current.is_available,
      license_expires_on: current.license_expires_on ?? "",
      license_number: current.license_number ?? "",
    });
  }

  function updateEditDraft(field: keyof AdvisorEditDraft, value: string | boolean) {
    setEditDraft((current) => current ? { ...current, [field]: value } : current);
  }

  function closeAdvisor() {
    if (editDraft && !window.confirm("Hay cambios sin guardar. ¿Desea descartarlos?")) return;
    updateAdvisor.reset();
    setEditDraft(null);
    setSelected(null);
  }

  function submitAdvisorEdit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !editDraft) return;
    updateAdvisor.mutate({
      advisorId: selected.id,
      payload: {
        full_name: editDraft.full_name.trim(),
        document_number: editDraft.document_number.trim(),
        email: editDraft.email.trim(),
        city: editDraft.city.trim() || null,
        license_number: editDraft.license_number.trim() || null,
        license_expires_on: editDraft.license_expires_on || null,
        competencies: editDraft.competencies.split(",").map((value) => value.trim()).filter(Boolean),
        is_available: editDraft.is_available,
        is_active: editDraft.is_active,
        expected_version: selected.version,
      },
    });
  }

  function openRegister() {
    createAdvisor.reset();
    setRegistrationNotice(null);
    setDraft(EMPTY_DRAFT);
    setFiles({});
    setFileErrors({});
    setRegistering(true);
  }

  function closeRegister() {
    if (createAdvisor.isPending) return;
    if (dirty && !window.confirm("Hay información sin guardar. ¿Desea descartarla?")) return;
    createAdvisor.reset();
    setRegistering(false);
  }

  function submitAdvisorRegistration(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (Object.values(fileErrors).some(Boolean)) return;
    createAdvisor.mutate();
  }

  function selectFile(key: DocumentKey, file?: File) {
    if (!file) return;
    if (file.type !== "application/pdf" && !file.name.toLocaleLowerCase().endsWith(".pdf")) {
      setFileErrors((current) => ({ ...current, [key]: "Seleccione un archivo PDF." }));
      return;
    }
    if (file.size > MAX_PDF_SIZE) {
      setFileErrors((current) => ({ ...current, [key]: "El archivo supera el límite de 20 MB." }));
      return;
    }
    setFileErrors((current) => ({ ...current, [key]: undefined }));
    setFiles((current) => ({ ...current, [key]: file }));
  }

  return (
    <div className="stack-xl">
      <div className="page-heading">
        <div><span className="eyebrow">Capacidad operativa</span><h1>Equipo asesor</h1><p>Consulte la disponibilidad y la información profesional sin salir del directorio.</p></div>
        <div className="heading-actions">
          <span className="result-count">{filtered.length} {filtered.length === 1 ? "asesor" : "asesores"}</span>
          {canManage && <button type="button" className="primary-button" onClick={openRegister}><Icon name="plus" />Registrar asesor</button>}
        </div>
      </div>

      {registrationNotice && <div className="alert alert-success contract-alert" role="status"><Icon name="check" /><div><strong>Registro completado</strong><span>{registrationNotice}</span></div></div>}

      <section className="panel directory-toolbar" aria-label="Buscar y filtrar asesores">
        <label className="search-field"><span>Buscar asesor</span><span className="input-with-icon"><Icon name="search" /><input aria-label="Buscar asesor" type="search" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Nombre, documento, correo, ciudad o licencia" /></span><small>También puede buscar por número de documento.</small></label>
        <label><span>Disponibilidad</span><SearchableSelect value={availability} onChange={(event) => { setAvailability(event.target.value as AvailabilityFilter); setPage(1); }}><option value="ALL">Todas</option><option value="AVAILABLE">Disponible</option><option value="UNAVAILABLE">No disponible</option></SearchableSelect></label>
      </section>

      <section className="panel no-padding directory-panel" aria-label="Directorio de asesores">
        <div className="list-heading"><div><span className="eyebrow">Directorio</span><h2>Profesionales registrados</h2></div><span>Orden alfabético</span></div>
        {query.isLoading ? <Loading /> : query.error ? (
          <div className="error-state" role="alert"><Icon name="warning" /><strong>No fue posible cargar el equipo asesor</strong><span>{query.error.message}</span><button type="button" className="secondary-button" onClick={() => void query.refetch()}>Reintentar</button></div>
        ) : visible.length ? (
          <div className="table-scroll"><table><thead><tr><th>Asesor</th><th>Ubicación</th><th>Licencia profesional</th><th>Disponibilidad</th><th>Competencias</th><th><span className="sr-only">Acciones</span></th></tr></thead><tbody>{visible.map((advisor) => (
            <tr key={advisor.id}>
              <td><strong>{advisor.full_name}</strong><small>{advisor.email}</small></td>
              <td>{advisor.city ?? "Sin información"}</td>
              <td>{advisor.license_number ?? "Sin información"}<small>{advisor.license_expires_on ? `Vence ${colombianDate(advisor.license_expires_on)}` : "Sin fecha de vencimiento"}</small></td>
              <td><Badge value={advisor.is_available ? "Disponible" : "No disponible"} tone={advisor.is_available ? "success" : "neutral"} /></td>
              <td className="cell-wrap">{advisor.competencies.join(", ") || "Sin registrar"}</td>
              <td className="table-actions"><button type="button" className="icon-button" aria-label={`Ver ficha de ${advisor.full_name}`} title="Ver ficha" onClick={() => openAdvisor(advisor)}><Icon name="eye" /></button></td>
            </tr>
          ))}</tbody></table></div>
        ) : (
          <div className="empty-state rich-empty"><Icon name="user" /><strong>{query.data?.length ? "No hay coincidencias" : "Aún no hay asesores registrados"}</strong><span>{query.data?.length ? "Cambie la búsqueda o los filtros para ver otros resultados." : "Los perfiles aparecerán aquí cuando el servidor tenga registros disponibles."}</span>{query.data?.length ? <button type="button" className="secondary-button" onClick={() => { setSearch(""); setAvailability("ALL"); }}>Limpiar filtros</button> : canManage && <button type="button" className="secondary-button" onClick={openRegister}>Revisar registro</button>}</div>
        )}
        {filtered.length > PAGE_SIZE && <div className="pagination"><span>Página {page} de {pages}</span><button type="button" aria-label="Página anterior" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}><Icon name="chevron-left" /></button><button type="button" aria-label="Página siguiente" disabled={page >= pages} onClick={() => setPage((value) => value + 1)}><Icon name="chevron-right" /></button></div>}
      </section>

      <SidePanel open={Boolean(activeAdvisor)} onClose={closeAdvisor} title={activeAdvisor?.full_name ?? "Ficha del asesor"} subtitle={editDraft ? "Edición de la información registrada" : "Información registrada en el SIG"} footer={activeAdvisor && (editDraft ? <><span className="panel-limit-note"><Icon name="info" />Los cambios se validan antes de guardarse.</span><div className="button-row form-actions"><button type="button" className="secondary-button" disabled={updateAdvisor.isPending} onClick={() => { updateAdvisor.reset(); setEditDraft(null); }}>Cancelar</button><button type="submit" form="advisor-edit-form" className="primary-button" disabled={updateAdvisor.isPending}><Icon name="check" />{updateAdvisor.isPending ? "Guardando…" : "Guardar cambios"}</button></div></> : <><span className="panel-limit-note"><Icon name="info" />{selectedDetail.isFetching ? "Actualizando ficha…" : `Versión ${activeAdvisor.version}`}</span>{canManage && <button type="button" className="primary-button" disabled={selectedDetail.isFetching} onClick={startAdvisorEdit}><Icon name="edit" />Editar información</button>}</>)}>
        {activeAdvisor && (editDraft ? <form id="advisor-edit-form" className="drawer-form panel-edit-form" onSubmit={submitAdvisorEdit}>
          {updateAdvisor.error && <div className="alert alert-error contract-alert" role="alert"><Icon name="warning" /><div><strong>No fue posible guardar los cambios</strong><span>{updateAdvisor.error.message}</span></div></div>}
          <fieldset><legend>Datos personales</legend><div className="form-grid"><label className="span-2">Nombre completo<input required minLength={2} value={editDraft.full_name} onChange={(event) => updateEditDraft("full_name", event.target.value)} autoComplete="name" /></label><label>Número de documento<input required value={editDraft.document_number} onChange={(event) => updateEditDraft("document_number", event.target.value)} /></label><label>Correo<input required type="email" value={editDraft.email} onChange={(event) => updateEditDraft("email", event.target.value)} autoComplete="email" /></label><label className="span-2">Ciudad<input value={editDraft.city} onChange={(event) => updateEditDraft("city", event.target.value)} /></label></div></fieldset>
          <fieldset><legend>Información profesional</legend><div className="form-grid"><label>Número de licencia<input value={editDraft.license_number} onChange={(event) => updateEditDraft("license_number", event.target.value)} /></label><label>Vencimiento de licencia<input type="date" value={editDraft.license_expires_on} onChange={(event) => updateEditDraft("license_expires_on", event.target.value)} /></label><label className="span-2">Competencias <small>Separadas por coma</small><textarea rows={3} value={editDraft.competencies} onChange={(event) => updateEditDraft("competencies", event.target.value)} /></label><label>Disponibilidad<select value={editDraft.is_available ? "available" : "unavailable"} onChange={(event) => updateEditDraft("is_available", event.target.value === "available")}><option value="available">Disponible</option><option value="unavailable">No disponible</option></select></label><label>Estado del perfil<select value={editDraft.is_active ? "active" : "inactive"} onChange={(event) => updateEditDraft("is_active", event.target.value === "active")}><option value="active">Activo</option><option value="inactive">Inactivo</option></select></label></div></fieldset>
        </form> : <div className="detail-sections">
          <section><div className="detail-section-heading"><Icon name="user" /><div><h3>Datos personales</h3><p>Identificación y contacto</p></div></div><dl className="detail-list"><DetailItem label="Nombre completo" value={activeAdvisor.full_name} /><DetailItem label="Correo" value={activeAdvisor.email} /><DetailItem label="Ciudad" value={activeAdvisor.city} /><DetailItem label="Número de documento" value={activeAdvisor.document_number} /></dl></section>
          <section><div className="detail-section-heading"><Icon name="check" /><div><h3>Información profesional</h3><p>Licencia, competencias y disponibilidad</p></div></div><dl className="detail-list"><DetailItem label="Número de licencia" value={activeAdvisor.license_number} /><DetailItem label="Vencimiento" value={activeAdvisor.license_expires_on ? colombianDate(activeAdvisor.license_expires_on) : null} /><DetailItem label="Competencias" value={activeAdvisor.competencies.join(", ")} /><DetailItem label="Disponibilidad" value={activeAdvisor.is_available ? "Disponible" : "No disponible"} /><DetailItem label="Estado del perfil" value={activeAdvisor.is_active ? "Activo" : "Inactivo"} /></dl></section>
          <section><div className="detail-section-heading"><Icon name="file" /><div><h3>Documentos cargados</h3><p>Soportes profesionales vigentes</p></div></div>{selectedDetail.isLoading ? <div className="loading">Cargando documentos…</div> : selectedDetail.error ? <div className="alert alert-error" role="alert">No fue posible cargar los documentos del asesor.</div> : selectedDetail.data?.documents?.length ? <div className="advisor-document-list">{selectedDetail.data.documents.map((document) => { const slot = documentSlots.find((item) => item.type === document.document_type); return <article key={document.id}><Icon name="file" /><div><strong>{slot?.label ?? document.document_type}</strong><span>{document.original_filename}</span><small>{(document.size_bytes / 1024 / 1024).toFixed(2)} MB · Cargado el {colombianDate(document.created_at)}</small></div><Badge value="Vigente" tone="success" /><DocumentActions path={`/advisors/${document.advisor_id}/documents/${document.id}/download?project_id=${projectId}`} filename={document.original_filename} token={session!.access_token} /></article>; })}</div> : <div className="document-summary"><Badge value="Sin documentos" tone="neutral" /><span>Este asesor todavía no tiene soportes profesionales cargados.</span></div>}</section>
        </div>)}
      </SidePanel>

      <SidePanel open={registering} onClose={closeRegister} title="Registrar asesor" subtitle="Complete los datos requeridos para crear el perfil" footer={<><span className="panel-limit-note"><Icon name="info" />Los documentos son opcionales y también pueden cargarse después.</span><button type="submit" form="advisor-register-form" className="primary-button" disabled={createAdvisor.isPending || Object.values(fileErrors).some(Boolean)}><Icon name="check" />{createAdvisor.isPending ? "Guardando…" : "Guardar asesor"}</button></>}>
        {createAdvisor.error && <div className="alert alert-error contract-alert" role="alert"><Icon name="warning" /><div><strong>No fue posible registrar el asesor</strong><span>{createAdvisor.error.message}</span></div></div>}
        <form id="advisor-register-form" className="drawer-form" onSubmit={submitAdvisorRegistration}>
          <fieldset><legend>Datos personales</legend><div className="form-grid"><label className="span-2">Nombre completo<input required value={draft.full_name} onChange={(event) => updateDraft("full_name", event.target.value)} autoComplete="name" /></label><label>Número de documento<input aria-label="Número de documento" required inputMode="numeric" value={draft.document_number} onChange={(event) => updateDraft("document_number", event.target.value)} /><small className="form-note">Se trata como texto para conservar su formato.</small></label><label>Correo<input required type="email" value={draft.email} onChange={(event) => updateDraft("email", event.target.value)} autoComplete="email" /></label><label>Ciudad<input value={draft.city} onChange={(event) => updateDraft("city", event.target.value)} /></label></div></fieldset>
          <fieldset><legend>Información profesional</legend><div className="form-grid"><label>Número de licencia<input value={draft.license_number} onChange={(event) => updateDraft("license_number", event.target.value)} /></label><label>Vencimiento de licencia<input type="date" value={draft.license_expires_on} onChange={(event) => updateDraft("license_expires_on", event.target.value)} /></label><label className="span-2">Competencias <small>Separadas por coma</small><textarea rows={3} value={draft.competencies} onChange={(event) => updateDraft("competencies", event.target.value)} /></label></div></fieldset>
          <fieldset><legend>Documentos PDF <small>Opcionales</small></legend><p className="fieldset-copy">Puede registrar al asesor sin adjuntar documentos. Si los selecciona ahora, se cargarán después de crear el perfil.</p><div className="document-grid">{documentSlots.map((slot) => { const file = files[slot.key]; const error = fileErrors[slot.key]; return <div className={`document-slot ${error ? "document-slot-error" : ""}`} key={slot.key}><div className="document-slot-title"><Icon name="file" /><div><strong>{slot.label}</strong><span>{file ? file.name : "Sin archivo seleccionado"}</span></div></div><label className="secondary-button compact-button">Seleccionar PDF<input aria-label={`Seleccionar PDF: ${slot.label}`} className="sr-only" type="file" accept="application/pdf,.pdf" aria-describedby={error ? `${slot.key}-error` : undefined} onChange={(event) => selectFile(slot.key, event.target.files?.[0])} /></label>{file && <small>{(file.size / 1024 / 1024).toFixed(2)} MB · Se cargará al guardar</small>}{error && <small id={`${slot.key}-error`} className="field-error-message" role="alert">{error}</small>}</div>; })}</div></fieldset>
        </form>
      </SidePanel>
    </div>
  );
}
