import { Link } from "react-router";
import { colombianDate, statusLabels } from "../format";
import type { Activity } from "../types";
import { Badge } from "./Badge";
import { Icon } from "./Icon";

export function ActivityTable({ activities, onDelete }: { activities: Activity[]; onDelete?: (activity: Activity) => void }) {
  if (!activities.length) {
    return <div className="empty-state">No hay actividades para los filtros seleccionados.</div>;
  }
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Empresa</th><th>Actividad</th><th>Programación</th><th>Puntos</th>
            <th>Etapa</th><th><span className="sr-only">Abrir</span></th>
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
              <td><div className="activity-row-actions"><Link className="table-link" to={`/actividades/${activity.id}`}>Ver detalle</Link>{onDelete && <button type="button" className="secondary-button compact-button danger-button" aria-label={`Eliminar actividad ${activity.activity_code ?? "sin código"} de ${activity.company_name}`} onClick={() => onDelete(activity)}><Icon name="trash" />Eliminar</button>}</div></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

