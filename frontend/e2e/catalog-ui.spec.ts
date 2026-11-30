import { expect, test, type Page } from "@playwright/test";

const session = {
  access_token: "visual-test-token",
  token_type: "bearer",
  user: { id: "user-1", email: "admin@example.test", full_name: "Usuario de prueba" },
  projects: [{
    id: "project-1",
    code: "TEST",
    name: "Proyecto sintético",
    role_code: "ADMIN",
    permission_codes: ["advisor.read", "advisor.manage", "equipment.read", "equipment.manage"],
  }],
};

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

const equipment = [{
  id: "equipment-1",
  ownership_type: "OCA",
  responsible_advisor_id: null,
  owner_name: null,
  equipment_name: "Sonómetro sintético",
  brand: "Marca de prueba",
  model: "Modelo 1",
  serial_number: "SERIE-001",
  calibration_provider: "Laboratorio de prueba",
  laboratory: "Laboratorio de prueba",
  calibration_service: "Calibración acústica",
  certificate_number: "CERT-001",
  calibration_date: "2026-01-10",
  next_calibration_date: "2026-09-20",
  alert_level: "OVERDUE",
  alert_label: "Calibración vencida",
  days_until_due: -10,
  calibration_status: "EXPIRED",
  warnings: [],
  is_active: true,
  version: 1,
}];

async function mockApplication(page: Page) {
  await page.addInitScript((value) => {
    localStorage.setItem("sig-positiva-session", JSON.stringify(value));
    localStorage.setItem("sig-positiva-project", "project-1");
  }, session);
  await page.route("**/api/v1/**", async (route) => {
    const url = route.request().url();
    if (url.endsWith("/auth/me")) return route.fulfill({ json: session });
    if (url.includes("/advisors/advisor-1")) return route.fulfill({ json: advisors[0] });
    if (url.includes("/advisors")) return route.fulfill({ json: advisors });
    if (url.includes("/equipment/notifications/summary")) return route.fulfill({ json: { total_active: 1, actionable: 1, overdue: 1, one_week: 0, one_month: 0, two_months: 0, missing_date: 0 } });
    if (url.includes("/equipment/equipment-1")) return route.fulfill({ json: equipment[0] });
    if (url.includes("/equipment")) return route.fulfill({ json: url.includes("FREELANCE") ? [] : equipment });
    return route.fulfill({ status: 404, json: { error: { message: "Ruta de prueba no configurada" } } });
  });
}

async function layoutInfo(page: Page) {
  return page.evaluate(() => {
    window.scrollTo(500, 0);
    const tableScroll = document.querySelector<HTMLElement>(".table-scroll");
    const result = {
      bodyWidth: document.body.scrollWidth,
      documentWidth: document.documentElement.scrollWidth,
      pageScrollX: window.scrollX,
      tableClientWidth: tableScroll?.clientWidth ?? 0,
      tableScrollWidth: tableScroll?.scrollWidth ?? 0,
      offenders: [...document.querySelectorAll<HTMLElement>("body *")]
      .filter((element) => {
        const styles = getComputedStyle(element);
        const rect = element.getBoundingClientRect();
        return !element.closest(".table-scroll, .sidebar") && styles.position !== "fixed" && rect.right > window.innerWidth + 1;
      })
      .map((element) => ({ className: element.className, right: element.getBoundingClientRect().right, tag: element.tagName, width: element.getBoundingClientRect().width }))
      .slice(0, 12),
      viewportWidth: window.innerWidth,
    };
    window.scrollTo(0, 0);
    return result;
  });
}

test.beforeEach(async ({ page }) => {
  await mockApplication(page);
});

test("directorio y ficha de asesores no desbordan en escritorio", async ({ page }, testInfo) => {
  await page.goto("/equipo");
  await expect(page.getByRole("heading", { name: "Equipo asesor" })).toBeVisible();
  await page.getByRole("button", { name: "Ver ficha de Laura Torres" }).click();
  const advisorPanel = page.getByRole("dialog", { name: "Laura Torres" });
  await expect(advisorPanel).toBeVisible();
  await expect(advisorPanel).toHaveCSS("opacity", "1");
  const layout = await layoutInfo(page);
  expect(layout.pageScrollX, JSON.stringify(layout)).toBe(0);
  await page.screenshot({ path: testInfo.outputPath("equipo-asesor-escritorio.png"), fullPage: true });
  await page.keyboard.press("Escape");
  await expect(advisorPanel).toBeHidden();
  await expect(page.getByRole("button", { name: "Ver ficha de Laura Torres" })).toBeFocused();
});

test("inventario y detalle se adaptan a móvil", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/equipos");
  await expect(page.getByRole("heading", { name: "Inventario de equipos" })).toBeVisible();
  const layout = await layoutInfo(page);
  expect(layout.pageScrollX, JSON.stringify(layout)).toBe(0);
  expect(layout.tableScrollWidth).toBeGreaterThan(layout.tableClientWidth);
  await page.getByRole("button", { name: "Ver detalle de Sonómetro sintético" }).click();
  const equipmentPanel = page.getByRole("dialog", { name: "Sonómetro sintético" });
  await expect(equipmentPanel).toBeVisible();
  await expect(equipmentPanel).toHaveCSS("opacity", "1");
  await expect(equipmentPanel.getByRole("heading", { name: "Calibración" })).toBeAttached();
  const panelLayout = await layoutInfo(page);
  expect(panelLayout.pageScrollX, JSON.stringify(panelLayout)).toBe(0);
  await page.screenshot({ path: testInfo.outputPath("inventario-movil.png"), fullPage: true });
});
