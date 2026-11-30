import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { SearchableSelect } from "./SearchableSelect";

function Example() {
  const [value, setValue] = useState("");
  return <label>Código<SearchableSelect required name="code" value={value} onChange={(event) => setValue(event.target.value)}><option value="">Seleccione</option><option value="H-PA-510">H-PA-510 · Iluminación</option><option value="H-PA-512">H-PA-512 · Ruido</option></SearchableSelect></label>;
}
describe("SearchableSelect", () => {
  it("filtra por número parcial y permite seleccionar con el teclado", () => {
    render(<Example />); const input = screen.getByRole("combobox", { name: "Código" });
    fireEvent.focus(input); fireEvent.change(input, { target: { value: "512" } });
    expect(screen.getByRole("option", { name: /512/ })).toBeVisible();
    expect(screen.queryByRole("option", { name: /510/ })).not.toBeInTheDocument();
    fireEvent.keyDown(input, { key: "Enter" });
    expect(input).toHaveValue("H-PA-512 · Ruido");
    expect(document.querySelector('input[name="code"]')).toHaveValue("H-PA-512");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
  it("busca sin depender de tildes y permite cancelar sin cambiar la selección", () => {
    render(<Example />); const input = screen.getByRole("combobox", { name: "Código" });
    fireEvent.focus(input); fireEvent.change(input, { target: { value: "iluminacion" } });
    expect(screen.getByRole("option", { name: /Iluminación/ })).toBeVisible();
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.click(input); fireEvent.change(input, { target: { value: "sin coincidencia" } });
    expect(screen.getByText("Sin coincidencias")).toBeVisible();
    fireEvent.keyDown(input, { key: "Escape" });
    expect(input).toHaveValue("H-PA-510 · Iluminación");
  });
  it("impide seleccionar una opción deshabilitada", () => {
    const change = vi.fn();
    render(<label>Filtro<SearchableSelect value="" onChange={change}><option disabled value="A">Inactiva</option></SearchableSelect></label>);
    fireEvent.focus(screen.getByRole("combobox")); fireEvent.click(screen.getByRole("option"));
    expect(change).not.toHaveBeenCalled();
  });
});
