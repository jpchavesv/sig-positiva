import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "../api";
import { useAuth } from "../auth";
import { Loading } from "../components/Loading";
import { cop } from "../format";
import type { Dashboard } from "../types";

export function DashboardPage() {
  const { session, projectId } = useAuth();
  const query = useQuery({
    queryKey: ["dashboard", projectId],
    queryFn: () => api<Dashboard>(`/dashboard?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId),
  });
  if (query.isLoading) return <Loading />;
  if (query.error) return <div className="alert alert-error">{query.error.message}</div>;
  const data = query.data!;
  return (
    <div className="stack-xl">
      <div className="page-heading">
        <div><span className="eyebrow">Panorama operativo</span><h1>Resumen del contrato</h1><p>Conteos calculados con las actividades persistidas.</p></div>
        <Link className="primary-button" to="/actividades/nueva">Crear actividad</Link>
      </div>
      <section className="metrics dashboard-metrics">
        <article><span>Actividades</span><strong>{data.total_activities}</strong><small>Total en el proyecto</small></article>
        <article><span>Pendientes de validación</span><strong>{data.needs_review}</strong><small>Actividades que requieren gestión</small></article>
        <article><span>Avance del procedimiento</span><strong>{data.procedure_total ? Math.round(data.procedure_completed * 100 / data.procedure_total) : 0}%</strong><small>{data.procedure_completed} de {data.procedure_total} controles</small></article>
        <article><span>Controles bloqueados</span><strong>{data.blocked_controls}</strong><small>Novedades que requieren atención</small></article>
        <article><span>Valor total Positiva</span><strong>{cop.format(Number(data.positive_value_total))}</strong><small>Suma de las actividades registradas</small></article>
      </section>
      <section className="panel no-padding">
        <div className="list-heading"><div><span className="eyebrow">Autorizaciones</span><h2>Resumen por registro de autorización</h2></div><strong>{cop.format(Number(data.positive_value_total))}</strong></div>
        {data.authorization_summaries.length ? <div className="table-scroll"><table><thead><tr><th>Registro de autorización</th><th>Actividades</th><th>Valor Positiva</th></tr></thead><tbody>{data.authorization_summaries.map((item) => <tr key={item.authorization_record}><td><strong>{item.authorization_record}</strong></td><td>{item.activity_count}</td><td><strong>{cop.format(Number(item.positive_value_total))}</strong></td></tr>)}</tbody><tfoot><tr><th>Total</th><td><strong>{data.total_activities}</strong></td><td><strong>{cop.format(Number(data.positive_value_total))}</strong></td></tr></tfoot></table></div> : <div className="empty-state">Aún no hay registros de autorización para resumir.</div>}
      </section>
      <section className="panel">
        <div className="section-heading"><div><span className="eyebrow">Flujo</span><h2>Actividades por etapa</h2></div><Link to="/actividades">Abrir bandeja</Link></div>
        {data.stages.length ? (
          <div className="stage-list">
            {data.stages.map((stage) => (
              <div key={stage.code} className="stage-row">
                <span>{stage.label}</span><div className="stage-track"><i style={{ width: `${Math.max((stage.count / data.total_activities) * 100, 4)}%` }} /></div><strong>{stage.count}</strong>
              </div>
            ))}
          </div>
        ) : <div className="empty-state">Cree la primera actividad para iniciar la operación.</div>}
      </section>
      <section className="info-grid">
        <article><span className="info-index">A</span><h3>Registre en el SIG</h3><p>La programación se crea y mantiene directamente en el sistema.</p></article>
        <article><span className="info-index">B</span><h3>Siga el procedimiento</h3><p>Las 12 etapas y sus 94 controles acompañan cada actividad.</p></article>
        <article><span className="info-index">C</span><h3>Cierre con evidencia</h3><p>Las transiciones, soportes y 16 criterios quedan auditados.</p></article>
      </section>
    </div>
  );
}
