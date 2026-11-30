import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge } from "../components/Badge";
import { Icon } from "../components/Icon";
import { Loading } from "../components/Loading";
import { SearchableSelect } from "../components/SearchableSelect";
import { SidePanel } from "../components/SidePanel";
import type { CatalogItem } from "../types";

interface CatalogDraft { code: string; description: string; declared_minimum_points: string; written_minimum_points: string; is_active: boolean }
const emptyDraft: CatalogDraft = { code: "", description: "", declared_minimum_points: "", written_minimum_points: "", is_active: true };
const toDraft = (item: CatalogItem): CatalogDraft => ({ code: item.code, description: item.description ?? "", declared_minimum_points: item.declared_minimum_points ?? "", written_minimum_points: item.written_minimum_points ?? "", is_active: item.is_active !== false });
const searchText = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase();

export function AdminPage() {
  const { session, projectId } = useAuth(); const client = useQueryClient();
  const permissions = session?.projects.find((project) => project.id === projectId)?.permission_codes ?? [];
  const canRead = permissions.includes("catalog.read"); const canManage = permissions.includes("catalog.manage");
  const token = session?.access_token ?? "";
  const [search, setSearch] = useState(""); const [status, setStatus] = useState(""); const [page, setPage] = useState(1);
  const [editor, setEditor] = useState<{ item: CatalogItem | null; draft: CatalogDraft } | null>(null);
  const [notice, setNotice] = useState("");
  const catalog = useQuery({ queryKey: ["catalog-admin", projectId], queryFn: () => api<CatalogItem[]>(`/catalog/activities?project_id=${projectId}&include_inactive=true`, {}, token), enabled: Boolean(projectId && canRead) });
  const refresh = async (next: CatalogItem) => {
    client.setQueryData<CatalogItem[]>(["catalog-admin", projectId], (current) => [...(current ?? []).filter((item) => item.id !== next.id), next].sort((a, b) => a.code.localeCompare(b.code)));
    await Promise.all([client.invalidateQueries({ queryKey: ["catalog", projectId] }), client.invalidateQueries({ queryKey: ["catalog-admin", projectId] })]);
  };
  const save = useMutation({
    mutationFn: ({ item, draft }: { item: CatalogItem | null; draft: CatalogDraft }) => api<CatalogItem>(`/catalog/activities${item ? "/" + item.id : ""}?project_id=${projectId}`, {
      method: item ? "PATCH" : "POST",
      body: JSON.stringify({ ...draft, code: draft.code.trim().toUpperCase(), description: draft.description.trim(), declared_minimum_points: draft.declared_minimum_points || null, written_minimum_points: draft.written_minimum_points || null, ...(item ? { expected_version: item.version } : {}) }),
    }, token),
    onSuccess: async (next, variables) => { setEditor(null); setNotice(variables.item ? "Actividad del catálogo actualizada." : "Actividad agregada al catálogo."); await refresh(next); },
  });
  const toggle = useMutation({
    mutationFn: (item: CatalogItem) => api<CatalogItem>(`/catalog/activities/${item.id}?project_id=${projectId}`, { method: "PATCH", body: JSON.stringify({ ...toDraft(item), is_active: item.is_active === false, declared_minimum_points: item.declared_minimum_points, written_minimum_points: item.written_minimum_points, expected_version: item.version }) }, token),
    onSuccess: async (next) => { setNotice(next.is_active ? "Actividad habilitada." : "Actividad deshabilitada para nuevos registros."); await refresh(next); },
  });
  function open(item: CatalogItem | null) { save.reset(); toggle.reset(); setNotice(""); setEditor({ item, draft: item ? toDraft(item) : { ...emptyDraft } }); }
  function change<K extends keyof CatalogDraft>(key: K, value: CatalogDraft[K]) { setEditor((current) => current ? { ...current, draft: { ...current.draft, [key]: value } } : current); }
  function submit(event: FormEvent) { event.preventDefault(); if (editor) save.mutate(editor); }
  const matches = (catalog.data ?? []).filter((item) => searchText(item.code + " " + (item.description ?? "")).includes(searchText(search)) && (!status || (status === "ACTIVE" ? item.is_active !== false : item.is_active === false)));
  const pages = Math.max(1, Math.ceil(matches.length / 20)); const currentPage = Math.min(page, pages);
  const rows = matches.slice((currentPage - 1) * 20, currentPage * 20);
  if (!canRead) return <div className="alert alert-warning">No tiene permiso para consultar el catálogo.</div>;
  return <div className="stack-xl">
    <div className="page-heading"><div><span className="eyebrow">Administración</span><h1>Catálogo de actividades</h1><p>Administre los códigos, sus descripciones y mínimos de puntos.</p></div>{canManage && <button type="button" className="primary-button" onClick={() => open(null)}><Icon name="plus" />Agregar actividad</button>}</div>
    {notice && <div className="alert alert-success" role="status">{notice}</div>}
    {toggle.error && <div className="alert alert-error" role="alert">{toggle.error.message} <button className="link-button" onClick={() => void catalog.refetch()}>Actualizar catálogo</button></div>}
    <section className="panel filters"><label>Buscar en el catálogo<input type="search" placeholder="Código, número o descripción" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label><label>Estado del catálogo<SearchableSelect value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}><option value="">Todas</option><option value="ACTIVE">Habilitadas</option><option value="INACTIVE">Deshabilitadas</option></SearchableSelect></label></section>
    <section className="panel no-padding"><div className="section-heading padded"><h2>Actividades y mínimos técnicos</h2><Badge value={`${matches.length} actividades`} tone="blue" /></div>
      {catalog.isLoading ? <Loading /> : catalog.error ? <div className="alert alert-error" role="alert">{catalog.error.message} <button className="link-button" onClick={() => void catalog.refetch()}>Reintentar</button></div> : <div className="table-scroll"><table><thead><tr><th>Código</th><th>Descripción</th><th>Mínimo operativo</th><th>Mínimo técnico</th><th>Estado</th>{canManage && <th>Acciones</th>}</tr></thead><tbody>{rows.map((item) => <tr key={item.id}><td><code>{item.code}</code></td><td className="catalog-description">{item.description ?? "Sin descripción"}</td><td>{item.declared_minimum_points ?? "Sin definir"}</td><td>{item.written_minimum_points ?? "Sin definir"}</td><td><Badge value={item.is_active === false ? "Deshabilitada" : "Habilitada"} tone={item.is_active === false ? "neutral" : "success"} /></td>{canManage && <td><div className="button-row"><button type="button" className="secondary-button compact-button" aria-label={`Editar ${item.code}`} disabled={toggle.isPending} onClick={() => open(item)}><Icon name="edit" />Editar</button><button type="button" className="secondary-button compact-button" aria-label={`${item.is_active === false ? "Habilitar" : "Deshabilitar"} ${item.code}`} disabled={toggle.isPending} onClick={() => toggle.mutate(item)}>{item.is_active === false ? "Habilitar" : "Deshabilitar"}</button></div></td>}</tr>)}</tbody></table>{rows.length === 0 && <p className="empty-state">No hay actividades para esta búsqueda.</p>}</div>}
      {pages > 1 && <div className="pagination"><button disabled={currentPage <= 1} onClick={() => setPage(currentPage - 1)}>Anterior</button><span>Página {currentPage} de {pages}</span><button disabled={currentPage >= pages} onClick={() => setPage(currentPage + 1)}>Siguiente</button></div>}
    </section>
    <SidePanel open={Boolean(editor)} title={editor?.item ? "Editar actividad del catálogo" : "Agregar actividad al catálogo"} subtitle="Código, descripción y mínimos técnicos" onClose={() => { if (!save.isPending) setEditor(null); }} footer={<div className="button-row"><button type="button" className="secondary-button" disabled={save.isPending} onClick={() => setEditor(null)}>Cancelar</button><button type="submit" form="catalog-item-form" className="primary-button" disabled={save.isPending}>{save.isPending ? "Guardando…" : "Guardar cambios"}</button></div>}>
      {editor && <form id="catalog-item-form" className="drawer-form" onSubmit={submit}>
        {save.error && <div className="alert alert-error" role="alert">{save.error.message}</div>}
        <label>Código de actividad<input required maxLength={100} value={editor.draft.code} disabled={save.isPending} onChange={(event) => change("code", event.target.value.toUpperCase())} placeholder="Ej. H-PA-PGPEL-AC-510" /></label>
        <label>Descripción de la actividad<textarea required minLength={3} maxLength={2000} rows={4} value={editor.draft.description} disabled={save.isPending} onChange={(event) => change("description", event.target.value)} /></label>
        <div className="form-grid"><label>Mínimo operativo de puntos<input type="number" min="0.01" max="9999999999.99" step="0.01" value={editor.draft.declared_minimum_points} disabled={save.isPending} onChange={(event) => change("declared_minimum_points", event.target.value)} /></label><label>Mínimo técnico de puntos<input type="number" min="0.01" max="9999999999.99" step="0.01" value={editor.draft.written_minimum_points} disabled={save.isPending} onChange={(event) => change("written_minimum_points", event.target.value)} /></label></div>
        <p className="form-note">Los mínimos se registran por separado. Deje el campo vacío si aún no está definido.</p>
        <label className="catalog-active-control"><input type="checkbox" checked={editor.draft.is_active} disabled={save.isPending} onChange={(event) => change("is_active", event.target.checked)} />Actividad habilitada</label>
        <p className="form-note">Las actividades deshabilitadas se conservan y dejan de ofrecerse para nuevos registros.</p>
      </form>}
    </SidePanel>
  </div>;
}
