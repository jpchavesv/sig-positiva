import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EquipmentPage } from "./EquipmentPage";
import { chooseOption } from "../test/chooseOption";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  return { ...actual, api: apiMock };
});

vi.mock("../auth", () => ({
  useAuth: () => ({ session: { access_token: "test-token", projects: [{ id: "project-1", permission_codes: ["equipment.read", "equipment.manage"] }] }, projectId: "project-1" }),
}));

const equipment = {
  id: "equipment-1",
  ownership_type: "OCA",
  responsible_advisor_id: null,
  owner_name: null,
  equipment_name: "Sonómetro sintético",
  brand: "Marca de prueba",
  model: "Modelo 1",
  serial_number: "SERIE-001",
  calibration_provider: "Laboratorio de prueba",
  laboratory: "Laboratorio de prueba",
  calibration_service: "Calibración acústica",
  certificate_number: "CERT-001",
  calibration_date: "2026-01-10",
  next_calibration_date: "2026-09-20",
  alert_level: "ONE_WEEK",
  alert_label: "Vence en una semana",
  days_until_due: 4,
  calibration_status: "VALID",
  warnings: [],
  is_active: true,
  version: 1,
};

const advisor = {
  id: "advisor-1",
  full_name: "Laura Torres",
  document_number: "10203040",
  email: "laura@example.test",
  city: "Bogotá",
  license_number: "LIC-001",
  license_expires_on: "2027-06-20",
  competencies: ["Ruido"],
  is_available: true,
  is_active: true,
  version: 1,
};

describe("EquipmentPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockImplementation((url: string, options?: RequestInit) => {
      if (options?.method === "PATCH") return Promise.resolve({ ...equipment, equipment_name: "Sonómetro actualizado", version: 2 });
      if (url.includes("notifications/summary")) {
        return Promise.resolve({ total_active: 2, actionable: 1, overdue: 0, one_week: 1, one_month: 0, two_months: 0, missing_date: 0 });
      }
      if (url.includes("/advisors")) return Promise.resolve([advisor]);
      if (url.includes("/equipment/equipment-1")) return Promise.resolve(equipment);
      return Promise.resolve(url.includes("FREELANCE") ? [] : [equipment]);
    });
  });

  it("muestra las pestañas y la alerta de calibración", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><EquipmentPage /></QueryClientProvider>);

    expect((await screen.findAllByText("Sonómetro sintético")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Vence en una semana").length).toBeGreaterThan(0);
    expect(screen.getByRole("tab", { name: "Equipos OCA" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("tab", { name: "Con higienista" }));
    expect(await screen.findByText("No hay equipos en esta ubicación")).toBeVisible();
  });

  it("edita y persiste la ficha del equipo", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><EquipmentPage /></QueryClientProvider>);
    await screen.findAllByText("Sonómetro sintético");
    fireEvent.click(screen.getByRole("button", { name: "Ver detalle de Sonómetro sintético" }));
    const editButton = screen.getByRole("button", { name: "Editar información" });
    await waitFor(() => expect(editButton).toBeEnabled());
    fireEvent.click(editButton);
    const dialog = screen.getByRole("dialog", { name: "Sonómetro sintético" });

    fireEvent.change(within(dialog).getByLabelText("Nombre del equipo"), { target: { value: "Sonómetro actualizado" } });
    await chooseOption(within(dialog).getByLabelText("Tipo de custodia"), "higienista", "Con higienista");
    await chooseOption(await within(dialog).findByLabelText("Responsable / dueño del equipo"), "Laura", "Laura Torres");
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));

    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      "/equipment/equipment-1?project_id=project-1",
      expect.objectContaining({ method: "PATCH" }),
      "test-token",
    ));
    const patchCall = apiMock.mock.calls.find(([, options]) => options?.method === "PATCH");
    expect(JSON.parse(patchCall?.[1]?.body as string)).toMatchObject({
      equipment_name: "Sonómetro actualizado",
      ownership_type: "FREELANCE",
      responsible_advisor_id: "advisor-1",
      owner_name: null,
      expected_version: 1,
    });
    expect(await screen.findByRole("dialog", { name: "Sonómetro actualizado" })).toBeVisible();
  });

  it("permite registrar el responsable de un equipo ubicado en OCA", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><EquipmentPage /></QueryClientProvider>);
    await screen.findAllByText("Sonómetro sintético");
    fireEvent.click(screen.getByRole("button", { name: "Ver detalle de Sonómetro sintético" }));
    const editButton = screen.getByRole("button", { name: "Editar información" });
    await waitFor(() => expect(editButton).toBeEnabled());
    fireEvent.click(editButton);

    fireEvent.change(screen.getByLabelText("Responsable OCA"), { target: { value: "Carlos Ramírez" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));

    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      "/equipment/equipment-1?project_id=project-1",
      expect.objectContaining({ method: "PATCH" }),
      "test-token",
    ));
    const patchCall = apiMock.mock.calls.find(([, options]) => options?.method === "PATCH");
    expect(JSON.parse(patchCall?.[1]?.body as string)).toMatchObject({
      ownership_type: "OCA",
      responsible_advisor_id: null,
      owner_name: "Carlos Ramírez",
    });
  });

  it("en equipos con higienista reemplaza el filtro de proveedor por el de equipo", async () => {
    apiMock.mockImplementation((url: string) => {
      if (url.includes("notifications/summary")) return Promise.resolve({ total_active: 2, actionable: 0, overdue: 0, one_week: 0, one_month: 0, two_months: 0, missing_date: 0 });
      if (url.includes("FREELANCE")) return Promise.resolve([
        { ...equipment, id: "equipment-2", ownership_type: "FREELANCE", responsible_advisor_id: "advisor-1", owner_name: "Laura Torres", equipment_name: "Dosímetro sintético" },
        { ...equipment, id: "equipment-3", ownership_type: "FREELANCE", responsible_advisor_id: "advisor-1", owner_name: "Laura Torres", equipment_name: "Luxómetro sintético" },
      ]);
      return Promise.resolve([equipment]);
    });
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><EquipmentPage /></QueryClientProvider>);
    await screen.findAllByText("Sonómetro sintético");
    fireEvent.click(screen.getByRole("tab", { name: "Con higienista" }));
    await screen.findByRole("button", { name: "Ver detalle de Dosímetro sintético" });

    expect(screen.queryByRole("combobox", { name: "Proveedor de calibración" })).not.toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Responsable / dueño del equipo" })).toBeVisible();
    await chooseOption(screen.getByRole("combobox", { name: "Equipo" }), "luxometro", "Luxómetro sintético");
    expect(screen.getByRole("button", { name: "Ver detalle de Luxómetro sintético" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Ver detalle de Dosímetro sintético" })).not.toBeInTheDocument();
  });

  it("registra un equipo nuevo desde el inventario", async () => {
    apiMock.mockImplementation((url: string, options?: RequestInit) => {
      if (options?.method === "POST") return Promise.resolve({ ...equipment, id: "equipment-2", equipment_name: "Luxómetro nuevo", serial_number: "LUX-002" });
      if (url.includes("notifications/summary")) return Promise.resolve({ total_active: 1, actionable: 0, overdue: 0, one_week: 0, one_month: 0, two_months: 0, missing_date: 1 });
      if (url.includes("/advisors")) return Promise.resolve([advisor]);
      return Promise.resolve([equipment]);
    });
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><EquipmentPage /></QueryClientProvider>);
    await screen.findAllByText("Sonómetro sintético");
    fireEvent.click(screen.getByRole("button", { name: "Registrar equipo" }));
    const dialog = screen.getByRole("dialog", { name: "Registrar equipo" });
    fireEvent.change(within(dialog).getByLabelText("Nombre del equipo"), { target: { value: "Luxómetro nuevo" } });
    fireEvent.change(within(dialog).getByLabelText("Serial"), { target: { value: "LUX-002" } });
    fireEvent.change(within(dialog).getByLabelText("Responsable OCA"), { target: { value: "Responsable de bodega" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar equipo" }));

    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      "/equipment?project_id=project-1",
      expect.objectContaining({ method: "POST" }),
      "test-token",
    ));
    const createCall = apiMock.mock.calls.find(([, options]) => options?.method === "POST");
    expect(JSON.parse(createCall?.[1]?.body as string)).toMatchObject({
      ownership_type: "OCA",
      equipment_name: "Luxómetro nuevo",
      serial_number: "LUX-002",
      owner_name: "Responsable de bodega",
    });
    expect(screen.queryByRole("dialog", { name: "Registrar equipo" })).not.toBeInTheDocument();
  });
});
