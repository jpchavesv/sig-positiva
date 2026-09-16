import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge } from "../components/Badge";
import { AssignmentPanel } from "../components/AssignmentPanel";
import { Loading } from "../components/Loading";
import { ProcedurePanel } from "../components/ProcedurePanel";
import { colombianDate, cop, statusLabels } from "../format";
import type { ActivityDetail } from "../types";

export function ActivityDetailPage() {
  const { activityId } = useParams(); const { session, projectId } = useAuth(); const client = useQueryClient();
  const [target, setTarget] = useState(""); const [reason, setReason] = useState("");
  const query = useQuery({ queryKey: ["activity", activityId, projectId], queryFn: () => api<ActivityDetail>(`/activities/${activityId}?project_id=${projectId}`, {}, session!.access_token), enabled: Boolean(activityId && projectId) });
  const transition = useMutation({
    mutationFn: () => api(`/activities/${activityId}/transitions?project_id=${projectId}`, { method: "POST", body: JSON.stringify({ new_status: target, reason, expected_version: query.data!.version }) }, session!.access_token),
    onSuccess: async () => { setTarget(""); setReason(""); await client.invalidateQueries({ queryKey: ["activity", activityId] }); await client.invalidateQueries({ queryKey: ["dashboard"] }); await client.invalidateQueries({ queryKey: ["activities"] }); },
  });
  function submit(event: FormEvent) { event.preventDefault(); transition.mutate(); }
  if (query.isLoading) return <Loading />;
  if (query.error || !query.data) return <div className="alert alert-error">{query.error?.message ?? "No se encontró la actividad"}</div>;
  const activity = query.data;
  return (
    <div className="stack-xl">
      <div className="breadcrumbs"><Link to="/actividades">Actividades</Link><span>/</span><span>{activity.activity_code ?? "Sin código"}</span></div>
      <div className="page-heading detail-heading"><div><span className="eyebrow">{activity.legacy_ops ? `OPS ${activity.legacy_ops}` : "OPS sin registrar"}</span><h1>{activity.company_name}</h1><p>{activity.description ?? "Descripción pendiente"}</p></div><div className="heading-badges"><Badge value={statusLabels[activity.workflow_stage] ?? activity.workflow_stage} tone="blue" /><Badge value={activity.quality_status === "NEEDS_REVIEW" ? "Requiere revisión" : activity.quality_status} tone={activity.quality_status === "NEEDS_REVIEW" ? "warning" : "success"} /></div></div>
      <section className="detail-grid">
        <article className="panel"><span className="eyebrow">Datos operativos</span><dl><div><dt>Fecha objetivo</dt><dd>{colombianDate(activity.scheduled_date)}</dd></div><div><dt>Código de actividad</dt><dd>{activity.activity_code ?? "Sin asignar"}</dd></div><div><dt>Puntos autorizados</dt><dd>{activity.authorized_points ?? "Sin definir"}</dd></div><div><dt>OPS</dt><dd>{activity.legacy_ops ?? "Sin registrar"}</dd></div><div><dt>Nombre EIS</dt><dd>{activity.eis_legacy ?? "Sin registrar"}</dd></div><div><dt>ID externo</dt><dd>{activity.external_activity_id ?? "Pendiente de asignación"}</dd></div></dl></article>
        <article className="panel"><span className="eyebrow">Alcance y costos</span><dl><div><dt>Código</dt><dd><code>{activity.activity_code}</code></dd></div><div><dt>Puntos</dt><dd>{activity.authorized_points ?? "Sin dato"}</dd></div><div><dt>Ingreso snapshot</dt><dd>{activity.positive_income_snapshot ? cop.format(Number(activity.positive_income_snapshot)) : "Sin dato"}</dd></div><div><dt>Costo snapshot</dt><dd>{activity.oca_cost_snapshot ? cop.format(Number(activity.oca_cost_snapshot)) : "Sin dato"}</dd></div></dl></article>
        <article className="panel deadline-card"><span className="eyebrow">Plazo de informe</span><strong>{colombianDate(activity.legacy_upload_deadline)}</strong><p>{activity.deadline_metrics.status === "NO_APPROVED_RULE" ? "Plazo registrado. La regla oficial sigue pendiente de validación." : activity.deadline_metrics.overdue_days ? `${activity.deadline_metrics.overdue_days} días vencidos` : `${activity.deadline_metrics.remaining_days} días restantes`}</p><Badge value={activity.deadline_metrics.status === "NO_APPROVED_RULE" ? "Sin regla aprobada" : activity.deadline_metrics.status} tone="warning" /></article>
      </section>
      <AssignmentPanel activityId={activity.id} projectId={projectId!} token={session!.access_token} />
      <ProcedurePanel activityId={activity.id} projectId={projectId!} token={session!.access_token} />
      <section className="panel"><div className="section-heading"><div><span className="eyebrow">Control de calidad</span><h2>Validaciones de la actividad</h2></div><span>Gestionado dentro del SIG</span></div>{activity.issues.length ? <ul className="issue-list">{activity.issues.map((issue) => <li key={issue.id}><Badge value={issue.severity} tone={issue.severity === "ERROR" ? "danger" : "warning"} /><span><strong>{issue.message}</strong><small>{issue.code}</small></span></li>)}</ul> : <div className="empty-state">No hay incidencias de calidad asociadas.</div>}</section>
      <section className="two-column">
        <article className="panel"><div className="section-heading"><div><span className="eyebrow">Trazabilidad</span><h2>Línea de tiempo</h2></div></div><ol className="timeline">{[...activity.history].reverse().map((item) => <li key={item.id}><i /><div><strong>{statusLabels[item.new_status] ?? item.new_status}</strong><p>{item.reason}</p><small>{colombianDate(item.created_at)}</small></div></li>)}</ol></article>
        <article className="panel"><span className="eyebrow">Acción autorizada</span><h2>Cambiar estado</h2>{activity.allowed_transitions.length ? <form className="stack" onSubmit={submit}><label>Nuevo estado<select required value={target} onChange={(event) => setTarget(event.target.value)}><option value="">Seleccione…</option>{activity.allowed_transitions.map((status) => <option key={status} value={status}>{statusLabels[status] ?? status}</option>)}</select></label><label>Motivo<textarea required minLength={3} rows={4} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explique la decisión y el soporte disponible" /></label>{transition.error && <div className="alert alert-error">{transition.error.message}</div>}<button className="primary-button" disabled={transition.isPending}>{transition.isPending ? "Registrando…" : "Registrar transición"}</button><small className="form-note">Versión actual: {activity.version}. La operación registra historial y auditoría.</small></form> : <div className="empty-state">No hay transiciones disponibles desde este estado.</div>}</article>
      </section>
    </div>
  );
}
