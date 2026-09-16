import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { Badge } from "./Badge";
import { Loading } from "./Loading";
import type { ActivityProcedure, Attachment, ClosureCheck, ProcedureTask } from "../types";

const statusOptions = [
  ["PENDING", "Pendiente"], ["IN_PROGRESS", "En curso"], ["COMPLETED", "Completado"],
  ["BLOCKED", "Bloqueado"], ["NOT_APPLICABLE", "No aplica"],
] as const;
const statusText: Record<string, string> = { PENDING: "Pendiente", IN_PROGRESS: "En curso", COMPLETED: "Completado", BLOCKED: "Bloqueado", NOT_APPLICABLE: "No aplica", MIGRATED: "Migrado" };
const statusTone = (status: string) => status === "COMPLETED" ? "success" : status === "BLOCKED" ? "danger" : status === "IN_PROGRESS" ? "blue" : status === "MIGRATED" ? "neutral" : "warning";

function TaskEditor({ activityId, projectId, token, task }: { activityId: string; projectId: string; token: string; task: ProcedureTask }) {
  const client = useQueryClient();
  const [status, setStatus] = useState(task.status);
  const [note, setNote] = useState(task.completion_note ?? "");
  const [evidence, setEvidence] = useState(task.evidence_summary ?? "");
  const [file, setFile] = useState<File | null>(null);
  const mutation = useMutation({
    mutationFn: async () => {
      let finalEvidence = evidence;
      if (file) {
        const body = new FormData(); body.append("entity_type", "PROCEDURE_TASK"); body.append("entity_id", task.id); body.append("file", file);
        const uploaded = await api<Attachment>(`/activities/${activityId}/attachments?project_id=${projectId}`, { method: "POST", body }, token);
        finalEvidence ||= `Archivo interno: ${uploaded.original_filename}`;
      }
      return api(`/activities/${activityId}/procedure/tasks/${task.id}?project_id=${projectId}`, { method: "PATCH", body: JSON.stringify({ status, completion_note: note || null, evidence_summary: finalEvidence || null, expected_version: task.version }) }, token);
    },
    onSuccess: async () => { await client.invalidateQueries({ queryKey: ["procedure", activityId] }); },
  });
  function submit(event: FormEvent) { event.preventDefault(); mutation.mutate(); }
  return (
    <details className="procedure-task">
      <summary><span className="task-sequence">{task.sequence}</span><span><strong>{task.action}</strong><small>Control {task.legacy_step_number} · {task.responsible_role}</small></span><Badge value={statusText[task.status] ?? task.status} tone={statusTone(task.status)} /></summary>
      <form className="task-editor" onSubmit={submit}>
        <p><strong>Criterio:</strong> {task.acceptance_criteria}</p>
        <p><strong>Resultado:</strong> {task.expected_result}</p>
        <label>Estado<select value={status} onChange={(event) => setStatus(event.target.value)}>{task.status === "MIGRATED" && <option value="MIGRATED" disabled>Migrado históricamente</option>}{statusOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Nota de gestión<textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Qué se verificó o cuál es la novedad" /></label>
        <label>Soporte registrado {task.evidence_required && <small>Obligatorio al completar</small>}<textarea rows={2} value={evidence} onChange={(event) => setEvidence(event.target.value)} placeholder="Documento, registro, acta o evidencia interna" /></label>
        <label>Archivo de soporte<input type="file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /><small>Se conserva en el almacenamiento interno del SIG.</small></label>
        {mutation.error && <div className="alert alert-error">{mutation.error.message}</div>}
        <div className="task-actions"><small>Ante novedad: {task.novelty_action}</small><button className="secondary-button compact-button" disabled={mutation.isPending}>Guardar control</button></div>
      </form>
    </details>
  );
}

function ClosureEditor({ activityId, projectId, token, check }: { activityId: string; projectId: string; token: string; check: ClosureCheck }) {
  const client = useQueryClient();
  const [status, setStatus] = useState(check.status);
  const [note, setNote] = useState(check.note ?? "");
  const [evidence, setEvidence] = useState(check.evidence_summary ?? "");
  const [file, setFile] = useState<File | null>(null);
  const mutation = useMutation({
    mutationFn: async () => {
      let finalEvidence = evidence;
      if (file) {
        const body = new FormData(); body.append("entity_type", "CLOSURE_CHECK"); body.append("entity_id", check.id); body.append("file", file);
        const uploaded = await api<Attachment>(`/activities/${activityId}/attachments?project_id=${projectId}`, { method: "POST", body }, token);
        finalEvidence ||= `Archivo interno: ${uploaded.original_filename}`;
      }
      return api(`/activities/${activityId}/procedure/closure/${check.id}?project_id=${projectId}`, { method: "PATCH", body: JSON.stringify({ status, note: note || null, evidence_summary: finalEvidence || null, expected_version: check.version }) }, token);
    },
    onSuccess: async () => { await client.invalidateQueries({ queryKey: ["procedure", activityId] }); },
  });
  return (
    <details className="procedure-task">
      <summary><span className="task-sequence">C{check.sequence}</span><span><strong>{check.name}</strong><small>{check.responsible_role}</small></span><Badge value={statusText[check.status] ?? check.status} tone={statusTone(check.status)} /></summary>
      <form className="task-editor" onSubmit={(event) => { event.preventDefault(); mutation.mutate(); }}>
        <p>{check.validation_required}</p><p><strong>Evidencia mínima:</strong> {check.minimum_evidence}</p>
        <label>Estado<select value={status} onChange={(event) => setStatus(event.target.value)}><option value="PENDING">Pendiente</option><option value="COMPLETED">Completado</option><option value="BLOCKED">Bloqueado</option><option value="NOT_APPLICABLE">No aplica</option></select></label>
        <label>Nota<textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} /></label>
        <label>Evidencia de cierre<textarea rows={2} value={evidence} onChange={(event) => setEvidence(event.target.value)} /></label>
        <label>Archivo de soporte<input type="file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /></label>
        {mutation.error && <div className="alert alert-error">{mutation.error.message}</div>}
        <div className="button-row"><button className="secondary-button compact-button" disabled={mutation.isPending}>Guardar criterio</button></div>
      </form>
    </details>
  );
}

export function ProcedurePanel({ activityId, projectId, token }: { activityId: string; projectId: string; token: string }) {
  const query = useQuery({ queryKey: ["procedure", activityId, projectId], queryFn: () => api<ActivityProcedure>(`/activities/${activityId}/procedure?project_id=${projectId}`, {}, token) });
  const attachments = useQuery({ queryKey: ["attachments", activityId, projectId], queryFn: () => api<Attachment[]>(`/activities/${activityId}/attachments?project_id=${projectId}`, {}, token) });
  if (query.isLoading) return <section className="panel"><Loading /></section>;
  if (query.error || !query.data) return <div className="alert alert-error">{query.error?.message ?? "No fue posible abrir el procedimiento"}</div>;
  const procedure = query.data;
  const visiblePhases = procedure.phases.filter((phase) => !["RECEPTION_VALIDATION", "INTERNAL_RECORDS"].includes(phase.code));
  return (
    <section className="panel procedure-panel">
      <div className="section-heading"><div><span className="eyebrow">Procedimiento operativo v{procedure.procedure_version}</span><h2>Ruta integral de la actividad</h2></div><strong>{procedure.completed}/{procedure.total} · {procedure.progress_percent}%</strong></div>
      {attachments.data?.filter((item) => item.entity_type === "ACTIVITY" && item.media_type === "application/pdf").map((item) => <div className="support-banner" key={item.id}><span aria-hidden="true">PDF</span><div><strong>Soporte de ALISSTA registrado</strong><small>{item.original_filename} · {Math.max(1, Math.round(item.size_bytes / 1024))} KB</small></div><Badge value="Validación consolidada" tone="success" /></div>)}
      <div className="progress-track"><i style={{ width: `${procedure.progress_percent}%` }} /></div>
      <div className="procedure-phases">{visiblePhases.map((phase, index) => <details className="procedure-phase" key={phase.code} open={index === 0}><summary><span className="phase-index">{phase.order}</span><span><strong>{phase.name}</strong><small>{phase.completed} de {phase.total} controles terminados</small></span><span>{phase.progress_percent}%</span></summary><div className="phase-tasks">{phase.tasks.map((task) => <TaskEditor key={task.id} activityId={activityId} projectId={projectId} token={token} task={task} />)}</div></details>)}</div>
      <details className="procedure-phase closure-phase"><summary><span className="phase-index">✓</span><span><strong>Criterios formales de cierre</strong><small>{procedure.closure_checks.filter((item) => ["COMPLETED", "NOT_APPLICABLE"].includes(item.status)).length} de {procedure.closure_checks.length} verificados</small></span></summary><div className="phase-tasks">{procedure.closure_checks.map((check) => <ClosureEditor key={check.id} activityId={activityId} projectId={projectId} token={token} check={check} />)}</div></details>
    </section>
  );
}
