import { SearchableSelect } from "./SearchableSelect";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { ActivityDetail, CatalogItem } from "../types";
import { Icon } from "./Icon";

export function OperationalDataPanel({ activity, projectId, token, canEdit }: { activity: ActivityDetail; projectId: string; token: string; canEdit: boolean }) {
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({
    activity_code: activity.activity_code ?? "",
    authorized_points: activity.authorized_points ?? "",
    ops: activity.legacy_ops ?? "",
    external_activity_number: activity.external_activity_number ?? "",
    eis_name: activity.eis_legacy ?? "",
    notes: activity.operational_notes ?? "",
  });
  const catalog = useQuery({
    queryKey: ["catalog", projectId],
    queryFn: () => api<CatalogItem[]>(`/catalog/activities?project_id=${projectId}`, {}, token),
    enabled: editing,
  });
  const save = useMutation({
    mutationFn: () => api(`/activities/${activity.id}/operational-data?project_id=${projectId}`, {
      method: "PATCH",
      body: JSON.stringify({
        ...form,
        authorized_points: Number(form.authorized_points),
        ops: form.ops || null,
        external_activity_number: form.external_activity_number || null,
        eis_name: form.eis_name || null,
        notes: form.notes || null,
        expected_version: activity.version,
      }),
    }, token),
    onSuccess: async () => {
      setEditing(false);
      await client.invalidateQueries({ queryKey: ["activity", activity.id] });
      await client.invalidateQueries({ queryKey: ["activities"] });
      await client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }
  if (!editing) {
    return <article className="panel"><div className="section-heading"><div><span className="eyebrow">Datos operativos</span><h2>Información editable</h2></div>{canEdit && <button type="button" className="secondary-button compact-button" onClick={() => setEditing(true)}><Icon name="edit" />Editar datos</button>}</div><dl><div><dt>Código de actividad</dt><dd>{activity.activity_code ?? "Sin asignar"}</dd></div><div><dt>Puntos autorizados</dt><dd>{activity.authorized_points ?? "Sin definir"}</dd></div><div><dt>OPS</dt><dd>{activity.legacy_ops ?? "Sin registrar"}</dd></div><div><dt>Número de actividad</dt><dd>{activity.external_activity_number ?? "Sin registrar"}</dd></div><div><dt>Nombre EIS</dt><dd>{activity.eis_legacy ?? "Sin registrar"}</dd></div><div><dt>Observaciones</dt><dd>{activity.operational_notes ?? "Sin observaciones"}</dd></div></dl></article>;
  }
  return <article className="panel"><div className="section-heading"><div><span className="eyebrow">Datos operativos</span><h2>Editar información</h2></div><button type="button" className="secondary-button compact-button" onClick={() => setEditing(false)}>Cancelar</button></div><form className="form-grid" onSubmit={submit}><label className="span-2">Código de actividad<SearchableSelect required value={form.activity_code} onChange={(event) => setForm({ ...form, activity_code: event.target.value })}><option value="">Seleccione…</option>{catalog.data?.map((item) => <option key={item.id} value={item.code}>{item.code}</option>)}</SearchableSelect></label><label>Puntos autorizados<input required type="number" min="1" step="1" value={form.authorized_points} onChange={(event) => setForm({ ...form, authorized_points: event.target.value })} /></label><label>OPS<input value={form.ops} onChange={(event) => setForm({ ...form, ops: event.target.value })} /></label><label>Número de actividad<input value={form.external_activity_number} onChange={(event) => setForm({ ...form, external_activity_number: event.target.value })} /></label><label>Nombre EIS<input value={form.eis_name} onChange={(event) => setForm({ ...form, eis_name: event.target.value })} /></label><label className="span-2">Observaciones<textarea rows={3} value={form.notes} onChange={(event) => setForm({ ...form, notes: event.target.value })} /></label>{save.error && <div className="alert alert-error span-2" role="alert">{save.error.message}</div>}<div className="button-row form-actions span-2"><button className="primary-button" disabled={save.isPending}>{save.isPending ? "Guardando…" : "Guardar cambios"}</button></div></form></article>;
}
