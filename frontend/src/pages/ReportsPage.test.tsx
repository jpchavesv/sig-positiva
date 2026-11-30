import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ReportDetail } from "../types";
import { ReportDetailPage } from "./ReportDetailPage";
import { ReportsPage } from "./ReportsPage";
import { chooseOption } from "../test/chooseOption";

const apiMock = vi.hoisted(() => vi.fn());
vi.mock("../api", async () => ({ ...await vi.importActual<typeof import("../api")>("../api"), api: apiMock }));
vi.mock("../auth", () => ({ useAuth: () => ({ session: { access_token: "test-token", projects: [{ id: "project-1", permission_codes: ["report.read", "report.manage", "report.review"] }] }, projectId: "project-1" }) }));

const report: ReportDetail = {
  id: "report-1", activity_id: "activity-1", activity_code: "SYN-ACT-001", company_name: "Empresa Sintética",
  ops: "OPS-SYN-001", advisor_name: "Profesional Sintético", status: "PENDING_REVIEW", quality_status: "PENDING_REVIEW", quality_version: 1, delivery_status: "DELIVERED", executed_on: "2026-11-13",
  warning_on: "2026-11-16", due_on: "2026-11-18", delivered_on: "2026-11-18", alert: "DELIVERED_ON_TIME",
  days_elapsed: 5, version: 2, equipment_id: null, audit_data: {}, notes: null, delivery_reference: "Radicado sintético",
  reviewed_at: null, reference: {}, checks: [
    { code: "SPELLING", label: "Ortografía", instruction: "Revise ortografía y redacción.", status: "PENDING", note: null, checked_at: null },
    { code: "COMPANY_NAME", label: "Razón social", instruction: "Revise el nombre de empresa.", status: "PENDING", note: null, checked_at: null },
    { code: "POINTS_RESULTS", label: "Cantidad de puntos", instruction: "Revise los puntos.", status: "PENDING", note: null, checked_at: null },
  ], attachments: [], issues: [], history: [],
};
function renderRoute(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes><Route path="/informes" element={<ReportsPage />} /><Route path="/informes/:reportId" element={<ReportDetailPage />} /></Routes></MemoryRouter></QueryClientProvider>);
}
function metric(label: string, value: string) { expect(within(screen.getByRole("article", { name: label })).getByText(value)).toBeVisible(); }
describe("Seguimiento de informes", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockImplementation((_url: string, options: RequestInit) => {
      if (options.method === "PATCH") {
        const payload = JSON.parse(options.body as string);
        return Promise.resolve({ ...report, version: 3, quality_version: 2, status: payload.review_status, quality_status: payload.review_status, checks: payload.checks.map((check: { code: string }) => ({ ...report.checks.find((item) => item.code === check.code), ...check, checked_at: "2026-11-19T15:00:00Z" })) });
      }
      return Promise.resolve(report);
    });
  });
  it("muestra KPI con colores y un enlace explícito de detalle", async () => {
    apiMock.mockResolvedValue({ items: [{ ...report, delivered_on: null, alert: "OVERDUE" }], total: 1, page: 1, pages: 1, summary: { total: 1, pending_delivery: 1, warning: 0, due_today: 0, overdue: 1, quality_pending: 0, approved: 0 } });
    renderRoute("/informes");
    expect(await screen.findByRole("link", { name: "Ver detalle" })).toHaveAttribute("href", "/informes/report-1");
    expect(screen.getByRole("article", { name: "Vencidos" })).toHaveClass("metric-danger");
    expect(screen.getByRole("article", { name: "Calidad aprobada" })).toHaveClass("metric-success");
    await chooseOption(screen.getByLabelText("Alerta de entrega"), "vencido", "Vencido");
    await waitFor(() => expect(apiMock).toHaveBeenLastCalledWith(expect.stringContaining("alert=OVERDUE"), {}, "test-token"));
  });
  it("edita varios criterios sin solicitudes y guarda todo junto al final", async () => {
    renderRoute("/informes/report-1");
    await screen.findByRole("heading", { name: "Control de calidad" });
    metric("Pendientes", "3");
    expect(screen.queryByText("Datos de referencia y auditoría")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("NIT en el informe")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar criterio" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Resultado: Ortografía"), { target: { value: "PASS" } });
    fireEvent.change(screen.getByLabelText("Resultado: Razón social"), { target: { value: "FAIL" } });
    const note = screen.getByLabelText("Hallazgo o evidencia: Razón social");
    expect(note).toBeRequired();
    fireEvent.change(note, { target: { value: "Corregir la razón social" } });
    metric("Pendientes", "1"); metric("Conformes", "1"); metric("No conformes", "1");
    expect(screen.getByRole("group", { name: "Ortografía" })).toHaveClass("is-edited");
    expect(screen.getAllByText("Editado · sin guardar")).toHaveLength(2);
    expect(apiMock).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith("/reports/report-1/checks?project_id=project-1", expect.objectContaining({ method: "PATCH" }), "test-token"));
    const call = apiMock.mock.calls.find(([, options]) => options.method === "PATCH");
    expect(JSON.parse(call![1].body)).toMatchObject({ checks: [{ code: "SPELLING", status: "PASS", note: null }, { code: "COMPANY_NAME", status: "FAIL", note: "Corregir la razón social" }, { code: "POINTS_RESULTS", status: "PENDING", note: null }], review_status: "IN_REVIEW", expected_version: 2 });
    expect(await screen.findByText("Auditoría guardada correctamente.")).toBeVisible();
    expect(screen.queryByText("Editado · sin guardar")).not.toBeInTheDocument();
    expect(screen.getAllByText("Revisión guardada").length).toBeGreaterThanOrEqual(2);
  });
  it("conserva las ediciones ante un error y permite cancelar la salida al listado", async () => {
    renderRoute("/informes/report-1");
    await screen.findByRole("heading", { name: "Control de calidad" });
    fireEvent.change(screen.getByLabelText("Resultado: Ortografía"), { target: { value: "PASS" } });
    apiMock.mockRejectedValueOnce(new Error("Otro usuario cambió el informe"));
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Otro usuario cambió el informe");
    expect(screen.getByLabelText("Resultado: Ortografía")).toHaveValue("PASS");
    expect(screen.getByText("Editado · sin guardar")).toBeVisible();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    fireEvent.click(screen.getByRole("link", { name: "Volver al listado de informes" }));
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("sin guardar"));
    expect(screen.getByRole("heading", { name: "Control de calidad" })).toBeVisible();
    confirm.mockRestore();
  });
  it("permite aprobar con un único guardado cuando toda la auditoría está conforme", async () => {
    renderRoute("/informes/report-1");
    await screen.findByRole("heading", { name: "Control de calidad" });
    expect(screen.getByRole("option", { name: "Aprobar calidad del informe" })).toBeDisabled();
    for (const check of report.checks) fireEvent.change(screen.getByLabelText(`Resultado: ${check.label}`), { target: { value: "PASS" } });
    expect(screen.getByRole("option", { name: "Aprobar calidad del informe" })).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Resultado de la revisión"), { target: { value: "APPROVED" } });
    fireEvent.change(screen.getByLabelText("Conclusión de revisión"), { target: { value: "Auditoría documental completa" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(apiMock).toHaveBeenCalledTimes(2));
    expect(JSON.parse(apiMock.mock.calls[1][1].body)).toMatchObject({ review_status: "APPROVED", review_note: "Auditoría documental completa" });
  });
  it("conserva el borrador de calidad al registrar la entrega por separado", async () => {
    let current = { ...report, delivered_on: null, delivery_status: "PENDING_DELIVERY" } as ReportDetail;
    apiMock.mockImplementation((_url: string, options: RequestInit) => {
      if (options.method === "POST") { current = { ...current, delivered_on: "2026-11-18", delivery_status: "DELIVERED", version: 3 }; }
      return Promise.resolve(current);
    });
    renderRoute("/informes/report-1");
    await screen.findByRole("heading", { name: "Control de calidad" });
    const control = screen.getByLabelText("Resultado: Ortografía");
    expect(control).toBeEnabled();
    fireEvent.change(control, { target: { value: "PASS" } });
    fireEvent.click(screen.getByRole("button", { name: "Registrar entrega" }));
    await waitFor(() => expect(apiMock.mock.calls.some(([, options]) => options.method === "POST")).toBe(true));
    await waitFor(() => expect(screen.getByRole("button", { name: "Registrar entrega" })).toBeEnabled());
    expect(screen.getByLabelText("Resultado: Ortografía")).toHaveValue("PASS");
    expect(screen.getByText("Editado · sin guardar")).toBeVisible();
    expect(screen.getByText("Pendiente de revisión", { selector: ".badge" })).toBeVisible();
  });
});
