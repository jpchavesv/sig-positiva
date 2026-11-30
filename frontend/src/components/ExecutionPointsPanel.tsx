import { SearchableSelect } from "./SearchableSelect";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { colombianDate } from "../format";
import { todayBogota } from "../reports";
import type { ActivityDetail, Advisor } from "../types";
import { Badge } from "./Badge";
import { Icon } from "./Icon";

const resolutionLabels: Record<string, string> = {
  PENDING_EXECUTION: "Pendiente de ejecución",
  PENDING_REVIEW: "Saldo pendiente por decidir",
  NOT_REQUIRED: "Ejecución completa",
  REASSIGNED: "Puntos reasignados",
  RELEASED: "Puntos liberados",
  LEGACY_COMPLETED: "Cierre histórico",
};

export function ExecutionPointsPanel({ activity, projectId, token, canReport, canResolve, canManage = false }: { activity: ActivityDetail; projectId: string; token: string; canReport: boolean; canResolve: boolean; canManage?: boolean }) {
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [editingResolution, setEditingResolution] = useState(false);
  const [authorizedPoints, setAuthorizedPoints] = useState(activity.authorized_points ?? "");
  const [executedPoints, setExecutedPoints] = useState(activity.executed_points ?? "");
  const [executedOn, setExecutedOn] = useState(activity.executed_on ?? todayBogota());
  const [executionReason, setExecutionReason] = useState("");
  const [editVersion, setEditVersion] = useState(activity.version);
  const [resolutionVersion, setResolutionVersion] = useState(activity.version);
  const [resolution, setResolution] = useState<"REASSIGNED" | "RELEASED">("REASSIGNED");
  const [targetAdvisorId, setTargetAdvisorId] = useState("");
  const [resolutionReason, setResolutionReason] = useState("");
  const executionOpen = ["SCHEDULED", "IN_EXECUTION", "EXECUTION_NOVELTY", "EXECUTED", "ACTA_PENDING"].includes(activity.workflow_stage);
  const closed = ["CLOSED", "POINTS_RELEASED"].includes(activity.workflow_stage);
  const canEdit = !closed && (canManage || (canReport && executionOpen));
  const needsResolution = activity.points_resolution_status === "PENDING_REVIEW";
  const canEditResolution = !closed && canResolve && Number(activity.pending_points) > 0;
  const draftBalance = authorizedPoints !== "" && executedPoints !== ""
    ? Number((Number(authorizedPoints) - Number(executedPoints)).toFixed(2))
    : null;
  const advisors = useQuery({
    queryKey: ["advisors", projectId],
    queryFn: () => api<Advisor[]>(`/advisors?project_id=${projectId}`, {}, token),
    enabled: editingResolution && canEditResolution,
  });
  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["activity", activity.id] });
    await client.invalidateQueries({ queryKey: ["activities"] });
    await client.invalidateQueries({ queryKey: ["dashboard"] });
    await client.invalidateQueries({ queryKey: ["reports"] });
    await client.invalidateQueries({ queryKey: ["report-summary"] });
  };
  const report = useMutation({
    mutationFn: () => api(`/activities/${activity.id}/execution-points?project_id=${projectId}`, {
      method: "PATCH",
      body: JSON.stringify({
        ...(canManage ? { authorized_points: Number(authorizedPoints) } : {}),
        executed_points: Number(executedPoints),
        executed_on: executedOn,
        reason: executionReason,
        expected_version: editVersion,
      }),
    }, token),
    onSuccess: async () => { await refresh(); setEditing(false); },
  });
  const resolve = useMutation({
    mutationFn: () => api(`/activities/${activity.id}/points-resolution?project_id=${projectId}`, {
      method: "POST",
      body: JSON.stringify({ resolution, target_advisor_id: resolution === "REASSIGNED" ? targetAdvisorId : null, reason: resolutionReason, expected_version: resolutionVersion }),
    }, token),
    onSuccess: async () => { await refresh(); setEditingResolution(false); },
  });
  function startEditing() {
    setAuthorizedPoints(activity.authorized_points ?? "");
    setExecutedPoints(activity.executed_points ?? "");
    setExecutedOn(activity.executed_on ?? todayBogota());
    setExecutionReason("");
    setEditVersion(activity.version);
    report.reset();
    setEditing(true);
  }
  function startResolutionEditing() {
    setResolution(activity.points_resolution_status === "RELEASED" ? "RELEASED" : "REASSIGNED");
    setTargetAdvisorId(activity.points_resolution_advisor_id ?? "");
    setResolutionReason("");
    setResolutionVersion(activity.version);
    resolve.reset();
    setEditingResolution(true);
  }
  function submitExecution(event: FormEvent) { event.preventDefault(); report.mutate(); }
  function submitResolution(event: FormEvent) { event.preventDefault(); resolve.mutate(); }
  return (
    <section className="panel stack-lg">
      <div className="section-heading">
        <div><span className="eyebrow">Ejecución y cierre</span><h2>Control de puntos</h2></div>
        <div className="heading-actions">
          <Badge value={resolutionLabels[activity.points_resolution_status] ?? activity.points_resolution_status} tone={needsResolution ? "warning" : "success"} />
          {canEdit && !editing && !editingResolution && <button type="button" className="secondary-button compact-button" onClick={startEditing}><Icon name="edit" />Editar control de puntos</button>}
        </div>
      </div>
      <div className="summary-grid">
        <div><span>Autorizados</span><strong>{activity.authorized_points ?? "—"}</strong></div>
        <div><span>Ejecutados</span><strong>{activity.executed_points ?? "—"}</strong></div>
        <div><span>Saldo</span><strong>{activity.pending_points ?? "—"}</strong></div>
        <div><span>Fecha real de ejecución</span><strong>{colombianDate(activity.executed_on)}</strong></div>
      </div>
      <p className="form-note">Al guardar puntos ejecutados, la actividad asignada pasa a “Ejecutada”. Las aprobaciones se registran en el checklist; si queda saldo, reasígnelo o libérelo antes de facturar o cerrar.</p>
      {canEdit && editing && (
        <form className="form-grid" onSubmit={submitExecution}>
          <label>Puntos autorizados<input required readOnly={!canManage} type="number" min="1" max="9999999999" step="1" value={authorizedPoints} onChange={(event) => setAuthorizedPoints(event.target.value)} /></label>
          <label>Puntos ejecutados<input required type="number" min="0" step="0.01" max={authorizedPoints || undefined} value={executedPoints} onChange={(event) => setExecutedPoints(event.target.value)} /></label>
          <label>Saldo calculado<input readOnly value={draftBalance ?? ""} /></label>
          <label>Fecha real de ejecución<input required={Number(executedPoints) > 0} type="date" max={todayBogota()} value={executedOn} onChange={(event) => setExecutedOn(event.target.value)} /></label>
          <label className="span-2">Soporte de la ejecución<textarea required minLength={3} maxLength={2000} rows={2} value={executionReason} onChange={(event) => setExecutionReason(event.target.value)} placeholder="Indique el motivo de la corrección y el soporte disponible" /></label>
          {activity.points_resolution_reason && <p className="form-note span-2">Si cambia las cantidades, deberá revisar nuevamente la decisión sobre el saldo.</p>}
          {report.error && <div className="alert alert-error span-2" role="alert">{report.error.message}</div>}
          <div className="button-row form-actions span-2">
            <button type="button" className="secondary-button" disabled={report.isPending} onClick={() => setEditing(false)}>Cancelar cambios</button>
            <button className="primary-button" disabled={report.isPending}>{report.isPending ? "Guardando…" : "Guardar control de puntos"}</button>
          </div>
        </form>
      )}
      {canEditResolution && !editing && !editingResolution && <div className="button-row"><button type="button" className="secondary-button" onClick={startResolutionEditing}>{needsResolution ? "Resolver saldo" : "Editar decisión del saldo"}</button></div>}
      {canEditResolution && editingResolution && (
        <form className="form-grid points-resolution-form" onSubmit={submitResolution}>
          <div className="form-section-title"><span className="eyebrow">Decisión del saldo</span><h3>Reasignar o liberar {activity.pending_points} puntos</h3></div>
          <label>Acción<select value={resolution} onChange={(event) => setResolution(event.target.value as "REASSIGNED" | "RELEASED")}><option value="REASSIGNED">Reasignar puntos</option><option value="RELEASED">Liberar puntos</option></select></label>
          {resolution === "REASSIGNED" && <label>Asesor destino<SearchableSelect required value={targetAdvisorId} onChange={(event) => setTargetAdvisorId(event.target.value)}><option value="">Seleccione…</option>{advisors.data?.map((advisor) => <option key={advisor.id} value={advisor.id}>{advisor.full_name}</option>)}</SearchableSelect></label>}
          {advisors.error && resolution === "REASSIGNED" && <div className="alert alert-error span-2" role="alert">No fue posible cargar los asesores. <button type="button" className="link-button" onClick={() => void advisors.refetch()}>Reintentar</button></div>}
          <label className="span-2">Motivo y soporte<textarea required minLength={3} maxLength={2000} rows={3} value={resolutionReason} onChange={(event) => setResolutionReason(event.target.value)} /></label>
          {resolve.error && <div className="alert alert-error span-2" role="alert">{resolve.error.message}</div>}
          <div className="button-row form-actions span-2">
            <button type="button" className="secondary-button" disabled={resolve.isPending} onClick={() => setEditingResolution(false)}>Cancelar decisión</button>
            <button className="primary-button" disabled={resolve.isPending}>{resolve.isPending ? "Guardando…" : resolution === "REASSIGNED" ? "Reasignar saldo" : "Liberar saldo"}</button>
          </div>
        </form>
      )}
      {closed && <p className="form-note">El control de puntos está cerrado.</p>}
      {activity.points_resolution_advisor_name && <small className="form-note">Asesor destino: {activity.points_resolution_advisor_name}</small>}
      {activity.points_resolution_reason && <small className="form-note">Última decisión: {activity.points_resolution_reason}</small>}
    </section>
  );
}
