import { Navigate, Route, Routes } from "react-router";
import { useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { ActivitiesPage } from "./pages/ActivitiesPage";
import { ActivityDetailPage } from "./pages/ActivityDetailPage";
import { AdminPage } from "./pages/AdminPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EquipmentPage } from "./pages/EquipmentPage";
import { LoginPage } from "./pages/LoginPage";
import { NewActivityPage } from "./pages/NewActivityPage";
import { TeamPage } from "./pages/TeamPage";
import { ReportsPage } from "./pages/ReportsPage";
import { ReportDetailPage } from "./pages/ReportDetailPage";

function PrivateLayout() {
  const { session } = useAuth();
  return session ? <Layout /> : <Navigate to="/login" replace />;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<PrivateLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="actividades" element={<ActivitiesPage />} />
        <Route path="actividades/nueva" element={<NewActivityPage />} />
        <Route path="actividades/:activityId" element={<ActivityDetailPage />} />
        <Route path="informes" element={<ReportsPage />} />
        <Route path="informes/:reportId" element={<ReportDetailPage />} />
        <Route path="equipo" element={<TeamPage />} />
        <Route path="equipos" element={<EquipmentPage />} />
        <Route path="administracion" element={<AdminPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
