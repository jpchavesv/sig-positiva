import { test, expect } from "@playwright/test";

test("alta nativa, catálogos y procedimiento auditable", async ({ page }) => {
  const email = process.env.E2E_EMAIL ?? "admin@example.test";
  const password = process.env.E2E_PASSWORD;
  const marker = Date.now().toString();
  const companyName = `Empresa Sintética ${marker} S.A.S.`;
  test.skip(!password, "E2E_PASSWORD debe identificar un administrador local");

  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(email);
  await page.getByLabel("Contraseña").fill(password!);
  await page.getByRole("button", { name: "Ingresar" }).click();
  await expect(page.getByRole("heading", { name: "Resumen del contrato" })).toBeVisible();
  await expect(page.getByRole("link", { name: /importar/i })).toHaveCount(0);

  await page.getByRole("link", { name: "Inventario de equipos" }).click();
  await expect(page.getByRole("heading", { name: "Inventario de equipos", exact: true })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Equipos OCA" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Con higienista" })).toBeVisible();
  await page.getByRole("link", { name: "Resumen" }).click();

  await page.getByRole("link", { name: "Equipo asesor" }).click();
  await page.getByRole("button", { name: "Registrar asesor" }).click();
  await expect(page.getByRole("dialog", { name: "Registrar asesor" })).toBeVisible();
  await expect(page.getByLabel("Número de documento")).toBeRequired();
  await expect(page.getByText("Los documentos son opcionales y también pueden cargarse después.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Guardar asesor" })).toBeEnabled();
  await page.getByRole("button", { name: "Cerrar panel" }).click();

  await page.getByRole("link", { name: "Nueva actividad" }).click();
  await page.getByLabel("Registro de autorización").fill(`AUT-${marker}`);
  await page.getByLabel("OPS").fill(`OPS-${marker}`);
  await page.getByLabel("NIT").fill(marker);
  await page.getByLabel("Razón social").fill(companyName);
  await page.getByLabel("Ciudad").fill("Bogotá");
  await page.getByLabel("Contacto empresa").fill("Contacto Sintético");
  await page.getByLabel("Nombre EIS").fill("EIS Sintético");
  await page.getByLabel("Contacto EIS").fill("Contacto EIS Sintético");
  await page.getByLabel("Correo EIS").fill(`eis-${marker}@example.test`);
  await page.getByLabel("Código de actividad").click();
  await page.getByRole("option").first().click();
  await page.getByLabel("Puntos autorizados").fill("2");
  await expect(page.getByLabel("Descripción")).not.toHaveValue("");
  await page.getByLabel(/^Soporte PDF de ALISSTA/).setInputFiles({ name: "soporte-alissta.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n%%EOF") });
  await page.getByRole("button", { name: "Crear actividad", exact: true }).click();

  await expect(page.getByRole("heading", { name: companyName })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ruta integral de la actividad" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Editar datos" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Control de puntos" })).toBeVisible();
  await expect(page.getByText("Recepción y validación", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Registro en el SIG", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Proceso de asignación").first()).toBeVisible();
  await page.goto("/importar");
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Resumen del contrato" })).toBeVisible();
});
