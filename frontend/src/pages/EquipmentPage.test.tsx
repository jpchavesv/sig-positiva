import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EquipmentPage } from "./EquipmentPage";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  return { ...actual, api: apiMock };
});

vi.mock("../auth", () => ({
  useAuth: () => ({ session: { access_token: "test-token" }, projectId: "project-1" }),
}));

const equipment = {
  id: "equipment-1",
  ownership_type: "OCA",
  owner_name: null,
  equipment_name: "Sonómetro sintético",
  brand: "Marca de prueba",
  model: "Modelo 1",
  serial_number: "SERIE-001",
  laboratory: "Laboratorio de prueba",
  calibration_service: "Calibración acústica",
  certificate_number: "CERT-001",
  calibration_date: "2026-01-10",
  next_calibration_date: "2026-09-20",
  alert_level: "ONE_WEEK",
  alert_label: "Vence en una semana",
  days_until_due: 4,
  is_active: true,
};

describe("EquipmentPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockImplementation((url: string) => {
      if (url.includes("notifications/summary")) {
        return Promise.resolve({ total_active: 2, actionable: 1, overdue: 0, one_week: 1, one_month: 0, two_months: 0, missing_date: 0 });
      }
      return Promise.resolve(url.includes("FREELANCE") ? [] : [equipment]);
    });
  });

  it("muestra las pestañas y la alerta de calibración", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><EquipmentPage /></QueryClientProvider>);

    expect((await screen.findAllByText("Sonómetro sintético")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Vence en una semana").length).toBeGreaterThan(0);
    expect(screen.getByRole("tab", { name: "Equipos OCA" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("tab", { name: "Equipos freelance" }));
    expect(await screen.findByText("No se encontraron equipos en esta categoría.")).toBeVisible();
  });
});
