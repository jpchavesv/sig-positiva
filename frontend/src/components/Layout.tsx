import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router";
import { api } from "../api";
import { useAuth } from "../auth";
import type { EquipmentNotificationSummary, ReportSummary } from "../types";

const navigation = [
  ["/", "Resumen", "grid", "dashboard.read"],
  ["/actividades", "Actividades", "list", "activity.read"],
  ["/actividades/nueva", "Nueva actividad", "add", "activity.create"],
  ["/informes", "Seguimiento de informes", "list", "report.read"],
  ["/equipo", "Equipo asesor", "team", "advisor.read"],
  ["/equipos", "Inventario de equipos", "equipment", "equipment.read"],
  ["/administracion", "Catálogo", "settings", "catalog.read"],
] as const;

export function Layout() {
  const { session, projectId, setProjectId, logout } = useAuth();
  const [dark, setDark] = useState(() => localStorage.getItem("sig-theme") === "dark");
  const activeProject = session?.projects.find((project) => project.id === projectId);
  const equipmentNotifications = useQuery({
    queryKey: ["equipment-notifications", projectId],
    queryFn: () => api<EquipmentNotificationSummary>(`/equipment/notifications/summary?project_id=${projectId}`, {}, session!.access_token),
    enabled: Boolean(projectId && activeProject?.permission_codes.includes("equipment.read")),
  });
  const reports = useQuery({ queryKey: ["report-summary", projectId], queryFn: () => api<ReportSummary>(`/reports/summary?project_id=${projectId}`, {}, session!.access_token), enabled: Boolean(projectId && activeProject?.permission_codes.includes("report.read")), refetchInterval: 60000 });

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("sig-theme", dark ? "dark" : "light");
  }, [dark]);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">SP</span>
          <span><strong>SIG Positiva</strong><small>Control operativo</small></span>
        </div>
        <nav aria-label="Navegación principal">
          {navigation.filter(([, , , permission]) => activeProject?.permission_codes.includes(permission)).map(([path, label, icon]) => (
            <NavLink key={path} to={path} end={path === "/"}>
              <span className={`nav-icon icon-${icon}`} aria-hidden="true" />
              <span className="nav-label">{label}{path === "/equipos" && Boolean(equipmentNotifications.data?.actionable) && <b className="nav-alert-count">{equipmentNotifications.data!.actionable}</b>}{path === "/informes" && Boolean(reports.data?.actionable) && <b className="nav-alert-count">{reports.data!.actionable}</b>}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <button className="ghost-button" onClick={() => setDark((value) => !value)}>
            {dark ? "Usar modo claro" : "Usar modo oscuro"}
          </button>
          <button className="ghost-button" onClick={logout}>Cerrar sesión</button>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div>
            <span className="eyebrow">Proyecto activo</span>
            <select
              aria-label="Proyecto activo"
              value={projectId ?? ""}
              onChange={(event) => setProjectId(event.target.value)}
            >
              {session?.projects.map((project) => (
                <option key={project.id} value={project.id}>{project.name}</option>
              ))}
            </select>
          </div>
          <div className="user-block">
            <span className="avatar" aria-hidden="true">
              {session?.user.full_name.slice(0, 2).toUpperCase()}
            </span>
            <span><strong>{session?.user.full_name}</strong><small>{activeProject?.role_code ?? session?.user.email}</small></span>
          </div>
        </header>
        <div className="page"><Outlet /></div>
      </main>
    </div>
  );
}
