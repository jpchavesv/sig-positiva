import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Loading } from "../components/Loading";
import type { Advisor } from "../types";

export function TeamPage() {
  const { session, projectId } = useAuth();
  const client = useQueryClient();
  const [form, setForm] = useState({ full_name: "", email: "", city: "", license_number: "", license_expires_on: "", competencies: "" });
  const query = useQuery({ queryKey: ["advisors", projectId], queryFn: () => api<Advisor[]>(`/advisors?project_id=${projectId}`, {}, session!.access_token), enabled: Boolean(projectId) });
  const create = useMutation({
    mutationFn: () => api<Advisor>(`/advisors?project_id=${projectId}`, { method: "POST", body: JSON.stringify({ ...form, license_expires_on: form.license_expires_on || null, competencies: form.competencies.split(",").map((item) => item.trim()).filter(Boolean) }) }, session!.access_token),
    onSuccess: async () => { setForm({ full_name: "", email: "", city: "", license_number: "", license_expires_on: "", competencies: "" }); await client.invalidateQueries({ queryKey: ["advisors"] }); },
  });
  function submit(event: FormEvent) { event.preventDefault(); create.mutate(); }
  if (query.isLoading) return <Loading />;
  return (
    <div className="stack-xl">
      <div className="page-heading"><div><span className="eyebrow">Capacidad operativa</span><h1>Equipo asesor</h1><p>Perfiles internos disponibles para asignar y programar actividades.</p></div></div>
      <section className="two-column team-layout">
        <form className="panel stack" onSubmit={submit}>
          <div><span className="eyebrow">Nuevo perfil</span><h2>Registrar asesor</h2></div>
          <label>Nombre completo<input required value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} /></label>
          <label>Correo<input required type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></label>
          <label>Ciudad<input value={form.city} onChange={(event) => setForm({ ...form, city: event.target.value })} /></label>
          <label>Número de licencia<input value={form.license_number} onChange={(event) => setForm({ ...form, license_number: event.target.value })} /></label>
          <label>Vencimiento de licencia<input type="date" value={form.license_expires_on} onChange={(event) => setForm({ ...form, license_expires_on: event.target.value })} /></label>
          <label>Competencias <small>Separadas por coma</small><textarea rows={3} value={form.competencies} onChange={(event) => setForm({ ...form, competencies: event.target.value })} /></label>
          {create.error && <div className="alert alert-error">{create.error.message}</div>}
          <button className="primary-button" disabled={create.isPending}>Guardar asesor</button>
        </form>
        <section className="panel no-padding">
          <div className="padded"><span className="eyebrow">Directorio</span><h2>{query.data?.length ?? 0} asesores activos</h2></div>
          {query.error ? <div className="alert alert-error">{query.error.message}</div> : query.data?.length ? <div className="table-scroll"><table><thead><tr><th>Asesor</th><th>Ubicación</th><th>Licencia</th><th>Competencias</th></tr></thead><tbody>{query.data.map((advisor) => <tr key={advisor.id}><td><strong>{advisor.full_name}</strong><small>{advisor.email}</small></td><td>{advisor.city ?? "Sin dato"}</td><td>{advisor.license_number ?? "Sin dato"}<small>{advisor.license_expires_on ?? "Sin vencimiento"}</small></td><td>{advisor.competencies.join(", ") || "Sin registrar"}</td></tr>)}</tbody></table></div> : <div className="empty-state">Registre el primer asesor para poder asignar actividades.</div>}
        </section>
      </section>
    </div>
  );
}
