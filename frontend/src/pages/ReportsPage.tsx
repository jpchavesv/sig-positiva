import { SearchableSelect } from "../components/SearchableSelect";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api, queryString } from "../api";
import { useAuth } from "../auth";
import { Badge } from "../components/Badge";
import { Loading } from "../components/Loading";
import { MetricCard } from "../components/MetricCard";
import { colombianDate } from "../format";
import { reportAlertLabels, reportDeliveryLabels, reportStatusLabels } from "../reports";
import type { ReportPage } from "../types";

export function ReportsPage() {
  const { session, projectId } = useAuth();
  const permissions = session?.projects.find((p) => p.id === projectId)?.permission_codes ?? [];
  const allowed = permissions.includes("report.read");
  const [search, setSearch] = useState(""); const [status, setStatus] = useState(""); const [delivery, setDelivery] = useState("");
  const [alert, setAlert] = useState(""); const [page, setPage] = useState(1);
  const params = queryString({ project_id: projectId ?? undefined, search, quality_status: status, delivery_status: delivery, alert, page });
  const query = useQuery({ queryKey: ["reports", params], queryFn: () => api<ReportPage>(`/reports?${params}`, {}, session!.access_token), enabled: Boolean(projectId && allowed), refetchInterval: 60000 });
  if (!allowed) return <div className="alert alert-warning">No tiene permiso para consultar informes.</div>;
  const summary = query.data?.summary;
  return <div className="stack-xl">
    <div className="page-heading"><div><span className="eyebrow">Entrega y control de calidad</span><h1>Seguimiento de informes</h1><p>Un informe por actividad ejecutada. Alerta al día 3 y vencimiento al día 5 calendario.</p></div><span className="result-count">{query.data?.total ?? 0} informes</span></div>
    {summary && <><section className="stack" aria-label="Indicadores de entrega"><h2>Entrega de informes</h2><div className="report-metrics"><MetricCard label="Pendientes de entrega" value={summary.pending_delivery} tone="blue" /><MetricCard label="Alerta día 3" value={summary.warning} tone="warning" /><MetricCard label="Vencen hoy" value={summary.due_today} tone="warning" /><MetricCard label="Vencidos" value={summary.overdue} tone="danger" /></div></section><section className="stack" aria-label="Indicadores de calidad"><h2>Revisión de calidad</h2><div className="report-metrics"><MetricCard label="Por revisar calidad" value={summary.quality_pending} tone="blue" /><MetricCard label="Requieren correcciones" value={summary.corrections ?? 0} tone="warning" /><MetricCard label="Calidad aprobada" value={summary.approved} tone="success" /></div></section></>}
    {Boolean(summary?.unknown_execution_date) && <div className="alert alert-warning" role="status">Hay {summary!.unknown_execution_date} informes sin fecha real de ejecución. Regístrela en la ficha para calcular sus alertas.</div>}
    <section className="panel filters">
      <label>Buscar<input placeholder="Empresa, OPS, código o profesional" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} /></label>
      <label>Entrega del informe<SearchableSelect value={delivery} onChange={(event) => { setDelivery(event.target.value); setPage(1); }}><option value="">Todas</option>{Object.entries(reportDeliveryLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</SearchableSelect></label>
      <label>Revisión de calidad<SearchableSelect value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">Todas</option>{Object.entries(reportStatusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</SearchableSelect></label>
      <label>Alerta de entrega<SearchableSelect value={alert} onChange={(e) => { setAlert(e.target.value); setPage(1); }}><option value="">Todas</option>{Object.entries(reportAlertLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</SearchableSelect></label>
    </section>
    <section className="panel no-padding">
      {query.isLoading ? <Loading /> : query.error ? <div className="alert alert-error">{query.error.message}</div> : <div className="table-scroll"><table><thead><tr><th>Actividad / empresa</th><th>Profesional</th><th>Ejecución</th><th>Alerta día 3</th><th>Vencimiento día 5</th><th>Entrega</th><th>Estado de entrega</th><th>Revisión de calidad</th><th>Acciones</th></tr></thead><tbody>{query.data?.items.map((report) => <tr key={report.id}><td><strong>{report.company_name}</strong><small className="cell-subtitle">{report.activity_code} · OPS {report.ops ?? "—"}</small></td><td>{report.advisor_name ?? "Sin asignar"}</td><td>{colombianDate(report.executed_on)}</td><td>{colombianDate(report.warning_on)}</td><td>{colombianDate(report.due_on)}</td><td>{colombianDate(report.delivered_on)}</td><td><div className="stack"><Badge value={reportAlertLabels[report.alert] ?? report.alert} tone={report.alert === "OVERDUE" ? "danger" : ["WARNING", "DUE_TODAY", "UNKNOWN_EXECUTION_DATE", "DELIVERED_LATE"].includes(report.alert) ? "warning" : "success"} /><span>{reportDeliveryLabels[report.delivery_status ?? (report.delivered_on ? "DELIVERED" : "PENDING_DELIVERY")]}</span></div></td><td><Badge value={reportStatusLabels[report.quality_status ?? report.status] ?? "Pendiente de revisión"} tone={(report.quality_status ?? report.status) === "APPROVED" ? "success" : (report.quality_status ?? report.status) === "CORRECTIONS_REQUIRED" ? "warning" : "blue"} /></td><td><Link className="table-link" to={`/informes/${report.id}`}>Ver detalle</Link></td></tr>)}</tbody></table>{query.data?.items.length === 0 && <p className="empty-state">Los informes aparecerán al registrar puntos ejecutados en una actividad.</p>}</div>}
      {query.data && query.data.pages > 1 && <div className="pagination"><button disabled={page <= 1} onClick={() => setPage(page - 1)}>Anterior</button><span>Página {page} de {query.data.pages}</span><button disabled={page >= query.data.pages} onClick={() => setPage(page + 1)}>Siguiente</button></div>}
    </section>
  </div>;
}
