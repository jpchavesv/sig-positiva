import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent, type MouseEvent } from "react";
import { Link, useParams } from "react-router";
import { api } from "../api";
import { useAuth } from "../auth";
import { BackToList } from "../components/BackToList";
import { Badge } from "../components/Badge";
import { Loading } from "../components/Loading";
import { ReportAuditForm } from "../components/ReportAuditForm";
import { DocumentActions } from "../components/DocumentActions";
import { colombianDate } from "../format";
import { reportAlertLabels, reportDeliveryLabels, reportStatusLabels, todayBogota } from "../reports";
import type { ReportDetail } from "../types";

export function ReportDetailPage() {
  const { reportId } = useParams(); const { session, projectId } = useAuth();
  const permissions = session?.projects.find((p) => p.id === projectId)?.permission_codes ?? [];
  const query = useQuery({
    queryKey: ["report", reportId, projectId],
    queryFn: () => api<ReportDetail>(`/reports/${reportId}?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId && reportId && permissions.includes("report.read")),
    refetchOnWindowFocus: false, refetchOnReconnect: false,
  });
  if (!permissions.includes("report.read")) return <div className="stack"><BackToList to="/informes" label="Volver al listado de informes" /><div className="alert alert-warning">No tiene permiso para consultar informes.</div></div>;
  if (query.isLoading) return <Loading />;
  if (query.error || !query.data) return <div className="stack"><BackToList to="/informes" label="Volver al listado de informes" /><div className="alert alert-error">{query.error?.message ?? "No se encontró el informe"}</div></div>;
  return <ReportWorkspace key={`${projectId}:${query.data.id}`} report={query.data} projectId={projectId!} token={session!.access_token} permissions={permissions} />;
}

function ReportWorkspace({ report, projectId, token, permissions }: { report: ReportDetail; projectId: string; token: string; permissions: string[] }) {
  const client = useQueryClient();
  const canManage = permissions.includes("report.manage"); const canReview = permissions.includes("report.review");
  const [deliveryDate, setDeliveryDate] = useState(report.delivered_on ?? todayBogota());
  const [deliveryReference, setDeliveryReference] = useState(report.delivery_reference ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [auditDirty, setAuditDirty] = useState(false);
  const [auditSnapshot, setAuditSnapshot] = useState(report);
  const [auditSaved, setAuditSaved] = useState(false);
  const auditReport = auditDirty ? auditSnapshot : report;
  const deliveryStatus = report.delivery_status ?? (report.delivered_on ? "DELIVERED" : "PENDING_DELIVERY");
  useEffect(() => {
    if (!auditDirty) return;
    function warn(event: BeforeUnloadEvent) { event.preventDefault(); event.returnValue = ""; }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [auditDirty]);
  const save = useMutation({
    mutationFn: ({ suffix, body, method = "POST" }: { suffix: string; body: object | FormData; method?: string }) => api<ReportDetail>(`/reports/${report.id}${suffix}?project_id=${projectId}`, { method, body: body instanceof FormData ? body : JSON.stringify({ ...body, expected_version: report.version }) }, token),
    onSuccess: async (next, variables) => {
      if (variables.suffix === "/checks") { setAuditDirty(false); setAuditSaved(true); }
      if (variables.suffix === "/documents") { setAuditDirty(false); setAuditSaved(false); setFile(null); }
      client.setQueryData(["report", report.id, projectId], next);
      await Promise.all([client.invalidateQueries({ queryKey: ["reports"] }), client.invalidateQueries({ queryKey: ["report-summary"] }), client.invalidateQueries({ queryKey: ["activity", report.activity_id] })]);
    },
  });
  function deliver(event: FormEvent) { event.preventDefault(); save.mutate({ suffix: "/delivery", body: { delivered_on: deliveryDate, reference: deliveryReference } }); }
  function upload(event: FormEvent) {
    event.preventDefault(); if (!file) return;
    const form = new FormData(); form.append("file", file); form.append("expected_version", String(report.version));
    save.mutate({ suffix: "/documents", body: form });
  }
  function confirmLeave(event: MouseEvent<HTMLAnchorElement>) {
    if (auditDirty && !window.confirm("Hay cambios de auditoría sin guardar. ¿Desea salir y descartarlos?")) event.preventDefault();
  }
  return <div className="stack-xl">
    <div className="detail-navigation"><BackToList to="/informes" label="Volver al listado de informes" onClick={confirmLeave} /><Link to={`/actividades/${report.activity_id}`} onClick={confirmLeave}>Ver actividad {report.activity_code}</Link></div>
    <div className="page-heading"><div><span className="eyebrow">Informe de la actividad · OPS {report.ops ?? "—"}</span><h1>{report.company_name}</h1><p>Profesional: {report.advisor_name ?? "Sin asignar"}</p></div><div className="heading-badges"><div><small>Entrega del informe</small><Badge value={reportDeliveryLabels[deliveryStatus]} tone={deliveryStatus === "DELIVERED" ? "success" : "warning"} /><Badge value={reportAlertLabels[report.alert]} tone={["OVERDUE", "DUE_TODAY", "WARNING", "UNKNOWN_EXECUTION_DATE", "DELIVERED_LATE"].includes(report.alert) ? "warning" : "success"} /></div><div><small>Revisión de calidad</small><Badge value={reportStatusLabels[report.quality_status ?? report.status] ?? "Pendiente de revisión"} tone="blue" /></div></div></div>
    <section className="panel"><div className="summary-grid"><div><span>Ejecución real</span><strong>{colombianDate(report.executed_on)}</strong></div><div><span>Alerta día 3</span><strong>{colombianDate(report.warning_on)}</strong></div><div><span>Vencimiento día 5</span><strong>{colombianDate(report.due_on)}</strong></div><div><span>Entrega registrada</span><strong>{colombianDate(report.delivered_on)}</strong></div></div><p className="form-note">Días calendario desde la ejecución. La entrega detiene las alertas; la auditoría del informe se registra abajo.</p>{!report.executed_on && <p className="form-note">Registre la fecha real en el control de puntos de la actividad para calcular el plazo.</p>}</section>
    <section className="panel stack-lg"><h2>Seguimiento de entrega del informe</h2>
      <p className="form-note">Registre la fecha real y la referencia de entrega. Puede adjuntar el PDF; las versiones anteriores se conservan.</p>
      <p className="form-note">Registrar o corregir la entrega no modifica la revisión de calidad ni sus cambios pendientes.</p>
      {canManage && <form className="form-grid" onSubmit={deliver}><label>Fecha de entrega<input type="date" required min={report.executed_on ?? undefined} max={todayBogota()} value={deliveryDate} disabled={save.isPending} onChange={(event) => setDeliveryDate(event.target.value)} /></label><label>Referencia o soporte de entrega<textarea required minLength={3} maxLength={2000} rows={2} placeholder="Correo, radicado o enlace del informe entregado" value={deliveryReference} disabled={save.isPending} onChange={(event) => setDeliveryReference(event.target.value)} /></label><div className="span-2"><button className="primary-button" disabled={save.isPending}>Registrar entrega</button></div></form>}
      {!canManage && <p>{report.delivery_reference ?? "Entrega sin registrar"}</p>}
      {canManage && <form className="button-row report-upload" onSubmit={upload}><label>Adjuntar versión del informe (PDF)<input type="file" accept="application/pdf,.pdf" required disabled={auditDirty || save.isPending} onChange={(event) => setFile(event.target.files?.[0] ?? null)} /></label><button className="secondary-button" disabled={!file || auditDirty || save.isPending}>Cargar PDF</button></form>}
      {report.attachments.length === 0 && <p className="form-note">Sin documentos adjuntos.</p>}
      {report.attachments.map((attachment, index) => <div className="section-heading" key={attachment.id}><span>{index === 0 ? "Última versión: " : "Versión anterior: "}{attachment.original_filename} · {colombianDate(attachment.created_at)}</span><DocumentActions path={`/reports/${report.id}/documents/${attachment.id}?project_id=${projectId}`} filename={attachment.original_filename} token={token} /></div>)}
    </section>
    {save.error && <div className="alert alert-error" role="alert">{save.error.message} Los cambios de auditoría siguen en el formulario. <button className="link-button" onClick={() => { if (!auditDirty || window.confirm("¿Descartar los cambios sin guardar y cargar la versión actual?")) { setAuditDirty(false); void client.invalidateQueries({ queryKey: ["report", report.id] }); } }}>Actualizar ficha</button></div>}
    {auditSaved && !auditDirty && <div className="alert alert-success" role="status">Auditoría guardada correctamente.</div>}
    <ReportAuditForm key={auditReport.quality_version ?? auditReport.version} report={auditReport} canReview={canReview} pending={save.isPending} onDirty={(dirty) => { if (dirty && !auditDirty) setAuditSnapshot(report); setAuditDirty(dirty); if (dirty) setAuditSaved(false); }} onSave={(draft) => save.mutate({ suffix: "/checks", method: "PATCH", body: { ...draft, expected_quality_version: auditReport.quality_version } })} />
    {report.issues.length > 0 && <section className="panel stack"><h2>Hallazgos de calidad del registro original</h2>{report.issues.map((issue) => <p key={issue.id}><Badge value={issue.severity} tone="warning" /> {issue.message}</p>)}</section>}
    <section className="panel"><h2>Historial del informe</h2><ol className="timeline">{report.history.map((history) => <li key={history.id}><i /><div><strong>{history.reason ?? "Actualización del informe"}</strong><small>{colombianDate(history.created_at)}</small></div></li>)}</ol></section>
  </div>;
}
