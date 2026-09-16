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
  const locked = assignment !== null;
  const [form, setForm] = useState({ advisor_id: assignment?.advisor_id ?? "", external_activity_id: assignment?.external_activity_id ?? "", status: assignment?.status ?? "PROPOSED", uses_oca_equipment: assignment ? (assignment.uses_oca_equipment ? "YES" : "NO") : "", scheduled_start: assignment ? localInput(assignment.scheduled_start) : "", location: assignment?.location ?? "", notes: assignment?.notes ?? "" });
  const save = useMutation({
    mutationFn: () => api<Assignment>(`/activities/${activityId}/assignment?project_id=${projectId}`, { method: "PATCH", body: JSON.stringify({ ...form, uses_oca_equipment: form.uses_oca_equipment === "YES", scheduled_start: new Date(form.scheduled_start).toISOString(), notes: form.notes || null, expected_version: assignment?.version ?? null }) }, token),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: ["assignment", activityId] }); await client.invalidateQueries({ queryKey: ["activity", activityId] }); },
  });
  function submit(event: FormEvent) { event.preventDefault(); save.mutate(); }
  return (
    <form className="assignment-form" onSubmit={submit}>
        {locked && <div className="alert alert-success span-2" role="status">Asesor asignado</div>}
        <label>Asesor<select required disabled={locked} value={form.advisor_id} onChange={(event) => setForm({ ...form, advisor_id: event.target.value })}><option value="">Seleccione…</option>{advisors.map((advisor) => <option key={advisor.id} value={advisor.id}>{advisor.full_name} · {advisor.city ?? "Sin ciudad"}</option>)}</select></label>
        <label>Estado<select disabled={locked} value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })}><option value="PROPOSED">Propuesta</option><option value="ACCEPTED">Aceptada</option><option value="REJECTED">Rechazada</option><option value="CANCELLED">Cancelada</option></select></label>
        <label className="span-2">ID externo de actividad<input required={form.status === "ACCEPTED"} disabled={locked || !form.advisor_id} value={form.external_activity_id} onChange={(event) => setForm({ ...form, external_activity_id: event.target.value })} placeholder={form.advisor_id ? "Registre el ID asignado" : "Seleccione primero el higienista"} /><small>Se habilita únicamente después de seleccionar el higienista y es obligatorio al aceptar.</small></label>
        <label>Equipos OCA<select required disabled={locked} value={form.uses_oca_equipment} onChange={(event) => setForm({ ...form, uses_oca_equipment: event.target.value })}><option value="">Seleccione…</option><option value="YES">Sí</option><option value="NO">No</option></select><small>Define el escenario aplicable al costo del asesor.</small></label>
        <label>Inicio<input required disabled={locked} type="datetime-local" value={form.scheduled_start} onChange={(event) => setForm({ ...form, scheduled_start: event.target.value })} /></label>
        <label>Lugar<input required disabled={locked} value={form.location} onChange={(event) => setForm({ ...form, location: event.target.value })} /></label>
        <label className="span-2">Notas<textarea disabled={locked} rows={2} value={form.notes} onChange={(event) => setForm({ ...form, notes: event.target.value })} /></label>
        {save.error && <div className="alert alert-error span-2">{save.error.message}</div>}
        {!locked && <div className="button-row span-2"><button className="primary-button" disabled={save.isPending}>{save.isPending ? "Guardando…" : "Guardar asignación"}</button></div>}
      </form>
  );
}

export function AssignmentPanel({ activityId, projectId, token }: { activityId: string; projectId: string; token: string }) {
  const advisors = useQuery({ queryKey: ["advisors", projectId], queryFn: () => api<Advisor[]>(`/advisors?project_id=${projectId}`, {}, token) });
  const assignment = useQuery({ queryKey: ["assignment", activityId, projectId], queryFn: () => api<Assignment | null>(`/activities/${activityId}/assignment?project_id=${projectId}`, {}, token) });
  return <section className="panel"><div className="section-heading"><div><span className="eyebrow">Asignación interna</span><h2>Asesor y programación</h2></div>{assignment.data && <span>Versión {assignment.data.version}</span>}</div>{!advisors.data?.length ? <div className="empty-state">Registre asesores en “Equipo asesor” antes de programar.</div> : assignment.isLoading ? <div className="loading">Cargando programación…</div> : <AssignmentForm key={assignment.data?.version ?? "new"} activityId={activityId} projectId={projectId} token={token} advisors={advisors.data} assignment={assignment.data ?? null} />}</section>;
}
