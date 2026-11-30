import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AssignmentPanel } from "./AssignmentPanel";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  return { ...actual, api: apiMock };
});

const advisor = {
  id: "advisor-1",
  full_name: "Asesora de prueba",
  email: "asesora@example.test",
  city: "Bogotá",
  license_number: "LIC-001",
  license_expires_on: null,
  competencies: ["Higiene"],
  is_available: true,
  is_active: true,
};

describe("AssignmentPanel", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockImplementation((url: string) => {
      if (url.startsWith("/advisors")) return Promise.resolve([advisor]);
      return Promise.resolve({
        id: "assignment-1",
        activity_id: "activity-1",
        advisor_id: advisor.id,
        advisor_name: advisor.full_name,
        advisor_email: advisor.email,
        external_activity_id: "ACT-001",
        status: "ACCEPTED",
        uses_oca_equipment: true,
        scheduled_start: "2026-10-01T13:00:00Z",
        scheduled_end: null,
        location: "Sede principal",
        notes: null,
        accepted_at: "2026-09-16T12:00:00Z",
        version: 1,
      });
    });
  });

  it("muestra el asesor guardado, bloquea los campos y omite la fecha fin", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <AssignmentPanel activityId="activity-1" projectId="project-1" token="test-token" />
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("status")).toHaveTextContent("Asesor asignado");
    expect(screen.getByLabelText("Asesor")).toHaveValue(`${advisor.full_name} · ${advisor.city}`);
    expect(screen.getByLabelText("Asesor")).toBeDisabled();
    expect(screen.getByLabelText("Estado")).toBeDisabled();
    expect(screen.getByLabelText(/^Equipos OCA/)).toBeDisabled();
    expect(screen.getByLabelText(/^Equipos OCA/)).toHaveValue("YES");
    expect(screen.getByLabelText("Inicio")).toBeDisabled();
    expect(screen.getByLabelText("Lugar")).toBeDisabled();
    expect(screen.queryByLabelText("Fin")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar asignación" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Modificar asignación" }));
    expect(screen.getByLabelText("Asesor")).toBeEnabled();
    expect(screen.getByRole("button", { name: "Guardar cambios" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Cancelar cambios" })).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Cancelar cambios" }));
    expect(screen.getByLabelText("Asesor")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Desasignar asesor" })).toBeVisible();
  });
});
