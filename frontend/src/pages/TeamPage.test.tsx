import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TeamPage } from "./TeamPage";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  return { ...actual, api: apiMock };
});

vi.mock("../auth", () => ({
  useAuth: () => ({
    session: {
      access_token: "test-token",
      projects: [{ id: "project-1", permission_codes: ["advisor.read", "advisor.manage"] }],
    },
    projectId: "project-1",
  }),
}));

const advisors = [{
  id: "advisor-1",
  full_name: "Laura Torres",
  document_number: "10203040",
  email: "laura@example.test",
  city: "Bogotá",
  license_number: "LIC-001",
  license_expires_on: "2027-06-20",
  competencies: ["Ruido", "Iluminación"],
  is_available: true,
  is_active: true,
  version: 1,
}];

const advisorDetail = {
  ...advisors[0],
  documents: [{
    id: "document-1",
    advisor_id: "advisor-1",
    document_type: "EPS_CERTIFICATE",
    original_filename: "certificado-eps.pdf",
    detected_media_type: "application/pdf",
    size_bytes: 1024,
    uploaded_by_id: "user-1",
    created_at: "2026-11-10T15:00:00Z",
    replaced_at: null,
    is_current: true,
  }],
  document_status: { present_types: ["EPS_CERTIFICATE"], missing_types: ["ARL_CERTIFICATE", "PROFESSIONAL_LICENSE", "IDENTITY_DOCUMENT"] },
};

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}><TeamPage /></QueryClientProvider>);
}

describe("TeamPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockImplementation((url: string) => Promise.resolve(url.includes("/advisors/advisor-1") ? advisorDetail : advisors));
  });

  it("filtra el directorio y abre la ficha completa", async () => {
    renderPage();
    expect(await screen.findByText("Laura Torres")).toBeVisible();

    fireEvent.change(screen.getByRole("searchbox", { name: "Buscar asesor" }), { target: { value: "sin coincidencia" } });
    expect(screen.getByText("No hay coincidencias")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Limpiar filtros" }));

    fireEvent.click(screen.getByRole("button", { name: "Ver ficha de Laura Torres" }));
    expect(screen.getByRole("dialog", { name: "Laura Torres" })).toBeVisible();
    expect(screen.getByText("10203040")).toBeVisible();
    expect(await screen.findByText("certificado-eps.pdf")).toBeVisible();
    expect(screen.getByText("Certificado EPS")).toBeVisible();
  });

  it("edita y persiste la información de la ficha", async () => {
    apiMock.mockImplementation((url: string, options?: RequestInit) => {
      if (options?.method === "PATCH") return Promise.resolve({ ...advisors[0], city: "Medellín", is_available: false, version: 2 });
      return Promise.resolve(url.includes("/advisors/advisor-1") ? advisorDetail : advisors);
    });
    renderPage();
    await screen.findByText("Laura Torres");
    fireEvent.click(screen.getByRole("button", { name: "Ver ficha de Laura Torres" }));
    const editButton = screen.getByRole("button", { name: "Editar información" });
    await waitFor(() => expect(editButton).toBeEnabled());
    fireEvent.click(editButton);
    const dialog = screen.getByRole("dialog", { name: "Laura Torres" });

    fireEvent.change(within(dialog).getByLabelText("Ciudad"), { target: { value: "Medellín" } });
    fireEvent.change(within(dialog).getByLabelText("Disponibilidad"), { target: { value: "unavailable" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));

    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      "/advisors/advisor-1?project_id=project-1",
      expect.objectContaining({ method: "PATCH" }),
      "test-token",
    ));
    const patchCall = apiMock.mock.calls.find(([, options]) => options?.method === "PATCH");
    expect(JSON.parse(patchCall?.[1]?.body as string)).toMatchObject({ city: "Medellín", is_available: false, expected_version: 1 });
    expect(await within(dialog).findByText("Medellín")).toBeVisible();
    expect(within(dialog).getByText("No disponible")).toBeVisible();
  });

  it("valida los adjuntos opcionales antes de cargarlos", async () => {
    renderPage();
    await screen.findByText("Laura Torres");
    fireEvent.click(screen.getByRole("button", { name: "Registrar asesor" }));

    expect(screen.getByRole("dialog", { name: "Registrar asesor" })).toBeVisible();
    expect(screen.getByLabelText("Número de documento")).toBeRequired();
    expect(screen.getByText("Los documentos son opcionales y también pueden cargarse después.")).toBeVisible();
    expect(apiMock).toHaveBeenCalledTimes(1);

    const invalidFile = new File(["texto"], "soporte.txt", { type: "text/plain" });
    fireEvent.change(screen.getByLabelText("Seleccionar PDF: Certificado EPS"), { target: { files: [invalidFile] } });
    expect(screen.getByText("Seleccione un archivo PDF.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Guardar asesor" })).toBeDisabled();
  });

  it("registra un asesor sin exigir documentos", async () => {
    const created = {
      ...advisors[0],
      id: "advisor-2",
      full_name: "Carlos Ramírez",
      document_number: "55667788",
      email: "carlos@example.test",
    };
    apiMock.mockImplementation((url: string, options?: RequestInit) => {
      if (options?.method === "POST" && url === "/advisors?project_id=project-1") return Promise.resolve(created);
      return Promise.resolve(url.includes("/advisors/advisor-1") ? advisors[0] : advisors);
    });
    renderPage();
    await screen.findByText("Laura Torres");
    fireEvent.click(screen.getByRole("button", { name: "Registrar asesor" }));
    const dialog = screen.getByRole("dialog", { name: "Registrar asesor" });
    fireEvent.change(within(dialog).getByLabelText("Nombre completo"), { target: { value: "Carlos Ramírez" } });
    fireEvent.change(within(dialog).getByLabelText("Número de documento"), { target: { value: "55667788" } });
    fireEvent.change(within(dialog).getByLabelText("Correo"), { target: { value: "carlos@example.test" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar asesor" }));

    await waitFor(() => expect(apiMock).toHaveBeenCalledWith(
      "/advisors?project_id=project-1",
      expect.objectContaining({ method: "POST" }),
      "test-token",
    ));
    const createCall = apiMock.mock.calls.find(([url, options]) => url === "/advisors?project_id=project-1" && options?.method === "POST");
    expect(JSON.parse(createCall?.[1]?.body as string)).toMatchObject({
      full_name: "Carlos Ramírez",
      document_number: "55667788",
      email: "carlos@example.test",
    });
    expect(await screen.findByText("El asesor fue registrado correctamente.")).toBeVisible();
    expect(screen.queryByRole("dialog", { name: "Registrar asesor" })).not.toBeInTheDocument();
  });
});
