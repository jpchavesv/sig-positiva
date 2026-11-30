import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DocumentActions } from "./DocumentActions";

const files = vi.hoisted(() => ({ documentBlob: vi.fn(), downloadDocument: vi.fn() }));
vi.mock("../api", () => files);
vi.mock("./PdfPreview", () => ({ default: ({ filename }: { filename: string }) => <canvas role="img" aria-label={`Documento PDF: ${filename}`} /> }));
describe("DocumentActions", () => {
  beforeEach(() => {
    files.documentBlob.mockReset(); files.downloadDocument.mockReset();
    const header = new Uint8Array([37, 80, 68, 70, 45, 49, 46, 52]);
    const blob = new Blob([header], { type: "application/pdf" });
    Object.defineProperty(blob, "slice", { value: () => ({ arrayBuffer: async () => header.buffer }) });
    files.documentBlob.mockResolvedValue(blob);
    files.downloadDocument.mockResolvedValue(undefined);
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: vi.fn(() => "blob:synthetic-preview") });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: vi.fn() });
  });
  it("abre el PDF autenticado y libera la vista previa al cerrar", async () => {
    render(<DocumentActions path="/support?project_id=project-1" filename="soporte.pdf" token="synthetic-token" />);
    fireEvent.click(screen.getByRole("button", { name: "Vista previa" }));
    expect(await screen.findByRole("img", { name: "Documento PDF: soporte.pdf" })).toBeInTheDocument();
    expect(files.documentBlob).toHaveBeenCalledWith("/support?project_id=project-1&preview=true", "synthetic-token", expect.any(AbortSignal));
    fireEvent.click(screen.getByRole("button", { name: "Cerrar vista previa" }));
    await waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:synthetic-preview"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
  it("descarga el original y permite reintentar un error de lectura", async () => {
    files.documentBlob.mockRejectedValueOnce(new Error("Archivo temporalmente no disponible"));
    render(<DocumentActions path="/support?project_id=project-1" filename="soporte.pdf" token="synthetic-token" />);
    fireEvent.click(screen.getByRole("button", { name: "Descargar" }));
    await waitFor(() => expect(files.downloadDocument).toHaveBeenCalledWith("/support?project_id=project-1", "soporte.pdf", "synthetic-token"));
    fireEvent.click(screen.getByRole("button", { name: "Vista previa" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("temporalmente");
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("img", { name: "Documento PDF: soporte.pdf" })).toBeInTheDocument();
  });
});
