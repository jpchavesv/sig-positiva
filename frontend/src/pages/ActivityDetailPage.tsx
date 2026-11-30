import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge } from "../components/Badge";
import { BackToList } from "../components/BackToList";
import { ActivityDocumentsPanel } from "../components/ActivityDocumentsPanel";
import { AssignmentPanel } from "../components/AssignmentPanel";
import { Loading } from "../components/Loading";
import { ExecutionPointsPanel } from "../components/ExecutionPointsPanel";
import { OperationalDataPanel } from "../components/OperationalDataPanel";
import { WorkflowActions } from "../components/WorkflowActions";
import { DeleteActivityDialog } from "../components/DeleteActivityDialog";
import { Icon } from "../components/Icon";
import { colombianDate, cop, statusLabels } from "../format";
import type { ActivityDetail } from "../types";

export function ActivityDetailPage() {
  const { activityId } = useParams(); const { session, projectId } = useAuth();
  const navigate = useNavigate();
  const [deleting, setDeleting] = useState(false);
  const query = useQuery({ queryKey: ["activity", activityId, projectId], queryFn: () => api<ActivityDetail>(`/activities/${activityId}?project_id=${projectId}`, {}, session!.access_token), enabled: Boolean(activityId && projectId) });
  if (query.isLoading) return <Loading />;
  if (query.error || !query.data) return <div className="stack"><BackToList to="/actividades" label="Volver al listado de actividades" /><div className="alert alert-error">{query.error?.message ?? "No se encontró la actividad"}</div></div>;
  const activity = query.data;
  const permissions = session?.projects.find((project) => project.id === projectId)?.permission_codes ?? [];
  const deleted = activity.workflow_stage === "DELETED";
  return (
    <div className="stack-xl">
      <BackToList to="/actividades" label="Volver al listado de actividades" />
      <div className="breadcrumbs"><Link to="/actividades">Actividades</Link><span>/</span><span>{activity.activity_code ?? "Sin código"}</span></div>
      <div className="page-heading detail-heading"><div><span className="eyebrow">{activity.legacy_ops ? `OPS ${activity.legacy_ops}` : "OPS sin registrar"}</span><h1>{activity.company_name}</h1><p>{activity.description ?? "Descripción pendiente"}</p></div><div className="heading-badges"><Badge value={statusLabels[activity.workflow_stage] ?? activity.workflow_stage} tone="blue" /></div></div>
      {!deleted && permissions.includes("activity.delete") && <div className="button-row"><button type="button" className="secondary-button danger-button" onClick={() => setDeleting(true)}><Icon name="trash" />Eliminar actividad</button></div>}
      {deleted && <div className="alert alert-warning" role="status">Esta actividad fue eliminada de la operación. La ficha se conserva para consultar su historial.</div>}
      <section className="detail-grid">
        <OperationalDataPanel activity={activity} projectId={projectId!} token={session!.access_token} canEdit={!deleted && permissions.includes("activity.manage")} />
        <article className="panel"><span className="eyebrow">Alcance y costos</span><dl><div><dt>Código</dt><dd><code>{activity.activity_code}</code></dd></div><div><dt>Puntos</dt><dd>{activity.authorized_points ?? "Sin dato"}</dd></div><div><dt>Ingreso snapshot</dt><dd>{activity.positive_income_snapshot ? cop.format(Number(activity.positive_income_snapshot)) : "Sin dato"}</dd></div><div><dt>Costo snapshot</dt><dd>{activity.oca_cost_snapshot ? cop.format(Number(activity.oca_cost_snapshot)) : "Sin dato"}</dd></div></dl></article>
        <article className="panel stack"><span className="eyebrow">Informe de la actividad</span><p>Alerta al día 3 y vencimiento al día 5 calendario desde la ejecución real.</p>{activity.report_id && permissions.includes("report.read") ? <Link className="secondary-button" to={`/informes/${activity.report_id}`}>Ver seguimiento del informe</Link> : <small>El seguimiento se crea al registrar la ejecución.</small>}</article>
      </section>
      {!deleted && <AssignmentPanel activityId={activity.id} projectId={projectId!} token={session!.access_token} />}
      {!deleted && <ExecutionPointsPanel key={activity.id} activity={activity} projectId={projectId!} token={session!.access_token} canReport={permissions.includes("activity.transition")} canResolve={permissions.includes("assignment.manage")} canManage={permissions.includes("activity.manage")} />}
      {!deleted && <WorkflowActions key={`${activity.id}:${activity.version}`} activity={activity} projectId={projectId!} token={session!.access_token} canTransition={permissions.includes("activity.transition")} />}
      {!deleted && permissions.includes("procedure.read") && <ActivityDocumentsPanel activityId={activity.id} projectId={projectId!} token={session!.access_token} />}
      <section>
        <article className="panel"><div className="section-heading"><div><span className="eyebrow">Trazabilidad</span><h2>Línea de tiempo</h2></div></div><ol className="timeline">{[...activity.history].reverse().map((item) => <li key={item.id}><i /><div><strong>{statusLabels[item.new_status] ?? item.new_status}</strong><p>{item.reason}</p><small>{colombianDate(item.created_at)}</small></div></li>)}</ol></article>
      </section>
      {deleting && <DeleteActivityDialog activity={activity} projectId={projectId!} token={session!.access_token} onClose={() => setDeleting(false)} onDeleted={() => navigate("/actividades")} />}
    </div>
  );
}
