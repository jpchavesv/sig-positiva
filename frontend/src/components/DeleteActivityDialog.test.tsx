import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Activity } from "../types";
import { DeleteActivityDialog } from "./DeleteActivityDialog";

const apiMock = vi.hoisted(() => vi.fn());
vi.mock("../api", async () => ({ ...await vi.importActual<typeof import("../api")>("../api"), api: apiMock }));

const activity = { id: "activity-1", company_name: "Empresa Sintética", activity_code: "SYNTHETIC-001", version: 4 } as Activity;

describe("DeleteActivityDialog", () => {
  beforeEach(() => { apiMock.mockReset(); });

  it("solicita motivo y confirmación antes de retirar la actividad", async () => {
    apiMock.mockResolvedValue({ activity_id: activity.id, workflow_stage: "DELETED", version: 5 });
    const onDeleted = vi.fn();
    const onClose = vi.fn();
    render(<QueryClientProvider client={new QueryClient()}><DeleteActivityDialog activity={activity} projectId="project-1" token="test-token" onClose={onClose} onDeleted={onDeleted} /></QueryClientProvider>);
    expect(screen.getByRole("button", { name: "Confirmar eliminación" })).toBeDisabled();
    expect(apiMock).not.toHaveBeenCalled();
    expect(screen.getByText(/Su historial y documentos se conservarán/)).toBeVisible();
    fireEvent.change(screen.getByLabelText("Motivo de eliminación"), { target: { value: "Registro duplicado" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirmar eliminación" }));
    await waitFor(() => expect(onDeleted).toHaveBeenCalledOnce());
    expect(onClose).toHaveBeenCalledOnce();
    expect(apiMock).toHaveBeenCalledWith("/activities/activity-1?project_id=project-1", expect.objectContaining({ method: "DELETE" }), "test-token");
    expect(JSON.parse(apiMock.mock.calls[0][1].body)).toEqual({ reason: "Registro duplicado", expected_version: 4 });
  });

  it("permite cancelar sin eliminar registros", () => {
    const onClose = vi.fn();
    render(<QueryClientProvider client={new QueryClient()}><DeleteActivityDialog activity={activity} projectId="project-1" token="test-token" onClose={onClose} /></QueryClientProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(onClose).toHaveBeenCalledOnce();
    expect(apiMock).not.toHaveBeenCalled();
  });
});
