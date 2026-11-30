import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { Attachment } from "../types";
import { DocumentActions } from "./DocumentActions";

export function ActivityDocumentsPanel({ activityId, projectId, token }: { activityId: string; projectId: string; token: string }) {
  const query = useQuery({ queryKey: ["attachments", activityId, projectId], queryFn: () => api<Attachment[]>(`/activities/${activityId}/attachments?project_id=${projectId}`, {}, token) });
  return <section className="panel stack"><h2>Archivos de soporte</h2>{query.isLoading ? <p>Cargando soportes…</p> : query.error ? <div className="alert alert-error" role="alert">{query.error.message}</div> : !query.data?.length ? <p className="form-note">Sin archivos adjuntos.</p> : query.data.map((file) => <article key={file.id} className="support-file-row"><div><strong>{file.original_filename}</strong><small>{file.entity_type === "ACTIVITY" ? "Soporte de la actividad / ALISSTA" : "Soporte operativo"} · {Math.max(1, Math.round(file.size_bytes / 1024))} KB</small></div><DocumentActions path={`/activities/${activityId}/attachments/${file.id}?project_id=${projectId}`} filename={file.original_filename} token={token} /></article>)}</section>;
}
