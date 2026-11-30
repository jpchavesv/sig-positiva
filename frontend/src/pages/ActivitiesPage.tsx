import { SearchableSelect } from "../components/SearchableSelect";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api, queryString } from "../api";
import { useAuth } from "../auth";
import { ActivityTable } from "../components/ActivityTable";
import { DeleteActivityDialog } from "../components/DeleteActivityDialog";
import { Loading } from "../components/Loading";
import { statusLabels } from "../format";
import type { Activity, ActivityPage } from "../types";

export function ActivitiesPage() {
  const { session, projectId } = useAuth();
  const [deleting, setDeleting] = useState<Activity | null>(null);
  const canDelete = session?.projects.find((project) => project.id === projectId)?.permission_codes.includes("activity.delete") ?? false;
  const [search, setSearch] = useState(""); const [stage, setStage] = useState(""); const [page, setPage] = useState(1);
  const params = queryString({ project_id: projectId ?? undefined, search, stage, page, page_size: 20 });
  const query = useQuery({ queryKey: ["activities", params], queryFn: () => api<ActivityPage>(`/activities?${params}`, {}, session!.access_token), enabled: Boolean(projectId) });
  return (
    <div className="stack-xl">
      <div className="page-heading"><div><span className="eyebrow">Operación</span><h1>Bandeja de actividades</h1><p>Búsqueda, filtros y paginación calculados por el servidor.</p></div><div className="heading-actions"><span className="result-count">{query.data?.total ?? 0} resultados</span><Link className="primary-button" to="/actividades/nueva">Nueva actividad</Link></div></div>
      <section className="panel filters">
        <label><span>Buscar</span><input placeholder="Empresa, NIT, OPS o código" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label>
        <label><span>Etapa</span><SearchableSelect value={stage} onChange={(event) => { setStage(event.target.value); setPage(1); }}><option value="">Todas</option>{Object.entries(statusLabels).filter(([code]) => !["ACE_APPROVAL_PENDING", "DELETED"].includes(code)).map(([code, label]) => <option key={code} value={code}>{label}</option>)}</SearchableSelect></label>
      </section>
      <section className="panel no-padding">
        {query.isLoading ? <Loading /> : query.error ? <div className="alert alert-error">{query.error.message}</div> : <ActivityTable activities={query.data!.items} onDelete={canDelete ? setDeleting : undefined} />}
        {query.data && query.data.pages > 1 && <div className="pagination"><button disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Anterior</button><span>Página {page} de {query.data.pages}</span><button disabled={page >= query.data.pages} onClick={() => setPage((value) => value + 1)}>Siguiente</button></div>}
      </section>
      {deleting && projectId && session && <DeleteActivityDialog key={deleting.id} activity={deleting} projectId={projectId} token={session.access_token} onClose={() => setDeleting(null)} />}
    </div>
  );
}
