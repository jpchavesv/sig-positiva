import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ActivityDetail } from "../types";
import { ExecutionPointsPanel } from "./ExecutionPointsPanel";
import { chooseOption } from "../test/chooseOption";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  return { ...actual, api: apiMock };
});

const activity = {
  id: "activity-1",
  workflow_stage: "IN_EXECUTION",
  authorized_points: "5",
  executed_points: "3",
  pending_points: "2",
  points_resolution_status: "PENDING_REVIEW",
  points_resolution_reason: null,
  points_resolution_advisor_id: null,
  points_resolved_at: null,
  version: 7,
} as ActivityDetail;

function renderPanel(value: ActivityDetail = activity) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><ExecutionPointsPanel activity={value} projectId="project-1" token="test-token" canReport canResolve canManage /></QueryClientProvider>);
}

describe("ExecutionPointsPanel", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockImplementation((url: string) => {
      if (url.includes("/advisors")) return Promise.resolve([{ id: "advisor-2", full_name: "Asesora destino" }]);
      return Promise.resolve({});
    });
  });

  it("registra los puntos realmente ejecutados", async () => {
    renderPanel({ ...activity, executed_points: null, pending_points: null, points_resolution_status: "PENDING_EXECUTION" });
    fireEvent.click(screen.getByRole("button", { name: "Editar control de puntos" }));
    fireEvent.change(screen.getByLabelText("Puntos ejecutados"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("Soporte de la ejecución"), { target: { value: "Medición parcial soportada" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar control de puntos" }));

    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      "/activities/activity-1/execution-points?project_id=project-1",
      expect.objectContaining({ method: "PATCH" }),
      "test-token",
    ));
    const call = apiMock.mock.calls.find(([, options]) => options?.method === "PATCH");
    expect(JSON.parse(call?.[1]?.body as string)).toMatchObject({ executed_points: 4, expected_version: 7 });
  });

  it("permite liberar el saldo no ejecutado", async () => {
    renderPanel();
    expect(screen.getByText("Saldo pendiente por decidir")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Resolver saldo" }));
    fireEvent.change(screen.getByLabelText("Acción"), { target: { value: "RELEASED" } });
    fireEvent.change(screen.getByLabelText("Motivo y soporte"), { target: { value: "La empresa canceló el saldo" } });
    fireEvent.click(screen.getByRole("button", { name: "Liberar saldo" }));

    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      "/activities/activity-1/points-resolution?project_id=project-1",
      expect.objectContaining({ method: "POST" }),
      "test-token",
    ));
    const call = apiMock.mock.calls.find(([, options]) => options?.method === "POST");
    expect(JSON.parse(call?.[1]?.body as string)).toMatchObject({
      resolution: "RELEASED",
      target_advisor_id: null,
      expected_version: 7,
    });
  });

  it("edita cantidades guardadas antes de la ejecución y recalcula el saldo", async () => {
    renderPanel({ ...activity, workflow_stage: "VALIDATION_PENDING" });
    fireEvent.click(screen.getByRole("button", { name: "Editar control de puntos" }));
    expect(screen.getByLabelText("Puntos ejecutados")).toHaveValue(3);
    fireEvent.change(screen.getByLabelText("Puntos autorizados"), { target: { value: "8" } });
    fireEvent.change(screen.getByLabelText("Puntos ejecutados"), { target: { value: "6" } });
    expect(screen.getByLabelText("Saldo calculado")).toHaveValue("2");
    expect(screen.getByLabelText("Puntos ejecutados")).toHaveAttribute("max", "8");
    fireEvent.change(screen.getByLabelText("Soporte de la ejecución"), { target: { value: "Corrección de cantidades autorizadas" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar control de puntos" }));

    await waitFor(() => expect(apiMock.mock.calls.some(([, options]) => options?.method === "PATCH")).toBe(true));
    const call = apiMock.mock.calls.find(([, options]) => options?.method === "PATCH");
    expect(JSON.parse(call?.[1]?.body as string)).toMatchObject({ authorized_points: 8, executed_points: 6, expected_version: 7 });
    await waitFor(() => expect(screen.queryByLabelText("Puntos ejecutados")).not.toBeInTheDocument());
  });

  it("descarta las modificaciones al cancelar", () => {
    renderPanel();
    fireEvent.click(screen.getByRole("button", { name: "Editar control de puntos" }));
    fireEvent.change(screen.getByLabelText("Puntos ejecutados"), { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancelar cambios" }));
    fireEvent.click(screen.getByRole("button", { name: "Editar control de puntos" }));
    expect(screen.getByLabelText("Puntos ejecutados")).toHaveValue(3);
    expect(apiMock.mock.calls.some(([, options]) => options?.method === "PATCH")).toBe(false);
  });

  it("permite corregir una decisión de saldo ya guardada", async () => {
    renderPanel({ ...activity, points_resolution_status: "RELEASED", points_resolution_reason: "Liberación previa" });
    fireEvent.click(screen.getByRole("button", { name: "Editar decisión del saldo" }));
    expect(screen.getByLabelText("Acción")).toHaveValue("RELEASED");
    fireEvent.change(screen.getByLabelText("Acción"), { target: { value: "REASSIGNED" } });
    await chooseOption(screen.getByLabelText("Asesor destino"), "destino", "Asesora destino");
    fireEvent.change(screen.getByLabelText("Motivo y soporte"), { target: { value: "Reasignación autorizada del saldo" } });
    fireEvent.click(screen.getByRole("button", { name: "Reasignar saldo" }));
    await waitFor(() => expect(apiMock.mock.calls.some(([, options]) => options?.method === "POST")).toBe(true));
    const call = apiMock.mock.calls.find(([, options]) => options?.method === "POST");
    expect(JSON.parse(call?.[1]?.body as string)).toMatchObject({ resolution: "REASSIGNED", target_advisor_id: "advisor-2", expected_version: 7 });
  });

  it("bloquea la edición de cantidades y decisiones cuando la actividad está cerrada", () => {
    renderPanel({ ...activity, workflow_stage: "CLOSED" });
    expect(screen.queryByRole("button", { name: "Editar control de puntos" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resolver saldo" })).not.toBeInTheDocument();
    expect(screen.getByText("El control de puntos está cerrado.")).toBeVisible();
  });
});
