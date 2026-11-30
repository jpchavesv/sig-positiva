import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { ActivityTable } from "./ActivityTable";

const activity = {
  id: "00000000-0000-0000-0000-000000000001",
  company_name: "Empresa Sintética",
  company_tax_id: "900000000-0",
  activity_code: "DEMO-HIG-001",
  description: "Medición sintética",
  workflow_stage: "SCHEDULED",
  quality_status: "NEEDS_REVIEW",
  scheduled_date: "2026-09-11",
  authorized_points: "3",
  legacy_ops: "OPS-DEMO",
  version: 1,
};

describe("ActivityTable", () => {
  it("presenta empresa, estado y enlace de detalle; calidad se consulta en informes", () => {
    render(<MemoryRouter><ActivityTable activities={[activity]} /></MemoryRouter>);
    expect(screen.getByText("Empresa Sintética")).toBeInTheDocument();
    expect(screen.getByText("Asignada al higienista")).toBeInTheDocument();
    expect(screen.queryByText("Requiere revisión")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver detalle" })).toHaveAttribute(
      "href", `/actividades/${activity.id}`,
    );
  });

  it("muestra un estado vacío legible", () => {
    render(<MemoryRouter><ActivityTable activities={[]} /></MemoryRouter>);
    expect(screen.getByText(/No hay actividades/)).toBeInTheDocument();
  });
});

