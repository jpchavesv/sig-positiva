import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { Activity } from "../types";
import { SidePanel } from "./SidePanel";

export function DeleteActivityDialog({ activity, projectId, token, onClose, onDeleted }: { activity: Activity; projectId: string; token: string; onClose: () => void; onDeleted?: () => void }) {
  const client = useQueryClient();
  const [reason, setReason] = useState("");
  const remove = useMutation({
    mutationFn: () => api(`/activities/${activity.id}?project_id=${projectId}`, {
      method: "DELETE", body: JSON.stringify({ reason: reason.trim(), expected_version: activity.version }),
    }, token),
    onSuccess: async () => {
      onClose();
      onDeleted?.();
      client.removeQueries({ queryKey: ["activity", activity.id] });
      await client.invalidateQueries({ queryKey: ["activities"] });
      await client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
  function submit(event: FormEvent) { event.preventDefault(); remove.mutate(); }
  return (
    <SidePanel open title="Eliminar actividad" subtitle={`${activity.activity_code ?? "Sin código"} · ${activity.company_name}`} onClose={() => { if (!remove.isPending) onClose(); }} footer={<div className="button-row"><button type="button" className="secondary-button" disabled={remove.isPending} onClick={onClose}>Cancelar</button><button type="submit" form="delete-activity-form" className="primary-button delete-confirm-button" disabled={remove.isPending || reason.trim().length < 3}>{remove.isPending ? "Eliminando…" : "Confirmar eliminación"}</button></div>}>
      <div className="alert alert-warning">La actividad se retirará de la bandeja y del resumen. Su historial y documentos se conservarán para mantener la trazabilidad.</div>
      <form id="delete-activity-form" className="drawer-form" onSubmit={submit}><label>Motivo de eliminación<textarea required minLength={3} maxLength={2000} rows={4} value={reason} onChange={(event) => setReason(event.target.value)} /></label>{remove.error && <div className="alert alert-error" role="alert">{remove.error.message}</div>}</form>
    </SidePanel>
  );
}
