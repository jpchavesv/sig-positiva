import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CatalogItem } from "../types";
import { AdminPage } from "./AdminPage";

const mocks = vi.hoisted(() => ({ api: vi.fn(), manage: true }));
vi.mock("../api", async () => ({ ...await vi.importActual<typeof import("../api")>("../api"), api: mocks.api }));
vi.mock("../auth", () => ({ useAuth: () => ({ projectId: "project-1", session: { access_token: "synthetic-token", projects: [{ id: "project-1", permission_codes: ["catalog.read", ...(mocks.manage ? ["catalog.manage"] : [])] }] } }) }));
const item: CatalogItem = { id: "catalog-1", code: "SYN-512", description: "Actividad sintética de catálogo", declared_minimum_points: "3.00", written_minimum_points: "4.00", is_active: true, version: 1, review_status: "PROVISIONAL" };
let rows: CatalogItem[];
function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(<QueryClientProvider client={client}><AdminPage /></QueryClientProvider>);
}
describe("Administración del catálogo", () => {
  beforeEach(() => {
    mocks.manage = true; rows = [{ ...item }]; mocks.api.mockReset();
    mocks.api.mockImplementation((path: string, options: RequestInit) => {
      if (options.method === "POST") { const created = { ...item, ...JSON.parse(options.body as string), id: "catalog-2", version: 1 }; rows.push(created); return Promise.resolve(created); }
      if (options.method === "PATCH") { const payload = JSON.parse(options.body as string); const updated = { ...rows[0], ...payload, version: 2 }; rows[0] = updated; return Promise.resolve(updated); }
      if (!path.includes("/catalog/activities")) throw new Error("No debe consultar las reglas de negocio");
      return Promise.resolve([...rows]);
    });
  });
  it("retira las reglas y permite crear una actividad con mínimos separados", async () => {
    renderPage();
    expect(await screen.findByText("SYN-512")).toBeVisible();
    expect(screen.queryByText("Reglas de negocio")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Agregar actividad" }));
    const dialog = screen.getByRole("dialog", { name: "Agregar actividad al catálogo" });
    fireEvent.change(within(dialog).getByLabelText("Código de actividad"), { target: { value: "syn-513" } });
    fireEvent.change(within(dialog).getByLabelText("Descripción de la actividad"), { target: { value: "Otra actividad sintética" } });
    fireEvent.change(within(dialog).getByLabelText("Mínimo operativo de puntos"), { target: { value: "3.50" } });
    fireEvent.change(within(dialog).getByLabelText("Mínimo técnico de puntos"), { target: { value: "5.25" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Guardar cambios" }));
    expect(await screen.findByText("SYN-513")).toBeVisible();
    const call = mocks.api.mock.calls.find(([, options]) => options.method === "POST");
    expect(JSON.parse(call![1].body)).toEqual({ code: "SYN-513", description: "Otra actividad sintética", declared_minimum_points: "3.50", written_minimum_points: "5.25", is_active: true });
    expect(mocks.api.mock.calls.every(([path]) => !path.includes("business-rules"))).toBe(true);
  });
  it("edita la descripción y mínimos con control de versión", async () => {
    renderPage(); await screen.findByText("SYN-512");
    fireEvent.click(screen.getByRole("button", { name: "Editar SYN-512" }));
    const dialog = screen.getByRole("dialog", { name: "Editar actividad del catálogo" });
    fireEvent.change(within(dialog).getByLabelText("Descripción de la actividad"), { target: { value: "Descripción corregida sintética" } });
    fireEvent.change(within(dialog).getByLabelText("Mínimo técnico de puntos"), { target: { value: "6" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Guardar cambios" }));
    expect(await screen.findByText("Descripción corregida sintética", { selector: "td" })).toBeVisible();
    const call = mocks.api.mock.calls.find(([, options]) => options.method === "PATCH");
    expect(call![0]).toBe("/catalog/activities/catalog-1?project_id=project-1");
    expect(JSON.parse(call![1].body)).toMatchObject({ expected_version: 1, written_minimum_points: "6", declared_minimum_points: "3.00" });
  });
  it("habilita y deshabilita sin quitar el registro del catálogo", async () => {
    renderPage(); await screen.findByText("SYN-512");
    fireEvent.click(screen.getByRole("button", { name: "Deshabilitar SYN-512" }));
    await screen.findByText("Actividad deshabilitada para nuevos registros.");
    expect(screen.getByText("SYN-512")).toBeVisible();
    fireEvent.click(await screen.findByRole("button", { name: "Habilitar SYN-512" }));
    await screen.findByText("Actividad habilitada.");
    expect(screen.getByRole("button", { name: "Deshabilitar SYN-512" })).toBeVisible();
  });
  it("mantiene los datos editados si falla el guardado y permite cancelar", async () => {
    renderPage(); await screen.findByText("SYN-512");
    fireEvent.click(screen.getByRole("button", { name: "Editar SYN-512" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Código de actividad"), { target: { value: "SYN-DUPLICATE" } });
    mocks.api.mockRejectedValueOnce(new Error("El código de actividad ya existe"));
    fireEvent.click(within(dialog).getByRole("button", { name: "Guardar cambios" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("ya existe");
    expect(within(dialog).getByLabelText("Código de actividad")).toHaveValue("SYN-DUPLICATE");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByText("SYN-512")).toBeVisible();
  });
  it("solo muestra consulta para perfiles sin permiso de administración", async () => {
    mocks.manage = false; renderPage(); await screen.findByText("SYN-512");
    expect(screen.queryByRole("button", { name: "Agregar actividad" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Editar SYN/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Deshabilitar/ })).not.toBeInTheDocument();
  });
});
