import { expect, test } from "@playwright/test";

test("administra actividades y mínimos sin mostrar reglas de negocio", async ({ page }, testInfo) => {
  const session = { access_token: "synthetic-catalog-token", token_type: "bearer", user: { id: "user-1", full_name: "Administradora Sintética", email: "catalog@example.test" }, projects: [{ id: "project-1", code: "TEST", name: "Proyecto Sintético", role_code: "ADMIN", permission_codes: ["catalog.read", "catalog.manage", "activity.read", "activity.create"] }] };
  const rows = [{ id: "catalog-1", code: "SYN-510", description: "Actividad inicial sintética", declared_minimum_points: "3.00", written_minimum_points: "4.00", is_active: true, version: 1, review_status: "PROVISIONAL" }];
  let ruleRequests = 0;
  await page.addInitScript((value) => { localStorage.setItem("sig-positiva-session", JSON.stringify(value)); localStorage.setItem("sig-positiva-project", "project-1"); }, session);
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request(); const url = new URL(request.url());
    if (url.pathname.endsWith("/auth/me")) return route.fulfill({ json: session });
    if (url.pathname.includes("business-rules")) { ruleRequests++; return route.fulfill({ json: [] }); }
    if (url.pathname.endsWith("/catalog/activities") && request.method() === "POST") {
      const payload = request.postDataJSON(); const row = { ...payload, id: "catalog-2", version: 1, review_status: "PROVISIONAL" }; rows.push(row); return route.fulfill({ json: row });
    }
    if (url.pathname.includes("/catalog/activities/") && request.method() === "PATCH") {
      const row = rows.find((item) => url.pathname.endsWith(`/${item.id}`))!;
      const payload = request.postDataJSON(); expect(payload.expected_version).toBe(row.version);
      Object.assign(row, payload, { version: row.version + 1 }); return route.fulfill({ json: row });
    }
    if (url.pathname.endsWith("/catalog/activities")) return route.fulfill({ json: url.searchParams.get("include_inactive") ? rows : rows.filter((row) => row.is_active) });
    return route.fulfill({ json: { actionable: 0 } });
  });
  await page.goto("/administracion");
  await expect(page.getByRole("heading", { name: "Catálogo de actividades" })).toBeVisible();
  await expect(page.getByText("Reglas de negocio")).toHaveCount(0);
  await page.getByRole("button", { name: "Agregar actividad", exact: true }).click();
  let dialog = page.getByRole("dialog", { name: "Agregar actividad al catálogo" });
  await dialog.getByLabel("Código de actividad", { exact: true }).fill("SYN-512");
  await dialog.getByLabel("Descripción de la actividad").fill("Actividad nueva sintética");
  await dialog.getByLabel("Mínimo operativo de puntos").fill("3.50");
  await dialog.getByLabel("Mínimo técnico de puntos").fill("5.25");
  await dialog.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByText("SYN-512", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Editar SYN-512", exact: true }).click();
  dialog = page.getByRole("dialog", { name: "Editar actividad del catálogo" });
  await dialog.getByLabel("Mínimo técnico de puntos").fill("7.25");
  await dialog.getByLabel("Descripción de la actividad").fill("Descripción editada sintética");
  await dialog.getByRole("button", { name: "Guardar cambios" }).click();
  await page.reload();
  const row = page.getByRole("row").filter({ hasText: "SYN-512" });
  await expect(row).toContainText("7.25");
  await expect(row).toContainText("3.50");
  await row.getByRole("button", { name: "Deshabilitar SYN-512", exact: true }).click();
  await expect(row).toContainText("Deshabilitada");
  await page.getByRole("link", { name: "Nueva actividad", exact: true }).click();
  await page.getByRole("combobox", { name: "Código de actividad", exact: true }).fill("512");
  await expect(page.getByText("Sin coincidencias", { exact: true })).toBeVisible();
  await page.goto("/administracion");
  await page.getByRole("button", { name: "Habilitar SYN-512", exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: "SYN-512" })).toContainText("Habilitada");
  await page.getByRole("button", { name: "Editar SYN-512", exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("catalogo-edicion-movil.png"), animations: "disabled" });
  expect(ruleRequests).toBe(0);
});
