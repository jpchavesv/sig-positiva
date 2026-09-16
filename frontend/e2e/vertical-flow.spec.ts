import { test, expect } from "@playwright/test";

test("alta nativa, asignación y procedimiento auditable", async ({ page }) => {
  const email = process.env.E2E_EMAIL ?? "admin@example.test";
  const password = process.env.E2E_PASSWORD;
  const marker = Date.now().toString();
  const advisorName = `Asesora Sintética ${marker}`;
  const companyName = `Empresa Sintética ${marker} S.A.S.`;
  test.skip(!password, "E2E_PASSWORD debe identificar un administrador local");

  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(email);
  await page.getByLabel("Contraseña").fill(password!);
  await page.getByRole("button", { name: "Ingresar" }).click();
  await expect(page.getByRole("heading", { name: "Resumen del contrato" })).toBeVisible();
  await expect(page.getByRole("link", { name: /importar/i })).toHaveCount(0);

  await page.getByRole("link", { name: "Equipo asesor" }).click();
  await page.getByLabel("Nombre completo").fill(advisorName);
  await page.getByLabel("Correo").fill(`asesora-${marker}@example.test`);
  await page.getByLabel("Ciudad").fill("Bogotá");
  await page.getByLabel("Número de licencia").fill("LIC-TEST-001");
  await page.getByLabel(/Competencias/).fill("Higiene industrial, Ruido");
  await page.getByRole("button", { name: "Guardar asesor" }).click();
  await expect(page.getByText(advisorName).last()).toBeVisible();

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
  await page.getByLabel("Código de actividad").selectOption({ index: 1 });
  await page.getByLabel("Puntos autorizados").fill("2");
  await expect(page.getByLabel("Descripción")).not.toHaveValue("");
  await page.getByLabel(/^Soporte PDF de ALISSTA/).setInputFiles({ name: "soporte-alissta.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n%%EOF") });
  await page.getByRole("button", { name: "Crear actividad y abrir procedimiento" }).click();

  await expect(page.getByRole("heading", { name: companyName })).toBeVisible();
  await expect(page.getByText("Soporte de ALISSTA registrado")).toBeVisible();
  await expect(page.getByText("12/97 · 12%")).toBeVisible();
  await expect(page.getByText("Recepción y validación", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Registro en el SIG", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Validación pendiente").first()).toBeVisible();
  const advisorValue = await page.getByLabel("Asesor").locator("option", { hasText: advisorName }).getAttribute("value");
  await page.getByLabel("Asesor").selectOption(advisorValue!);
  await page.locator(".assignment-form").getByLabel("Estado").selectOption("ACCEPTED");
  await page.getByLabel(/^ID externo de actividad/).fill(`ACT-${marker}`);
  await page.getByLabel(/^Equipos OCA/).selectOption("YES");
  await page.getByLabel("Inicio").fill("2026-10-01T08:00");
  await expect(page.getByLabel("Fin")).toHaveCount(0);
  await page.getByLabel("Lugar").fill("Sede sintética");
  await page.getByRole("button", { name: "Guardar asignación" }).click();
  await expect(page.getByText("Asesor asignado", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Asesor")).toBeDisabled();
  await expect(page.getByLabel("Asesor")).toHaveValue(advisorValue!);
  await expect(page.getByLabel(/^Equipos OCA/)).toHaveValue("YES");
  await expect(page.getByText("Versión 1")).toBeVisible();
  await expect(page.getByText(`ACT-${marker}`)).toBeVisible();

  await page.goto("/importar");
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Resumen del contrato" })).toBeVisible();
});
