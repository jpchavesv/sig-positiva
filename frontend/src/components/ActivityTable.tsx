import { Link } from "react-router";
import { colombianDate, statusLabels } from "../format";
import type { Activity } from "../types";
import { Badge } from "./Badge";

export function ActivityTable({ activities }: { activities: Activity[] }) {
  if (!activities.length) {
    return <div className="empty-state">No hay actividades para los filtros seleccionados.</div>;
  }
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Empresa</th><th>Actividad</th><th>Programación</th><th>Puntos</th>
            <th>Etapa</th><th>Calidad</th><th><span className="sr-only">Abrir</span></th>
          </tr>
        </thead>
        <tbody>
          {activities.map((activity) => (
            <tr key={activity.id}>
              <td><strong>{activity.company_name}</strong><small>NIT {activity.company_tax_id}</small></td>
              <td><code>{activity.activity_code ?? "Sin código"}</code><small>{activity.description ?? "Sin descripción"}</small></td>
              <td>{colombianDate(activity.scheduled_date)}</td>
              <td>{activity.authorized_points ?? "—"}</td>
              <td><Badge value={statusLabels[activity.workflow_stage] ?? activity.workflow_stage} tone="blue" /></td>
              <td><Badge value={activity.quality_status === "NEEDS_REVIEW" ? "Requiere revisión" : "Completa"} tone={activity.quality_status === "NEEDS_REVIEW" ? "warning" : "success"} /></td>
              <td><Link className="table-link" to={`/actividades/${activity.id}`}>Ver detalle</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

