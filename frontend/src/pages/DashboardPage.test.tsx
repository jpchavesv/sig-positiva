import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router";
import { DashboardPage } from "./DashboardPage";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  return { ...actual, api: apiMock };
});

vi.mock("../auth", () => ({
  useAuth: () => ({ session: { access_token: "test-token" }, projectId: "project-1" }),
}));

describe("DashboardPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockResolvedValue({
      total_activities: 3,
      needs_review: 0,
      stages: [],
      procedure_completed: 0,
      procedure_total: 0,
      blocked_controls: 0,
      positive_value_total: "450000.00",
      authorization_summaries: [
        { authorization_record: "AUT-001", activity_count: 2, positive_value_total: "300000.00" },
        { authorization_record: "AUT-002", activity_count: 1, positive_value_total: "150000.00" },
      ],
    });
  });

  it("muestra el valor total Positiva agrupado por registro de autorización", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<MemoryRouter><QueryClientProvider client={queryClient}><DashboardPage /></QueryClientProvider></MemoryRouter>);

    expect(await screen.findByRole("heading", { name: "Resumen por registro de autorización" })).toBeVisible();
    expect(screen.getByText("AUT-001")).toBeVisible();
    expect(screen.getByText("AUT-002")).toBeVisible();
    expect(screen.getAllByText(/450\.000/).length).toBeGreaterThan(0);
    expect(screen.getByText(/300\.000/)).toBeVisible();
    expect(screen.getByText(/150\.000/)).toBeVisible();
  });
});
