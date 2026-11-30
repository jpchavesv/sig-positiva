import { SearchableSelect } from "./SearchableSelect";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { Advisor, Assignment } from "../types";

function localInput(value: string) {
  const date = new Date(value);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function AssignmentForm({ activityId, projectId, token, advisors, assignment }: { activityId: string; projectId: string; token: string; advisors: Advisor[]; assignment: Assignment | null }) {
  const client = useQueryClient();
  const [editing, setEditing] = useState(assignment === null);
  const locked = assignment !== null && !editing;
  const unassigned = ["CANCELLED", "REJECTED"].includes(assignment?.status ?? "");
  const [form, setForm] = useState({ advisor_id: assignment?.advisor_id ?? "", external_activity_id: assignment?.external_activity_id ?? "", status: assignment?.status ?? "ACCEPTED", uses_oca_equipment: assignment ? (assignment.uses_oca_equipment ? "YES" : "NO") : "", scheduled_start: assignment ? localInput(assignment.scheduled_start) : "", location: assignment?.location ?? "", notes: assignment?.notes ?? "" });
  const payload = (status = form.status) => ({ ...form, status, uses_oca_equipment: form.uses_oca_equipment === "YES", scheduled_start: new Date(form.scheduled_start).toISOString(), notes: form.notes || null, expected_version: assignment?.version ?? null });
  const refresh = async () => {
    setEditing(false);
    await client.invalidateQueries({ queryKey: ["assignment", activityId] });
    await client.invalidateQueries({ queryKey: ["activity", activityId] });
    await client.invalidateQueries({ queryKey: ["activities"] });
    await client.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const save = useMutation({
    mutationFn: () => api<Assignment>(`/activities/${activityId}/assignment?project_id=${projectId}`, { method: "PATCH", body: JSON.stringify(payload()) }, token),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: () => api<Assignment>(`/activities/${activityId}/assignment?project_id=${projectId}`, { method: "PATCH", body: JSON.stringify(payload("CANCELLED")) }, token),
    onSuccess: refresh,
  });
  function submit(event: FormEvent) { event.preventDefault(); save.mutate(); }
  function startEditing() {
    if (unassigned) {
      setForm({ ...form, advisor_id: "", external_activity_id: "", status: "ACCEPTED" });
    }
    setEditing(true);
  }
  return (
    <form className="assignment-form" onSubmit={submit}>
        {locked && <div className={`alert ${assignment?.status === "ACCEPTED" ? "alert-success" : "alert-warning"} span-2`} role="status">{unassigned ? "Asesor desasignado" : assignment?.status === "ACCEPTED" ? "Asesor asignado" : "Asignación en proceso: pendiente de aceptación"}</div>}
        <label>Asesor<SearchableSelect required disabled={locked} value={form.advisor_id} onChange={(event) => setForm({ ...form, advisor_id: event.target.value })}><option value="">Seleccione…</option>{advisors.map((advisor) => <option key={advisor.id} value={advisor.id}>{advisor.full_name} · {advisor.city ?? "Sin ciudad"}</option>)}</SearchableSelect></label>
        <label>Estado<select disabled={locked} value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })}><option value="PROPOSED">Propuesta: en proceso de asignación</option><option value="ACCEPTED">Aceptada: asignada al higienista</option><option value="REJECTED">Rechazada</option><option value="CANCELLED">Cancelada</option></select></label>
        {!locked && <p className="form-note span-2">Guardar la asignación aceptada actualiza automáticamente el estado de la actividad.</p>}
        <label className="span-2">ID externo de actividad<input required={form.status === "ACCEPTED"} disabled={locked || !form.advisor_id} value={form.external_activity_id} onChange={(event) => setForm({ ...form, external_activity_id: event.target.value })} placeholder={form.advisor_id ? "Registre el ID asignado" : "Seleccione primero el higienista"} /><small>Se habilita únicamente después de seleccionar el higienista y es obligatorio al aceptar.</small></label>
        <label>Equipos OCA<select required disabled={locked} value={form.uses_oca_equipment} onChange={(event) => setForm({ ...form, uses_oca_equipment: event.target.value })}><option value="">Seleccione…</option><option value="YES">Sí</option><option value="NO">No</option></select><small>Define el escenario aplicable al costo del asesor.</small></label>
        <label>Inicio<input required disabled={locked} type="datetime-local" value={form.scheduled_start} onChange={(event) => setForm({ ...form, scheduled_start: event.target.value })} /></label>
        <label>Lugar<input required disabled={locked} value={form.location} onChange={(event) => setForm({ ...form, location: event.target.value })} /></label>
        <label className="span-2">Notas<textarea disabled={locked} rows={2} value={form.notes} onChange={(event) => setForm({ ...form, notes: event.target.value })} /></label>
        {(save.error || remove.error) && <div className="alert alert-error span-2">{save.error?.message ?? remove.error?.message}</div>}
        {locked ? <div className="button-row form-actions span-2">{!unassigned && <button type="button" className="secondary-button danger-button" disabled={remove.isPending} onClick={() => remove.mutate()}>{remove.isPending ? "Desasignando…" : "Desasignar asesor"}</button>}<button type="button" className="secondary-button" onClick={startEditing}>{unassigned ? "Asignar nuevamente" : "Modificar asignación"}</button></div> : <div className="button-row form-actions span-2">{assignment && <button type="button" className="secondary-button" onClick={() => setEditing(false)}>Cancelar cambios</button>}<button className="primary-button" disabled={save.isPending}>{save.isPending ? "Guardando…" : assignment ? "Guardar cambios" : "Guardar asignación"}</button></div>}
      </form>
  );
}

export function AssignmentPanel({ activityId, projectId, token }: { activityId: string; projectId: string; token: string }) {
  const advisors = useQuery({ queryKey: ["advisors", projectId], queryFn: () => api<Advisor[]>(`/advisors?project_id=${projectId}`, {}, token) });
  const assignment = useQuery({ queryKey: ["assignment", activityId, projectId], queryFn: () => api<Assignment | null>(`/activities/${activityId}/assignment?project_id=${projectId}`, {}, token) });
  return <section className="panel"><div className="section-heading"><div><span className="eyebrow">Asignación interna</span><h2>Asesor y programación</h2></div>{assignment.data && <span>Versión {assignment.data.version}</span>}</div>{!advisors.data?.length ? <div className="empty-state">Registre asesores en “Equipo asesor” antes de programar.</div> : assignment.isLoading ? <div className="loading">Cargando programación…</div> : <AssignmentForm key={assignment.data?.version ?? "new"} activityId={activityId} projectId={projectId} token={token} advisors={advisors.data} assignment={assignment.data ?? null} />}</section>;
}
