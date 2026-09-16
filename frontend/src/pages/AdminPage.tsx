import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge } from "../components/Badge";
import { Loading } from "../components/Loading";
import type { BusinessRule, CatalogItem } from "../types";

export function AdminPage() {
  const { session, projectId } = useAuth();
  const token = session!.access_token;
  const rules = useQuery({ queryKey: ["rules", projectId], queryFn: () => api<BusinessRule[]>(`/catalog/business-rules?project_id=${projectId}`, {}, token), enabled: Boolean(projectId) });
  const catalog = useQuery({ queryKey: ["catalog", projectId], queryFn: () => api<CatalogItem[]>(`/catalog/activities?project_id=${projectId}`, {}, token), enabled: Boolean(projectId) });
  if (rules.isLoading || catalog.isLoading) return <Loading />;
  const error = rules.error ?? catalog.error;
  return (
    <div className="stack-xl">
      <div className="page-heading"><div><span className="eyebrow">Administración</span><h1>Reglas y catálogo</h1><p>Gobierno explícito de reglas y datos maestros internos.</p></div></div>
      {error && <div className="alert alert-error">{error.message}</div>}
      <section className="panel no-padding"><div className="section-heading padded"><div><span className="eyebrow">Decisiones por validar</span><h2>Reglas de negocio</h2></div><Badge value={`${rules.data?.length ?? 0} pendientes`} tone="warning" /></div><div className="table-scroll"><table><thead><tr><th>Regla</th><th>Propuesta</th><th>Unidad</th><th>Versión</th><th>Estado</th></tr></thead><tbody>{rules.data?.map((rule) => <tr key={rule.id}><td><strong>{rule.description}</strong><small><code>{rule.key}</code></small></td><td>{rule.proposed_value ?? "Por definir"}</td><td>{[rule.unit, rule.calendar_type].filter(Boolean).join(" · ") || "—"}</td><td>{rule.version}</td><td><Badge value="Pendiente de validación" tone="warning" /></td></tr>)}</tbody></table></div></section>
      <section className="panel no-padding"><div className="section-heading padded"><div><span className="eyebrow">Catálogo interno</span><h2>Actividades y mínimos técnicos</h2></div><Badge value={`${catalog.data?.length ?? 0} códigos`} tone="blue" /></div><div className="table-scroll"><table><thead><tr><th>Código</th><th>Descripción</th><th>Mínimo operativo</th><th>Mínimo técnico</th><th>Revisión</th></tr></thead><tbody>{catalog.data?.map((item) => <tr key={item.id}><td><code>{item.code}</code></td><td>{item.description ?? "Sin descripción"}</td><td>{item.declared_minimum_points ?? "—"}</td><td>{item.written_minimum_points ?? "—"}</td><td><Badge value={item.review_status} tone="neutral" /></td></tr>)}</tbody></table></div></section>
    </div>
  );
}
