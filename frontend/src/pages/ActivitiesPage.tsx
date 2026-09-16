import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api, queryString } from "../api";
import { useAuth } from "../auth";
import { ActivityTable } from "../components/ActivityTable";
import { Loading } from "../components/Loading";
import { statusLabels } from "../format";
import type { ActivityPage } from "../types";

export function ActivitiesPage() {
  const { session, projectId } = useAuth();
  const [search, setSearch] = useState(""); const [stage, setStage] = useState(""); const [quality, setQuality] = useState(""); const [page, setPage] = useState(1);
  const params = queryString({ project_id: projectId ?? undefined, search, stage, quality_status: quality, page, page_size: 20 });
  const query = useQuery({ queryKey: ["activities", params], queryFn: () => api<ActivityPage>(`/activities?${params}`, {}, session!.access_token), enabled: Boolean(projectId) });
  return (
    <div className="stack-xl">
      <div className="page-heading"><div><span className="eyebrow">Operación</span><h1>Bandeja de actividades</h1><p>Búsqueda, filtros y paginación calculados por el servidor.</p></div><div className="heading-actions"><span className="result-count">{query.data?.total ?? 0} resultados</span><Link className="primary-button" to="/actividades/nueva">Nueva actividad</Link></div></div>
      <section className="panel filters">
        <label><span>Buscar</span><input placeholder="Empresa, NIT, OPS o código" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label>
        <label><span>Etapa</span><select value={stage} onChange={(event) => { setStage(event.target.value); setPage(1); }}><option value="">Todas</option>{Object.entries(statusLabels).map(([code, label]) => <option key={code} value={code}>{label}</option>)}</select></label>
        <label><span>Calidad</span><select value={quality} onChange={(event) => { setQuality(event.target.value); setPage(1); }}><option value="">Todas</option><option value="READY">Completa</option><option value="NEEDS_REVIEW">Requiere revisión</option><option value="BLOCKED">Bloqueada</option></select></label>
      </section>
      <section className="panel no-padding">
        {query.isLoading ? <Loading /> : query.error ? <div className="alert alert-error">{query.error.message}</div> : <ActivityTable activities={query.data!.items} />}
        {query.data && query.data.pages > 1 && <div className="pagination"><button disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Anterior</button><span>Página {page} de {query.data.pages}</span><button disabled={page >= query.data.pages} onClick={() => setPage((value) => value + 1)}>Siguiente</button></div>}
      </section>
    </div>
  );
}
