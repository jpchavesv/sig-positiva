import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { ActivityDetail } from "../types";
import { ApprovalChecklist } from "./ApprovalChecklist";
import { Badge } from "./Badge";

export function WorkflowActions({ activity, projectId, token, canTransition }: { activity: ActivityDetail; projectId: string; token: string; canTransition: boolean }) {
  const client = useQueryClient();
  const closed = ["CLOSED", "POINTS_RELEASED", "CANCELLED", "DELETED"].includes(activity.workflow_stage);
  const billed = activity.workflow_stage === "BILLED";
  const balanceResolved = Number(activity.executed_points) > 0 && ((activity.pending_points != null && Number(activity.pending_points) === 0) || ["REASSIGNED", "RELEASED"].includes(activity.points_resolution_status));
  const canBill = activity.all_approved && balanceResolved && activity.workflow_stage === "READY_TO_BILL";
  const action = useMutation({
    mutationFn: (newStatus: "BILLED" | "CLOSED") => api("/activities/" + activity.id + "/transitions?project_id=" + projectId, {
      method: "POST",
      body: JSON.stringify({ new_status: newStatus, reason: newStatus === "BILLED" ? "Facturación registrada con las tres aprobaciones completas" : "Cierre registrado con las tres aprobaciones completas", expected_version: activity.version }),
    }, token),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["activity", activity.id] });
      await client.invalidateQueries({ queryKey: ["activities"] });
      await client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
  return (
    <section className="panel stack-lg">
      <ApprovalChecklist activity={activity} projectId={projectId} token={token} canEdit={canTransition} />
      {!activity.all_approved && !closed && <p className="form-note">No se puede facturar hasta completar Firma cliente, Aprobación EIS y Aprobación laboratorio.</p>}
      {!balanceResolved && Number(activity.executed_points) > 0 && !closed && <p className="form-note">Resuelva también el saldo pendiente de puntos antes de facturar.</p>}
      {billed && <Badge value="Facturación registrada" tone="success" />}
      {activity.workflow_stage === "CLOSED" && <Badge value="Actividad cerrada" tone="success" />}
      {action.error && <div className="alert alert-error" role="alert">{action.error.message}</div>}
      {canTransition && !closed && <div className="button-row form-actions">{billed
        ? <button className="primary-button" disabled={!activity.all_approved || !balanceResolved || action.isPending} onClick={() => action.mutate("CLOSED")}>Cerrar actividad</button>
        : <button className="primary-button" disabled={!canBill || action.isPending} onClick={() => action.mutate("BILLED")}>{action.isPending ? "Registrando…" : "Registrar facturación"}</button>}</div>}
    </section>
  );
}
