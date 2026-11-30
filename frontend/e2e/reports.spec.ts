import { expect, test } from "@playwright/test";

test("seguimiento de entrega y auditoría de informe con versiones conservadas", async ({ page }, testInfo) => {
  const session = { access_token: "synthetic-reports-token", token_type: "bearer", user: { id: "user-1", email: "reports@example.test", full_name: "Revisora Sintética" }, projects: [{ id: "project-1", code: "TEST", name: "Proyecto Sintético", role_code: "ADMIN", permission_codes: ["report.read", "report.manage", "report.review", "activity.read", "equipment.read"] }] };
  const criteria = [
    ["COMPANY_NAME", "Razón social o nombre de empresa"], ["TAX_ID", "NIT"], ["OPS", "OPS"],
    ["SPELLING", "Ortografía"], ["TABLE_OF_CONTENTS", "Páginas y tabla de contenido"],
    ["EQUIPMENT_SERIAL", "Serial del equipo"], ["ASSIGNING_EXECUTIVE", "Ejecutiva que asigna la actividad"],
    ["POINTS_RESULTS", "Cantidad de puntos"], ["RESULTS_VALIDATION", "Validación de resultados"],
    ["ANALYSIS_VALIDATION", "Validación del análisis"], ["SECTION_HEADINGS", "Títulos de las secciones"],
    ["CALIBRATION_VALIDITY", "Vigencia del certificado del equipo"], ["OCCUPATIONAL_LICENSE", "Licencia de salud ocupacional"],
  ];
  const report = {
    id: "report-1", activity_id: "activity-1", activity_code: "SYN-ACT-001", company_name: "Empresa Sintética de Informes",
    ops: "OPS-SYN-001", advisor_name: "Profesional Sintético", status: "PENDING_REVIEW", quality_status: "PENDING_REVIEW", quality_version: 1, delivery_status: "PENDING_DELIVERY", executed_on: "2026-11-10",
    warning_on: "2026-11-13", due_on: "2026-11-15", delivered_on: null as string | null, alert: "OVERDUE",
    days_elapsed: 9, version: 1, equipment_id: null, audit_data: {}, notes: null,
    delivery_reference: null as string | null, reviewed_at: null,
    reference: { company_name: "Empresa Sintética de Informes", tax_id: "SYN-NIT", ops: "OPS-SYN-001", executive_name: "Ejecutiva Sintética", executed_points: "5", license_number: "LIC-SYN-001" },
    checks: criteria.map(([code, label]) => ({ code, label, instruction: "Revisión documental sintética", status: "PENDING", note: null as string | null, checked_at: null as string | null })),
    attachments: [] as Array<{ id: string; original_filename: string; created_at: string }>, issues: [], history: [],
  };
  let auditSaves = 0;
  await page.addInitScript((value) => { localStorage.setItem("sig-positiva-session", JSON.stringify(value)); localStorage.setItem("sig-positiva-project", "project-1"); }, session);
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request(); const path = new URL(request.url()).pathname;
    const summary = { total: 1, pending_delivery: Number(!report.delivered_on), warning: 0, due_today: 0, overdue: Number(!report.delivered_on), unknown_execution_date: 0, quality_pending: Number(Boolean(report.delivered_on) && report.status !== "APPROVED"), approved: Number(report.status === "APPROVED"), actionable: Number(!report.delivered_on) };
    if (path.endsWith("/auth/me")) return route.fulfill({ json: session });
    if (path.endsWith("/equipment/notifications/summary")) return route.fulfill({ json: { actionable: 0 } });
    if (path.endsWith("/equipment")) return route.fulfill({ json: [] });
    if (path.endsWith("/reports/summary")) return route.fulfill({ json: summary });
    if (path.endsWith("/reports")) return route.fulfill({ json: { items: [report], total: 1, page: 1, pages: 1, summary } });
    if (path.endsWith("/reports/report-1/delivery")) {
      const payload = request.postDataJSON(); expect(payload.expected_version).toBe(report.version);
      report.delivered_on = payload.delivered_on; report.delivery_reference = payload.reference;
      report.alert = "DELIVERED_LATE"; report.delivery_status = "DELIVERED"; report.version++;
      return route.fulfill({ json: report });
    }
    if (path.endsWith("/reports/report-1/checks")) {
      const payload = request.postDataJSON(); expect(payload.expected_version).toBe(report.version);
      expect(payload.expected_quality_version).toBe(report.quality_version);
      expect(payload.checks).toHaveLength(13);
      expect(new Set(payload.checks.map((check: { code: string }) => check.code)).size).toBe(13);
      for (const entry of payload.checks) {
        const check = report.checks.find((c) => c.code === entry.code)!;
        check.status = entry.status; check.note = entry.note; check.checked_at = "2026-11-19T15:00:00Z";
      }
      report.status = payload.review_status; report.quality_status = payload.review_status; report.quality_version++; report.version++; auditSaves++;
      return route.fulfill({ json: report });
    }
    if (path.endsWith("/reports/report-1/documents")) {
      expect(request.headers()["content-type"]).toContain("multipart/form-data");
      report.attachments.unshift({ id: `doc-${report.attachments.length + 1}`, original_filename: "informe-sintetico.pdf", created_at: "2026-11-19T15:00:00Z" });
      report.checks.forEach((c) => { c.status = "PENDING"; c.note = null; c.checked_at = null; });
      report.status = "PENDING_REVIEW"; report.quality_status = "PENDING_REVIEW"; report.quality_version++; report.version++;
      return route.fulfill({ json: report });
    }
    if (path.endsWith("/reports/report-1")) return route.fulfill({ json: report });
    return route.fulfill({ status: 404, json: { error: { message: "Ruta sintética no configurada" } } });
  });
  await page.goto("/informes");
  await expect(page.getByRole("heading", { name: "Seguimiento de informes" })).toBeVisible();
  await expect(page.locator(".badge").filter({ hasText: /^Vencido$/ })).toBeVisible();
  await page.getByRole("link", { name: "Ver detalle", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Control de calidad" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Datos de referencia y auditoría" })).toHaveCount(0);
  await expect(page.getByRole("combobox", { name: "Resultado: Ortografía", exact: true })).toBeEnabled();
  await page.getByRole("combobox", { name: "Resultado: Ortografía", exact: true }).selectOption("PASS");
  await page.getByLabel("Fecha de entrega", { exact: true }).fill("2026-11-18");
  await page.getByLabel("Referencia o soporte de entrega").fill("Radicado sintético de entrega");
  await page.getByRole("button", { name: "Registrar entrega" }).click();
  await expect(page.getByRole("combobox", { name: "Resultado: Ortografía", exact: true })).toHaveValue("PASS");
  await expect(page.getByRole("combobox", { name: "Resultado: Ortografía", exact: true })).toBeEnabled();
  const pendingKpi = page.getByRole("article", { name: "Pendientes", exact: true });
  const passKpi = page.getByRole("article", { name: "Conformes", exact: true });
  const failKpi = page.getByRole("article", { name: "No conformes", exact: true });
  await expect(pendingKpi.locator("strong")).toHaveText("12");
  await page.getByRole("combobox", { name: "Resultado: Ortografía", exact: true }).selectOption("PASS");
  await page.getByRole("combobox", { name: "Resultado: NIT", exact: true }).selectOption("FAIL");
  await page.getByRole("textbox", { name: "Hallazgo o evidencia: NIT", exact: true }).fill("Corregir NIT en el informe");
  await expect(pendingKpi.locator("strong")).toHaveText("11");
  await expect(passKpi.locator("strong")).toHaveText("1");
  await expect(failKpi.locator("strong")).toHaveText("1");
  await expect(page.locator(".report-check.is-edited")).toHaveCount(2);
  expect(auditSaves).toBe(0);
  await expect(page.getByRole("button", { name: "Guardar criterio" })).toHaveCount(0);
  for (const [, label] of criteria.toReversed()) {
    const row = page.getByRole("group", { name: label, exact: true });
    await row.getByRole("combobox").selectOption("PASS");
    await row.getByRole("textbox").fill("Documento sintético revisado");
  }
  expect(auditSaves).toBe(0);
  await expect(passKpi.locator("strong")).toHaveText("13");
  await expect(page.getByText("Editado · sin guardar", { exact: true })).toHaveCount(13);
  await page.getByRole("combobox", { name: "Resultado de la revisión", exact: true }).selectOption("APPROVED");
  await page.getByLabel("Conclusión de revisión").fill("Todos los criterios documentales verificados");
  await page.getByRole("button", { name: "Guardar cambios", exact: true }).click();
  await expect(page.getByText("Auditoría guardada correctamente.")).toBeVisible();
  expect(auditSaves).toBe(1);
  await expect(page.getByText("Calidad aprobada", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("13/13 revisados")).toBeVisible();
  await expect(page.getByText("Revisión guardada", { exact: true })).toHaveCount(13);
  await page.getByRole("heading", { name: "Control de calidad", exact: true }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: testInfo.outputPath("auditoria-kpi-escritorio.png") });
  await page.getByRole("link", { name: "Volver al listado de informes", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Seguimiento de informes" })).toBeVisible();
  await page.getByRole("link", { name: "Ver detalle", exact: true }).click();
  for (let index = 0; index < 2; index++) {
    await page.getByLabel("Adjuntar versión del informe (PDF)").setInputFiles({ name: "informe-sintetico.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.7\nsynthetic test") });
    await page.getByRole("button", { name: "Cargar PDF" }).click();
    await expect(page.getByRole("button", { name: "Descargar", exact: true })).toHaveCount(index + 1);
  }
  await expect(page.getByText("0/13 revisados")).toBeVisible();
  await expect(page.getByText(/Versión anterior:/)).toBeVisible();
  await expect(page.getByRole("option", { name: "Aprobar calidad del informe" })).toHaveAttribute("disabled", "");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("heading", { name: "Control de calidad", exact: true }).scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("auditoria-informe-movil.png") });
});
