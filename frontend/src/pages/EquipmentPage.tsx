import { SearchableSelect } from "../components/SearchableSelect";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge } from "../components/Badge";
import { Icon } from "../components/Icon";
import { Loading } from "../components/Loading";
import { SidePanel } from "../components/SidePanel";
import { colombianDate } from "../format";
import type { Advisor, Equipment, EquipmentNotificationSummary } from "../types";

const alertLevels = new Set(["OVERDUE", "ONE_WEEK", "ONE_MONTH", "TWO_MONTHS"]);
const alertTone: Record<string, string> = {
  OVERDUE: "danger",
  ONE_WEEK: "danger",
  ONE_MONTH: "warning",
  TWO_MONTHS: "blue",
  CURRENT: "success",
  NO_DATE: "neutral",
};
const PAGE_SIZE = 10;

interface EquipmentEditDraft {
  brand: string;
  calibration_date: string;
  calibration_provider: string;
  calibration_service: string;
  certificate_number: string;
  equipment_name: string;
  is_active: boolean;
  model: string;
  next_calibration_date: string;
  owner_name: string;
  ownership_type: "OCA" | "FREELANCE";
  responsible_advisor_id: string;
  serial_number: string;
}

interface EquipmentUpdatePayload {
  ownership_type: "OCA" | "FREELANCE";
  responsible_advisor_id: string | null;
  owner_name: string | null;
  equipment_name: string;
  brand: string | null;
  model: string | null;
  serial_number: string;
  calibration_provider: string | null;
  calibration_service: string | null;
  certificate_number: string | null;
  calibration_date: string | null;
  next_calibration_date: string | null;
  is_active: boolean;
  expected_version: number;
}

type EquipmentCreatePayload = Omit<EquipmentUpdatePayload, "expected_version">;

function emptyEquipmentDraft(ownershipType: "OCA" | "FREELANCE"): EquipmentEditDraft {
  return {
    brand: "",
    calibration_date: "",
    calibration_provider: "",
    calibration_service: "",
    certificate_number: "",
    equipment_name: "",
    is_active: true,
    model: "",
    next_calibration_date: "",
    owner_name: "",
    ownership_type: ownershipType,
    responsible_advisor_id: "",
    serial_number: "",
  };
}

function equipmentPayload(draft: EquipmentEditDraft): EquipmentCreatePayload {
  return {
    ownership_type: draft.ownership_type,
    responsible_advisor_id: draft.ownership_type === "FREELANCE" ? draft.responsible_advisor_id || null : null,
    owner_name: draft.ownership_type === "OCA" ? draft.owner_name.trim() || null : null,
    equipment_name: draft.equipment_name.trim(),
    brand: draft.brand.trim() || null,
    model: draft.model.trim() || null,
    serial_number: draft.serial_number.trim(),
    calibration_provider: draft.calibration_provider.trim() || null,
    calibration_service: draft.calibration_service.trim() || null,
    certificate_number: draft.certificate_number.trim() || null,
    calibration_date: draft.calibration_date || null,
    next_calibration_date: draft.next_calibration_date || null,
    is_active: draft.is_active,
  };
}

function dueDetail(item: Equipment) {
  if (item.days_until_due === null) return "Sin información de calibración";
  if (item.days_until_due < 0) return `${Math.abs(item.days_until_due)} días vencida`;
  if (item.days_until_due === 0) return "Vence hoy";
  return `${item.days_until_due} días restantes`;
}

function custody(item: Equipment) {
  return item.ownership_type === "OCA" ? "OCA" : "Con higienista";
}

function DetailItem({ label, value }: { label: string; value: string | null | undefined }) {
  return <div><dt>{label}</dt><dd>{value || "Sin información"}</dd></div>;
}

function AlertBadge({ item }: { item: Equipment }) {
  return <span className="status-with-icon"><Icon name={alertLevels.has(item.alert_level) ? "warning" : item.alert_level === "CURRENT" ? "check" : "info"} /><Badge value={item.alert_label} tone={alertTone[item.alert_level]} /></span>;
}

export function EquipmentPage() {
  const { session, projectId } = useAuth();
  const queryClient = useQueryClient();
  const activeProject = session?.projects?.find((project) => project.id === projectId);
  const canManage = Boolean(activeProject?.permission_codes.includes("equipment.manage"));
  const [ownershipType, setOwnershipType] = useState<"OCA" | "FREELANCE">("OCA");
  const [search, setSearch] = useState("");
  const [owner, setOwner] = useState("");
  const [provider, setProvider] = useState("");
  const [equipmentName, setEquipmentName] = useState("");
  const [calibrationState, setCalibrationState] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Equipment | null>(null);
  const [editDraft, setEditDraft] = useState<EquipmentEditDraft | null>(null);
  const [registering, setRegistering] = useState(false);
  const [createDraft, setCreateDraft] = useState<EquipmentEditDraft>(() => emptyEquipmentDraft("OCA"));

  const query = useQuery({
    queryKey: ["equipment", projectId, ownershipType, search],
    queryFn: () => api<Equipment[]>(`/equipment?project_id=${projectId}&ownership_type=${ownershipType}&search=${encodeURIComponent(search)}`, {}, session!.access_token),
    enabled: Boolean(projectId),
  });
  const summary = useQuery({
    queryKey: ["equipment-notifications", projectId],
    queryFn: () => api<EquipmentNotificationSummary>(`/equipment/notifications/summary?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId),
  });
  const selectedDetail = useQuery({
    queryKey: ["equipment-detail", projectId, selected?.id],
    queryFn: () => api<Equipment>(`/equipment/${selected!.id}?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId && selected),
  });
  const advisors = useQuery({
    queryKey: ["advisors", projectId],
    queryFn: () => api<Advisor[]>(`/advisors?project_id=${projectId}&limit=100`, {}, session!.access_token),
    enabled: Boolean(projectId && canManage && (selected || registering)),
  });
  const updateEquipment = useMutation({
    mutationFn: ({ equipmentId, payload }: { equipmentId: string; payload: EquipmentUpdatePayload }) => api<Equipment>(
      `/equipment/${equipmentId}?project_id=${projectId}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      session!.access_token,
    ),
    onSuccess: (updated) => {
      queryClient.setQueryData(["equipment-detail", projectId, updated.id], updated);
      setSelected(updated);
      setEditDraft(null);
      void queryClient.invalidateQueries({ queryKey: ["equipment", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["equipment-notifications", projectId] });
    },
  });
  const createEquipment = useMutation({
    mutationFn: (payload: EquipmentCreatePayload) => api<Equipment>(
      `/equipment?project_id=${projectId}`,
      { method: "POST", body: JSON.stringify(payload) },
      session!.access_token,
    ),
    onSuccess: (created) => {
      setRegistering(false);
      setOwnershipType(created.ownership_type);
      setCreateDraft(emptyEquipmentDraft(created.ownership_type));
      void queryClient.invalidateQueries({ queryKey: ["equipment", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["equipment-notifications", projectId] });
    },
  });

  const activeEquipment = selectedDetail.data ?? selected;

  const allItems = useMemo(() => query.data ?? [], [query.data]);
  const providers = useMemo(() => [...new Set(allItems.map((item) => item.laboratory).filter((value): value is string => Boolean(value)))].sort(), [allItems]);
  const owners = useMemo(() => [...new Set(allItems.map((item) => item.owner_name).filter((value): value is string => Boolean(value)))].sort(), [allItems]);
  const equipmentNames = useMemo(() => [...new Set(allItems.map((item) => item.equipment_name))].sort(), [allItems]);
  const items = useMemo(() => allItems.filter((item) => {
    if (owner && item.owner_name !== owner) return false;
    if (provider && item.laboratory !== provider) return false;
    if (equipmentName && item.equipment_name !== equipmentName) return false;
    if (calibrationState && item.alert_level !== calibrationState) return false;
    return true;
  }), [allItems, calibrationState, equipmentName, owner, provider]);
  const pages = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
  const visible = items.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const notifications = items.filter((item) => alertLevels.has(item.alert_level));
  const totals = summary.data;

  function changeOwnership(next: "OCA" | "FREELANCE") {
    setOwnershipType(next);
    setOwner("");
    setProvider("");
    setEquipmentName("");
    setCalibrationState("");
    setPage(1);
  }

  function clearFilters() {
    setSearch("");
    setOwner("");
    setProvider("");
    setEquipmentName("");
    setCalibrationState("");
    setPage(1);
  }

  function openEquipment(item: Equipment) {
    updateEquipment.reset();
    setEditDraft(null);
    setSelected(item);
  }

  function openRegister() {
    createEquipment.reset();
    setCreateDraft(emptyEquipmentDraft(ownershipType));
    setRegistering(true);
  }

  function updateCreateDraft(field: keyof EquipmentEditDraft, value: string | boolean) {
    setCreateDraft((current) => ({ ...current, [field]: value }));
  }

  function closeRegister() {
    if (createEquipment.isPending) return;
    createEquipment.reset();
    setRegistering(false);
  }

  function submitEquipmentCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    createEquipment.mutate(equipmentPayload(createDraft));
  }

  function startEquipmentEdit() {
    const current = selectedDetail.data ?? selected;
    if (!current) return;
    updateEquipment.reset();
    setSelected(current);
    setEditDraft({
      brand: current.brand ?? "",
      calibration_date: current.calibration_date ?? "",
      calibration_provider: current.calibration_provider ?? current.laboratory ?? "",
      calibration_service: current.calibration_service ?? "",
      certificate_number: current.certificate_number ?? "",
      equipment_name: current.equipment_name,
      is_active: current.is_active,
      model: current.model ?? "",
      next_calibration_date: current.next_calibration_date ?? "",
      owner_name: current.owner_name ?? "",
      ownership_type: current.ownership_type,
      responsible_advisor_id: current.responsible_advisor_id ?? "",
      serial_number: current.serial_number,
    });
  }

  function updateEditDraft(field: keyof EquipmentEditDraft, value: string | boolean) {
    setEditDraft((current) => current ? { ...current, [field]: value } : current);
  }

  function closeEquipment() {
    if (editDraft && !window.confirm("Hay cambios sin guardar. ¿Desea descartarlos?")) return;
    updateEquipment.reset();
    setEditDraft(null);
    setSelected(null);
  }

  function submitEquipmentEdit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !editDraft) return;
    updateEquipment.mutate({
      equipmentId: selected.id,
      payload: {
        ...equipmentPayload(editDraft),
        expected_version: selected.version,
      },
    });
  }

  return (
    <div className="stack-xl">
      <div className="page-heading">
        <div><span className="eyebrow">Inventario y metrología</span><h1>Inventario de equipos</h1><p>Identifique la custodia, el proveedor y la vigencia de calibración de cada equipo.</p></div>
        <div className="heading-actions"><span className="result-count">{items.length} {items.length === 1 ? "equipo" : "equipos"}</span>{canManage && <button type="button" className="primary-button" onClick={openRegister}><Icon name="plus" />Registrar equipo</button>}</div>
      </div>

      {summary.isLoading ? <Loading /> : summary.error ? <div className="alert alert-error summary-error" role="alert"><Icon name="warning" /><span>No fue posible cargar el resumen de calibraciones. <button type="button" className="link-button" onClick={() => void summary.refetch()}>Reintentar</button></span></div> : totals && <section className="metrics equipment-metrics" aria-label="Resumen de calibraciones">
        <article><span>Calibraciones vencidas</span><strong>{totals.overdue}</strong><small>Requieren gestión inmediata</small></article>
        <article><span>Próxima semana</span><strong>{totals.one_week}</strong><small>Vencen dentro de 7 días</small></article>
        <article><span>Próximo mes</span><strong>{totals.one_month}</strong><small>Según la regla del servidor</small></article>
        <article><span>Próximos 2 meses</span><strong>{totals.two_months}</strong><small>Alerta preventiva configurada</small></article>
        <article><span>Sin fecha próxima</span><strong>{totals.missing_date}</strong><small>Requieren completar el dato</small></article>
      </section>}

      <section className="panel no-padding equipment-catalog">
        <div className="equipment-toolbar">
          <div className="equipment-tabs" role="tablist" aria-label="Ubicación o custodia"><button type="button" role="tab" aria-selected={ownershipType === "OCA"} className={ownershipType === "OCA" ? "active" : ""} onClick={() => changeOwnership("OCA")}>Equipos OCA</button><button type="button" role="tab" aria-selected={ownershipType === "FREELANCE"} className={ownershipType === "FREELANCE" ? "active" : ""} onClick={() => changeOwnership("FREELANCE")}>Con higienista</button></div>
          <label className="search-field"><span>Buscar equipo</span><span className="input-with-icon"><Icon name="search" /><input type="search" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Nombre, marca, modelo o serial" /></span></label>
        </div>
        <div className="inventory-filters" aria-label="Filtros del inventario">
          {ownershipType === "FREELANCE" && <><label><span>Responsable</span><SearchableSelect value={owner} onChange={(event) => { setOwner(event.target.value); setPage(1); }}><option value="">Todos</option>{owners.map((value) => <option key={value}>{value}</option>)}</SearchableSelect></label><label><span>Equipo</span><SearchableSelect value={equipmentName} onChange={(event) => { setEquipmentName(event.target.value); setPage(1); }}><option value="">Todos</option>{equipmentNames.map((value) => <option key={value}>{value}</option>)}</SearchableSelect></label></>}
          {ownershipType === "OCA" && <label><span>Proveedor de calibración</span><SearchableSelect value={provider} onChange={(event) => { setProvider(event.target.value); setPage(1); }}><option value="">Todos</option>{providers.map((value) => <option key={value}>{value}</option>)}</SearchableSelect></label>}
          <label><span>Estado de calibración</span><SearchableSelect value={calibrationState} onChange={(event) => { setCalibrationState(event.target.value); setPage(1); }}><option value="">Todos</option><option value="OVERDUE">Vencida</option><option value="ONE_WEEK">Vence en una semana</option><option value="ONE_MONTH">Vence en un mes</option><option value="TWO_MONTHS">Vence en dos meses</option><option value="CURRENT">Vigente</option><option value="NO_DATE">Sin fecha</option></SearchableSelect></label>
          {(search || owner || provider || equipmentName || calibrationState) && <button type="button" className="secondary-button clear-filter-button" onClick={clearFilters}><Icon name="filter" />Limpiar filtros</button>}
        </div>

        {query.isLoading ? <Loading /> : query.error ? (
          <div className="error-state" role="alert"><Icon name="warning" /><strong>No fue posible cargar el inventario</strong><span>{query.error.message}</span><button type="button" className="secondary-button" onClick={() => void query.refetch()}>Reintentar</button></div>
        ) : visible.length ? (
          <div className="table-scroll"><table><thead><tr><th>Equipo</th><th>Marca y modelo</th><th>{ownershipType === "FREELANCE" ? "Responsable / dueño del equipo" : "Ubicación / responsable"}</th><th>Proveedor de calibración</th><th>Próxima calibración</th><th>Estado operativo</th><th>Calibración</th><th><span className="sr-only">Acciones</span></th></tr></thead><tbody>{visible.map((item) => (
            <tr key={item.id}>
              <td><strong>{item.equipment_name}</strong><small>Serial: {item.serial_number}</small></td>
              <td>{item.brand ?? "Sin marca"}<small>{item.model ?? "Sin modelo"}</small></td>
              <td>{item.ownership_type === "FREELANCE" ? <><strong>{item.owner_name ?? "Responsable sin informar"}</strong><small>Responsable o dueño</small></> : <><strong>{custody(item)}</strong><small>{item.owner_name ?? "Responsable sin informar"}</small></>}</td>
              <td>{item.laboratory ?? "Sin información"}<small>{item.calibration_service ?? "Servicio sin registrar"}</small></td>
              <td>{colombianDate(item.next_calibration_date)}<small>{dueDetail(item)}</small></td>
              <td><Badge value={item.is_active ? "Activo" : "Inactivo"} tone={item.is_active ? "success" : "neutral"} /></td>
              <td><AlertBadge item={item} /></td>
              <td className="table-actions"><button type="button" className="icon-button" aria-label={`Ver detalle de ${item.equipment_name}`} title="Ver detalle" onClick={() => openEquipment(item)}><Icon name="eye" /></button></td>
            </tr>
          ))}</tbody></table></div>
        ) : (
          <div className="empty-state rich-empty"><Icon name="equipment" /><strong>{allItems.length ? "No hay equipos que coincidan" : "No hay equipos en esta ubicación"}</strong><span>{allItems.length ? "Cambie los filtros para ampliar los resultados." : "Registre el primer equipo para iniciar el inventario."}</span>{allItems.length > 0 ? <button type="button" className="secondary-button" onClick={clearFilters}>Limpiar filtros</button> : canManage && <button type="button" className="secondary-button" onClick={openRegister}>Registrar equipo</button>}</div>
        )}
        {items.length > PAGE_SIZE && <div className="pagination"><span>Página {page} de {pages}</span><button type="button" aria-label="Página anterior" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}><Icon name="chevron-left" /></button><button type="button" aria-label="Página siguiente" disabled={page >= pages} onClick={() => setPage((value) => value + 1)}><Icon name="chevron-right" /></button></div>}
      </section>

      {notifications.length > 0 && <section className="panel stack-lg">
        <div className="section-heading"><div><span className="eyebrow">Resultados visibles</span><h2>Alertas de calibración</h2></div><Badge value={`${notifications.length} ${notifications.length === 1 ? "alerta" : "alertas"}`} tone="warning" /></div>
        <div className="calibration-alert-list">{notifications.slice(0, 6).map((item) => <article key={item.id}><div><strong>{item.equipment_name}</strong><small>{item.serial_number} · {colombianDate(item.next_calibration_date)}</small></div><div><AlertBadge item={item} /><small>{dueDetail(item)}</small></div></article>)}</div>
      </section>}

      <SidePanel open={Boolean(activeEquipment)} onClose={closeEquipment} title={activeEquipment?.equipment_name ?? "Detalle del equipo"} subtitle={editDraft ? "Edición de la información registrada" : activeEquipment ? `Serial ${activeEquipment.serial_number}` : undefined} footer={activeEquipment && (editDraft ? <><span className="panel-limit-note"><Icon name="info" />Los cambios se validan antes de guardarse.</span><div className="button-row form-actions"><button type="button" className="secondary-button" disabled={updateEquipment.isPending} onClick={() => { updateEquipment.reset(); setEditDraft(null); }}>Cancelar</button><button type="submit" form="equipment-edit-form" className="primary-button" disabled={updateEquipment.isPending}><Icon name="check" />{updateEquipment.isPending ? "Guardando…" : "Guardar cambios"}</button></div></> : <><span className="panel-limit-note"><Icon name="info" />{selectedDetail.isFetching ? "Actualizando ficha…" : `Versión ${activeEquipment.version}`}</span>{canManage && <button type="button" className="primary-button" disabled={selectedDetail.isFetching} onClick={startEquipmentEdit}><Icon name="edit" />Editar información</button>}</>)}>
        {activeEquipment && (editDraft ? <form id="equipment-edit-form" className="drawer-form panel-edit-form" onSubmit={submitEquipmentEdit}>
          {updateEquipment.error && <div className="alert alert-error contract-alert" role="alert"><Icon name="warning" /><div><strong>No fue posible guardar los cambios</strong><span>{updateEquipment.error.message}</span></div></div>}
          <fieldset><legend>Identificación y datos técnicos</legend><div className="form-grid"><label className="span-2">Nombre del equipo<input required value={editDraft.equipment_name} onChange={(event) => updateEditDraft("equipment_name", event.target.value)} /></label><label>Serial<input required value={editDraft.serial_number} onChange={(event) => updateEditDraft("serial_number", event.target.value)} /></label><label>Marca<input value={editDraft.brand} onChange={(event) => updateEditDraft("brand", event.target.value)} /></label><label className="span-2">Modelo<input value={editDraft.model} onChange={(event) => updateEditDraft("model", event.target.value)} /></label></div></fieldset>
          <fieldset><legend>Custodia y operación</legend><div className="form-grid"><label>Tipo de custodia<SearchableSelect value={editDraft.ownership_type} onChange={(event) => { const value = event.target.value as "OCA" | "FREELANCE"; setEditDraft((current) => current ? { ...current, ownership_type: value, owner_name: "", responsible_advisor_id: value === "OCA" ? "" : current.responsible_advisor_id } : current); }}><option value="OCA">OCA</option><option value="FREELANCE">Con higienista</option></SearchableSelect></label><label>Estado operativo<SearchableSelect value={editDraft.is_active ? "active" : "inactive"} onChange={(event) => updateEditDraft("is_active", event.target.value === "active")}><option value="active">Activo</option><option value="inactive">Inactivo</option></SearchableSelect></label>{editDraft.ownership_type === "OCA" ? <label className="span-2">Responsable OCA<input value={editDraft.owner_name} onChange={(event) => updateEditDraft("owner_name", event.target.value)} placeholder="Nombre del responsable en OCA" /></label> : <label className="span-2">Responsable / dueño del equipo<SearchableSelect required value={editDraft.responsible_advisor_id} onChange={(event) => updateEditDraft("responsible_advisor_id", event.target.value)}><option value="">Seleccione un asesor</option>{(advisors.data ?? []).filter((advisor) => advisor.is_active).map((advisor) => <option key={advisor.id} value={advisor.id}>{advisor.full_name}</option>)}</SearchableSelect>{advisors.isLoading && <small>Cargando asesores…</small>}{advisors.error && <small className="field-error-message">No fue posible cargar los asesores disponibles.</small>}</label>}</div></fieldset>
          <fieldset><legend>Calibración</legend><div className="form-grid"><label className="span-2">Proveedor de calibración<input value={editDraft.calibration_provider} onChange={(event) => updateEditDraft("calibration_provider", event.target.value)} /></label><label>Servicio<input value={editDraft.calibration_service} onChange={(event) => updateEditDraft("calibration_service", event.target.value)} /></label><label>Número de certificado<input value={editDraft.certificate_number} onChange={(event) => updateEditDraft("certificate_number", event.target.value)} /></label><label>Última calibración<input type="date" value={editDraft.calibration_date} onChange={(event) => updateEditDraft("calibration_date", event.target.value)} /></label><label>Próxima calibración<input type="date" value={editDraft.next_calibration_date} onChange={(event) => updateEditDraft("next_calibration_date", event.target.value)} /></label></div></fieldset>
        </form> : <div className="detail-sections">
          <section><div className="detail-section-heading"><Icon name="equipment" /><div><h3>Identificación y datos técnicos</h3><p>Información propia del equipo</p></div></div><dl className="detail-list"><DetailItem label="Equipo" value={activeEquipment.equipment_name} /><DetailItem label="Serial" value={activeEquipment.serial_number} /><DetailItem label="Marca" value={activeEquipment.brand} /><DetailItem label="Modelo" value={activeEquipment.model} /></dl></section>
          <section><div className="detail-section-heading"><Icon name="location" /><div><h3>{activeEquipment.ownership_type === "OCA" ? "Ubicación y responsable" : "Responsable y propiedad"}</h3><p>Custodia registrada</p></div></div><dl className="detail-list">{activeEquipment.ownership_type === "OCA" && <DetailItem label="Ubicación" value="OCA" />}<DetailItem label={activeEquipment.ownership_type === "OCA" ? "Responsable OCA" : "Responsable / dueño del equipo"} value={activeEquipment.owner_name} /><DetailItem label="Estado operativo" value={activeEquipment.is_active ? "Activo" : "Inactivo"} /></dl></section>
          <section><div className="detail-section-heading"><Icon name="calendar" /><div><h3>Calibración</h3><p>Proveedor, servicio y vigencia</p></div></div><div className="detail-status-row"><AlertBadge item={activeEquipment} /><span>{dueDetail(activeEquipment)}</span></div><dl className="detail-list"><DetailItem label="Proveedor de calibración" value={activeEquipment.calibration_provider ?? activeEquipment.laboratory} /><DetailItem label="Servicio" value={activeEquipment.calibration_service} /><DetailItem label="Certificado" value={activeEquipment.certificate_number} /><DetailItem label="Última calibración" value={activeEquipment.calibration_date ? colombianDate(activeEquipment.calibration_date) : null} /><DetailItem label="Próxima calibración" value={activeEquipment.next_calibration_date ? colombianDate(activeEquipment.next_calibration_date) : null} /></dl></section>
        </div>)}
      </SidePanel>

      <SidePanel open={registering} onClose={closeRegister} title="Registrar equipo" subtitle="Cree un equipo directamente en el inventario" footer={<><span className="panel-limit-note"><Icon name="info" />El serial debe ser único dentro del proyecto.</span><button type="submit" form="equipment-create-form" className="primary-button" disabled={createEquipment.isPending}><Icon name="check" />{createEquipment.isPending ? "Guardando…" : "Guardar equipo"}</button></>}>
        <form id="equipment-create-form" className="drawer-form panel-edit-form" onSubmit={submitEquipmentCreate}>
          {createEquipment.error && <div className="alert alert-error contract-alert" role="alert"><Icon name="warning" /><div><strong>No fue posible registrar el equipo</strong><span>{createEquipment.error.message}</span></div></div>}
          <fieldset><legend>Identificación y datos técnicos</legend><div className="form-grid"><label className="span-2">Nombre del equipo<input required value={createDraft.equipment_name} onChange={(event) => updateCreateDraft("equipment_name", event.target.value)} /></label><label>Serial<input required value={createDraft.serial_number} onChange={(event) => updateCreateDraft("serial_number", event.target.value)} /></label><label>Marca<input value={createDraft.brand} onChange={(event) => updateCreateDraft("brand", event.target.value)} /></label><label className="span-2">Modelo<input value={createDraft.model} onChange={(event) => updateCreateDraft("model", event.target.value)} /></label></div></fieldset>
          <fieldset><legend>Custodia y operación</legend><div className="form-grid"><label>Tipo de custodia<SearchableSelect value={createDraft.ownership_type} onChange={(event) => { const value = event.target.value as "OCA" | "FREELANCE"; setCreateDraft((current) => ({ ...current, ownership_type: value, owner_name: "", responsible_advisor_id: "" })); }}><option value="OCA">OCA</option><option value="FREELANCE">Con higienista</option></SearchableSelect></label><label>Estado operativo<SearchableSelect value={createDraft.is_active ? "active" : "inactive"} onChange={(event) => updateCreateDraft("is_active", event.target.value === "active")}><option value="active">Activo</option><option value="inactive">Inactivo</option></SearchableSelect></label>{createDraft.ownership_type === "OCA" ? <label className="span-2">Responsable OCA<input value={createDraft.owner_name} onChange={(event) => updateCreateDraft("owner_name", event.target.value)} placeholder="Nombre del responsable en OCA" /></label> : <label className="span-2">Responsable / dueño del equipo<SearchableSelect required value={createDraft.responsible_advisor_id} onChange={(event) => updateCreateDraft("responsible_advisor_id", event.target.value)}><option value="">Seleccione un asesor</option>{(advisors.data ?? []).filter((advisor) => advisor.is_active).map((advisor) => <option key={advisor.id} value={advisor.id}>{advisor.full_name}</option>)}</SearchableSelect>{advisors.isLoading && <small>Cargando asesores…</small>}{advisors.error && <small className="field-error-message">No fue posible cargar los asesores disponibles.</small>}</label>}</div></fieldset>
          <fieldset><legend>Calibración</legend><div className="form-grid"><label className="span-2">Proveedor de calibración<input value={createDraft.calibration_provider} onChange={(event) => updateCreateDraft("calibration_provider", event.target.value)} /></label><label>Servicio<input value={createDraft.calibration_service} onChange={(event) => updateCreateDraft("calibration_service", event.target.value)} /></label><label>Número de certificado<input value={createDraft.certificate_number} onChange={(event) => updateCreateDraft("certificate_number", event.target.value)} /></label><label>Última calibración<input type="date" value={createDraft.calibration_date} onChange={(event) => updateCreateDraft("calibration_date", event.target.value)} /></label><label>Próxima calibración<input type="date" value={createDraft.next_calibration_date} onChange={(event) => updateCreateDraft("next_calibration_date", event.target.value)} /></label></div></fieldset>
        </form>
      </SidePanel>
    </div>
  );
}
