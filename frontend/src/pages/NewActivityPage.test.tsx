import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { chooseOption } from "../test/chooseOption";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NewActivityPage } from "./NewActivityPage";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  return { ...actual, api: apiMock };
});

vi.mock("../auth", () => ({
  useAuth: () => ({
    session: { access_token: "test-token", projects: [{ id: "project-1", permission_codes: ["catalog.read", "catalog.manage"] }] },
    projectId: "project-1",
  }),
}));

const catalog = [{
  id: "catalog-1",
  code: "ACT-001",
  description: "Medición higiénica definida en el catálogo",
  declared_minimum_points: "1",
  written_minimum_points: "1",
  review_status: "APPROVED",
}];

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/actividades/nueva"]}>
        <Routes>
          <Route path="/actividades/nueva" element={<NewActivityPage />} />
          <Route path="/actividades" element={<h1>Bandeja de actividades</h1>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("NewActivityPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockResolvedValue(catalog);
  });

  it("completa la descripción desde el catálogo y restringe los puntos a enteros", async () => {
    renderPage();
    await chooseOption(screen.getByLabelText("Código de actividad"), "001", "ACT-001");

    expect(screen.getByLabelText(/^Descripción/)).toHaveValue(catalog[0].description);
    expect(screen.getByLabelText(/^Descripción/)).toHaveAttribute("readonly");
    expect(screen.getByLabelText("Puntos autorizados")).toHaveAttribute("step", "1");
    expect(screen.getByLabelText("Puntos autorizados")).toHaveAttribute("min", "1");
    expect(screen.getByLabelText(/^ID externo de actividad/)).toBeDisabled();
    expect(screen.getByLabelText("Nombre EIS")).toBeVisible();
    expect(screen.getByLabelText(/^Soporte PDF de ALISSTA/)).toHaveAttribute("accept", "application/pdf,.pdf");
  });

  it("identifica en rojo cada dato inválido", async () => {
    renderPage();
    fireEvent.focus(screen.getByLabelText("Código de actividad"));
    await screen.findByRole("option", { name: "ACT-001" });
    fireEvent.blur(screen.getByLabelText("Código de actividad"));
    fireEvent.change(screen.getByLabelText("Puntos autorizados"), {
      target: { value: "1.5" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Crear actividad" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Revise los campos marcados en rojo");
    expect(screen.getByRole("spinbutton", { name: /^Puntos autorizados/ })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Ingrese un número entero mayor que cero.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /^Contacto EIS/ })).toHaveAttribute("aria-invalid", "true");
  });

  it("permite descartar el formulario aun cuando esté incompleto", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Descartar y cerrar" }));
    expect(await screen.findByRole("heading", { name: "Bandeja de actividades" })).toBeVisible();
  });

  it("permite registrar un código cuando el catálogo está vacío", async () => {
    const created = { ...catalog[0], id: "catalog-2", code: "ACT-002" };
    apiMock.mockImplementation((_url: string, options?: RequestInit) => (
      options?.method === "POST" ? Promise.resolve(created) : Promise.resolve([])
    ));
    renderPage();
    expect(await screen.findByText("No hay códigos registrados")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Registrar código" }));
    const dialog = screen.getByRole("dialog", { name: "Registrar código de actividad" });
    fireEvent.change(within(dialog).getByLabelText("Código"), { target: { value: "act-002" } });
    fireEvent.change(within(dialog).getByLabelText("Descripción"), { target: { value: "Medición autorizada" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar código" }));

    await waitFor(() => expect(screen.getByLabelText("Código de actividad")).toHaveValue("ACT-002"));
    expect(screen.getByLabelText(/^Descripción/)).toHaveValue("Medición higiénica definida en el catálogo");
  });
});
