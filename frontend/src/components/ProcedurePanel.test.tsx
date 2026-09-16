import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProcedurePanel } from "./ProcedurePanel";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  return { ...actual, api: apiMock };
});

const phase = (order: number, code: string, name: string) => ({
  order,
  code,
  name,
  completed: 0,
  total: 1,
  progress_percent: 0,
  tasks: [],
});

describe("ProcedurePanel", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockImplementation((url: string) => {
      if (url.includes("/attachments")) return Promise.resolve([]);
      return Promise.resolve({
        activity_id: "activity-1",
        procedure_version: 1,
        completed: 12,
        total: 97,
        progress_percent: 12,
        phases: [
          phase(1, "RECEPTION_VALIDATION", "Recepción y validación"),
          phase(2, "INTERNAL_RECORDS", "Registro en el SIG"),
          phase(3, "ADVISOR_SELECTION", "Selección del asesor"),
        ],
        closure_checks: [],
      });
    });
  });

  it("oculta las fases consolidadas y conserva la ruta operativa siguiente", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <ProcedurePanel activityId="activity-1" projectId="project-1" token="test-token" />
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Selección del asesor")).toBeVisible();
    expect(screen.queryByText("Recepción y validación")).not.toBeInTheDocument();
    expect(screen.queryByText("Registro en el SIG")).not.toBeInTheDocument();
  });
});
