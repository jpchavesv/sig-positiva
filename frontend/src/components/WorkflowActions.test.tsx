import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ActivityDetail } from "../types";
import { WorkflowActions } from "./WorkflowActions";

const apiMock = vi.hoisted(() => vi.fn());
vi.mock("../api", async () => ({
  ...await vi.importActual<typeof import("../api")>("../api"),
  api: apiMock,
}));

const activity = {
  id: "activity-1",
  workflow_stage: "EXECUTED",
  assignment_status: "ACCEPTED",
  executed_points: "3",
  authorized_points: "5",
  pending_points: "2",
  points_resolution_status: "RELEASED",
  allowed_transitions: ["APPROVALS_PENDING"],
  approvals: [
    { code: "CLIENT_SIGNATURE", label: "Firma cliente", completed: false, completed_at: null },
    { code: "EIS_APPROVAL", label: "Aprobación EIS", completed: false, completed_at: null },
    { code: "LAB_APPROVAL", label: "Aprobación laboratorio", completed: false, completed_at: null },
  ],
  all_approved: false,
  version: 8,
} as ActivityDetail;

function renderPanel(value: ActivityDetail = activity) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(<QueryClientProvider client={client}><ObservedPanel initial={value} /></QueryClientProvider>);
}

function ObservedPanel({ initial }: { initial: ActivityDetail }) {
  const query = useQuery({ queryKey: ["activity", initial.id, "project-1"], initialData: initial, enabled: false, queryFn: async () => initial });
  return <WorkflowActions key={query.data.version} activity={query.data} projectId="project-1" token="test-token" canTransition />;
}

describe("WorkflowActions", () => {
  beforeEach(() => { apiMock.mockReset(); apiMock.mockResolvedValue({}); });

  it("guarda las aprobaciones independientemente y conserva las ya marcadas", async () => {
    const withEis = activity.approvals.map((check) => check.code === "EIS_APPROVAL" ? { ...check, completed: true, completed_at: "2026-11-19T15:00:00Z" } : check);
    const withLab = withEis.map((check) => check.code === "LAB_APPROVAL" ? { ...check, completed: true, completed_at: "2026-11-19T15:01:00Z" } : check);
    apiMock.mockResolvedValueOnce({ approvals: withEis, all_approved: false, workflow_stage: "APPROVALS_PENDING", version: 9 });
    apiMock.mockResolvedValueOnce({ approvals: withLab, all_approved: false, workflow_stage: "APPROVALS_PENDING", version: 10 });
    renderPanel();
    expect(screen.getByRole("checkbox", { name: /^Firma cliente/ })).toBeEnabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /^Aprobación EIS/ }));
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      "/activities/activity-1/approvals/EIS_APPROVAL?project_id=project-1",
      expect.objectContaining({ method: "PATCH" }),
      "test-token",
    ));
    expect(JSON.parse(apiMock.mock.calls[0][1].body)).toEqual({
      completed: true, note: null, expected_version: 8,
    });
    await waitFor(() => expect(screen.getByRole("checkbox", { name: /^Aprobación EIS/ })).toBeChecked());
    fireEvent.click(screen.getByRole("checkbox", { name: /^Aprobación laboratorio/ }));
    await waitFor(() => expect(screen.getByRole("checkbox", { name: /^Aprobación laboratorio/ })).toBeChecked());
    expect(screen.getByRole("checkbox", { name: /^Aprobación EIS/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /^Firma cliente/ })).not.toBeChecked();
    expect(JSON.parse(apiMock.mock.calls[1][1].body)).toMatchObject({ expected_version: 9 });
  });

  it("permite registrar aprobaciones con saldo pendiente pero bloquea el avance a facturación", () => {
    renderPanel({ ...activity, workflow_stage: "APPROVALS_PENDING", allowed_transitions: ["READY_TO_BILL"], points_resolution_status: "PENDING_REVIEW" });
    expect(screen.getByRole("checkbox", { name: /^Aprobación laboratorio/ })).toBeEnabled();
    expect(screen.queryByLabelText("Nuevo estado")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Motivo")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Registrar facturación" })).toBeDisabled();
    expect(screen.getByText(/Resuelva también el saldo/)).toBeVisible();
    expect(apiMock).not.toHaveBeenCalled();
  });

  it("espera la ejecución para habilitar las aprobaciones", () => {
    renderPanel({ ...activity, workflow_stage: "ASSIGNMENT_IN_PROGRESS", assignment_status: "PROPOSED", executed_points: null, pending_points: null, allowed_transitions: ["SCHEDULED"] });
    expect(screen.getByText(/Registre primero la ejecución/)).toBeVisible();
    expect(screen.getByRole("checkbox", { name: /^Firma cliente/ })).toBeDisabled();
  });

  it("habilita la facturación al completar las tres aprobaciones", async () => {
    apiMock.mockResolvedValue({});
    renderPanel({ ...activity, workflow_stage: "READY_TO_BILL", all_approved: true, approvals: activity.approvals.map((c) => ({ ...c, completed: true })) });
    fireEvent.click(screen.getByRole("button", { name: "Registrar facturación" }));
    await waitFor(() => expect(apiMock).toHaveBeenCalled());
    expect(JSON.parse(apiMock.mock.calls[0][1].body)).toMatchObject({ new_status: "BILLED", expected_version: 8 });
  });
});
