import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge } from "../components/Badge";
import { Loading } from "../components/Loading";
import { colombianDate } from "../format";
import type { Equipment, EquipmentNotificationSummary } from "../types";

const alertLevels = new Set(["OVERDUE", "ONE_WEEK", "ONE_MONTH", "TWO_MONTHS"]);
const alertTone: Record<string, string> = {
  OVERDUE: "danger",
  ONE_WEEK: "danger",
  ONE_MONTH: "warning",
  TWO_MONTHS: "blue",
  CURRENT: "success",
  NO_DATE: "neutral",
};

function dueDetail(item: Equipment) {
  if (item.days_until_due === null) return "Fecha pendiente";
  if (item.days_until_due < 0) return `${Math.abs(item.days_until_due)} días vencida`;
  if (item.days_until_due === 0) return "Vence hoy";
  return `${item.days_until_due} días restantes`;
}

export function EquipmentPage() {
  const { session, projectId } = useAuth();
  const [ownershipType, setOwnershipType] = useState<"OCA" | "FREELANCE">("OCA");
  const [search, setSearch] = useState("");
  const query = useQuery({
    queryKey: ["equipment", projectId, ownershipType, search],
    queryFn: () => api<Equipment[]>(`/equipment?project_id=${projectId}&ownership_type=${ownershipType}&search=${encodeURIComponent(search)}`, {}, session!.access_token),
    enabled: Boolean(projectId),
  });
  const summary = useQuery({
    queryKey: ["equipment-notifications", projectId],
    queryFn: () => api<EquipmentNotificationSummary>(`/equipment/notifications/summary?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId),
  });
  if (query.isLoading || summary.isLoading) return <Loading />;
  if (query.error || summary.error) return <div className="alert alert-error">{query.error?.message ?? summary.error?.message}</div>;
  const items = query.data ?? [];
  const notifications = items.filter((item) => alertLevels.has(item.alert_level));
  const totals = summary.data!;
  return (
    <div className="stack-xl">
      <div className="page-heading"><div><span className="eyebrow">Inventario y metrología</span><h1>Inventario de equipos</h1><p>Base interna de equipos OCA y freelance con seguimiento de calibración.</p></div><span className="result-count">{totals.total_active} equipos activos</span></div>
      <section className="metrics equipment-metrics">
        <article><span>Calibraciones vencidas</span><strong>{totals.overdue}</strong><small>Requieren gestión inmediata</small></article>
        <article><span>Próxima semana</span><strong>{totals.one_week}</strong><small>Vencen dentro de 7 días</small></article>
        <article><span>Próximo mes</span><strong>{totals.one_month}</strong><small>Vencen dentro de un mes</small></article>
        <article><span>Próximos 2 meses</span><strong>{totals.two_months}</strong><small>Alerta preventiva inicial</small></article>
        <article><span>Sin fecha próxima</span><strong>{totals.missing_date}</strong><small>Requieren completar el dato</small></article>
      </section>
      <section className="panel stack-lg">
        <div className="section-heading"><div><span className="eyebrow">Notificaciones</span><h2>Vencimientos de calibración</h2></div><Badge value={`${totals.actionable} activas`} tone={totals.actionable ? "warning" : "success"} /></div>
        {notifications.length ? <div className="calibration-alert-list">{notifications.slice(0, 10).map((item) => <article key={item.id}><div><strong>{item.equipment_name}</strong><small>{item.serial_number} · {colombianDate(item.next_calibration_date)}</small></div><div><Badge value={item.alert_label} tone={alertTone[item.alert_level]} /><small>{dueDetail(item)}</small></div></article>)}</div> : <div className="empty-state">No hay alertas para esta categoría de equipos.</div>}
      </section>
      <section className="panel no-padding equipment-catalog">
        <div className="equipment-toolbar">
          <div className="equipment-tabs" role="tablist" aria-label="Tipo de equipos"><button type="button" role="tab" aria-selected={ownershipType === "OCA"} className={ownershipType === "OCA" ? "active" : ""} onClick={() => setOwnershipType("OCA")}>Equipos OCA</button><button type="button" role="tab" aria-selected={ownershipType === "FREELANCE"} className={ownershipType === "FREELANCE" ? "active" : ""} onClick={() => setOwnershipType("FREELANCE")}>Equipos freelance</button></div>
          <label>Buscar equipo<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Equipo, marca, modelo o serial" /></label>
        </div>
        {items.length ? <div className="table-scroll"><table><thead><tr>{ownershipType === "FREELANCE" && <th>Freelance</th>}<th>Equipo</th><th>Marca y modelo</th><th>Serial</th><th>Última calibración</th><th>Próxima calibración</th><th>Estado</th></tr></thead><tbody>{items.map((item) => <tr key={item.id}>{ownershipType === "FREELANCE" && <td>{item.owner_name ?? "Sin responsable"}</td>}<td><strong>{item.equipment_name}</strong><small>{item.calibration_service ?? "Servicio sin registrar"}</small></td><td>{item.brand ?? "Sin marca"}<small>{item.model ?? "Sin modelo"}</small></td><td><code>{item.serial_number}</code></td><td>{colombianDate(item.calibration_date)}<small>{item.laboratory ?? "Laboratorio sin registrar"}</small></td><td>{colombianDate(item.next_calibration_date)}<small>{dueDetail(item)}</small></td><td><Badge value={item.alert_label} tone={alertTone[item.alert_level]} /></td></tr>)}</tbody></table></div> : <div className="empty-state">No se encontraron equipos en esta categoría.</div>}
      </section>
    </div>
  );
}
