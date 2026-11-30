import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { colombianDate } from "../format";
import type { ActivityApproval, ActivityApprovalCode, ActivityApprovalsResponse, ActivityDetail } from "../types";
import { Badge } from "./Badge";

export function ApprovalChecklist({ activity, projectId, token, canEdit }: { activity: ActivityDetail; projectId: string; token: string; canEdit: boolean }) {
  const client = useQueryClient();
  const checks = activity.approvals ?? [];
  const completed = checks.filter((check) => check.completed).length;
  const closed = ["CLOSED", "POINTS_RELEASED", "CANCELLED", "DELETED"].includes(activity.workflow_stage);
  const executed = Number(activity.executed_points) > 0 && !["RECEIVED", "VALIDATION_PENDING", "READY_TO_ASSIGN", "ASSIGNMENT_IN_PROGRESS", "SCHEDULED"].includes(activity.workflow_stage);
  const save = useMutation({
    mutationFn: ({ code, completed }: { code: ActivityApprovalCode; completed: boolean }) => api<ActivityApprovalsResponse>(
      `/activities/${activity.id}/approvals/${code}?project_id=${projectId}`,
      { method: "PATCH", body: JSON.stringify({ completed, note: null, expected_version: activity.version }) }, token,
    ),
    onSuccess: async (result) => {
      client.setQueryData<ActivityDetail>(["activity", activity.id, projectId], (current) => current ? { ...current, ...result } : current);
      await client.invalidateQueries({ queryKey: ["activity", activity.id] });
      await client.invalidateQueries({ queryKey: ["activities"] });
      await client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
  function toggle(check: ActivityApproval) { save.mutate({ code: check.code, completed: !check.completed }); }
  return (
    <section className="approval-checklist stack" aria-label="Firma y aprobaciones">
      <div className="section-heading"><h2>Firmas y aprobaciones</h2><Badge value={`${completed}/3 completas`} tone={completed === 3 ? "success" : "warning"} /></div>
      <p className="form-note">Marque cada aprobación cuando la reciba. Las tres son obligatorias y pueden completarse en cualquier orden.</p>
      {checks.map((check) => <label key={check.code} className={`approval-check ${check.completed ? "is-complete" : ""}`}><input type="checkbox" checked={check.completed} disabled={!canEdit || closed || !executed || save.isPending} onChange={() => toggle(check)} /><span><strong>{check.label}</strong><small>{check.completed ? `Completada el ${colombianDate(check.completed_at)}` : "Pendiente"}</small></span></label>)}
      {!closed && !executed && <p className="form-note">Registre primero la ejecución en el control de puntos para habilitar las casillas.</p>}
      {save.isPending && <small role="status">Guardando aprobación…</small>}
      {save.error && <div className="alert alert-error" role="alert">{save.error.message}</div>}
    </section>
  );
}
