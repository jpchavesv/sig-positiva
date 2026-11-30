import { expect, test, type Page } from "@playwright/test";

const session = { access_token: "synthetic-support-token", token_type: "bearer", user: { id: "user-1", email: "supports@example.test", full_name: "Usuario Sintético" }, projects: [{ id: "project-1", code: "TEST", name: "Proyecto Sintético", role_code: "ADMIN", permission_codes: ["activity.read", "activity.create", "activity.manage", "activity.transition", "procedure.read", "advisor.read", "report.read", "catalog.read"] }] };
function pdf() {
  const stream = "BT /F1 12 Tf 50 750 Td (Soporte sintetico de verificacion) Tj ET";
  const objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>", "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`];
  let text = "%PDF-1.4\n"; const offsets = [0];
  objects.forEach((object, index) => { offsets.push(text.length); text += `${index + 1} 0 obj\n${object}\nendobj\n`; });
  const start = text.length;
  text += `xref\n0 6\n0000000000 65535 f \n${offsets.slice(1).map((value) => `${String(value).padStart(10, "0")} 00000 n \n`).join("")}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${start}\n%%EOF\n`;
  return Buffer.from(text);
}
async function login(page: Page) {
  await page.addInitScript((value) => { localStorage.setItem("sig-positiva-session", JSON.stringify(value)); localStorage.setItem("sig-positiva-project", "project-1"); }, session);
}

test("busca el código por número y los filtros por texto", async ({ page }, testInfo) => {
  await login(page); let stage = "";
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/auth/me")) return route.fulfill({ json: session });
    if (url.pathname.endsWith("/catalog/activities")) return route.fulfill({ json: [
      { id: "catalog-1", code: "H-PA-PGPEL-AC-510", description: "Iluminación sintética" },
      { id: "catalog-2", code: "H-PA-PGPEL-AC-512", description: "Ruido sintético" },
    ] });
    if (url.pathname.endsWith("/activities")) { stage = url.searchParams.get("stage") ?? ""; return route.fulfill({ json: { items: [], total: 0, page: 1, pages: 0 } }); }
    return route.fulfill({ json: { actionable: 0 } });
  });
  await page.goto("/actividades/nueva");
  await page.getByRole("combobox", { name: "Código de actividad", exact: true }).fill("512");
  await expect(page.getByRole("listbox").getByRole("option")).toHaveCount(1);
  await page.getByRole("option", { name: "H-PA-PGPEL-AC-512", exact: true }).click();
  await expect(page.getByLabel("Descripción")).toHaveValue("Ruido sintético");
  await page.getByRole("combobox", { name: "Código de actividad", exact: true }).fill("510");
  await page.screenshot({ path: testInfo.outputPath("busqueda-codigo.png") });
  await page.keyboard.press("Escape");
  await page.goto("/actividades");
  await page.getByRole("combobox", { name: "Etapa", exact: true }).fill("ejecutada");
  await page.getByRole("option", { name: "Ejecutada", exact: true }).click();
  await expect.poll(() => stage).toBe("EXECUTED");
});

test("abre y descarga soportes en actividad, asesor e informe", async ({ page }, testInfo) => {
  await login(page);
  const file = { id: "attachment-1", entity_type: "ACTIVITY", entity_id: "activity-1", original_filename: "soporte-sintetico.pdf", size_bytes: pdf().length, media_type: "application/pdf", created_at: "2026-11-25T15:00:00Z" };
  const advisor = { id: "advisor-1", full_name: "Profesional Sintético", email: "advisor@example.test", document_number: "SYN-001", city: "Bogotá", license_number: "SYN-LIC", competencies: [], is_active: true, is_available: true, version: 1, documents: [{ ...file, id: "document-1", advisor_id: "advisor-1", document_type: "PROFESSIONAL_LICENSE", detected_media_type: "application/pdf", is_current: true }], document_status: { present_types: ["PROFESSIONAL_LICENSE"], missing_types: [] } };
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/auth/me")) return route.fulfill({ json: session });
    if (/\/attachments\/attachment-1$|\/documents\/document-1\/download$|\/reports\/report-1\/documents\/pdf-report$/.test(path)) {
      expect(route.request().headers().authorization).toBe("Bearer synthetic-support-token");
      return route.fulfill({ contentType: "application/pdf", body: pdf() });
    }
    if (path.endsWith("/activities/activity-1/attachments")) return route.fulfill({ json: [file] });
    if (path.endsWith("/assignment")) return route.fulfill({ json: null });
    if (path.endsWith("/activities/activity-1")) return route.fulfill({ json: { id: "activity-1", company_name: "Empresa Sintética", activity_code: "SYN-512", workflow_stage: "EXECUTED", executed_points: "3", authorized_points: "3", pending_points: "0", points_resolution_status: "NOT_REQUIRED", version: 1, approvals: [], all_approved: false, history: [], issues: [] } });
    if (path.endsWith("/advisors/advisor-1")) return route.fulfill({ json: advisor });
    if (path.endsWith("/advisors")) return route.fulfill({ json: [advisor] });
    if (path.endsWith("/reports/report-1")) return route.fulfill({ json: { id: "report-1", activity_id: "activity-1", company_name: "Empresa Sintética", activity_code: "SYN-512", advisor_name: "Profesional Sintético", status: "PENDING_REVIEW", quality_status: "PENDING_REVIEW", quality_version: 1, delivery_status: "PENDING_DELIVERY", executed_on: "2026-11-24", alert: "ON_TIME", version: 1, checks: [], attachments: [{ ...file, id: "pdf-report" }], issues: [], history: [] } });
    return route.fulfill({ json: { actionable: 0 } });
  });
  for (const path of ["/actividades/activity-1", "/equipo", "/informes/report-1"]) {
    await page.goto(path);
    if (path === "/equipo") await page.getByRole("button", { name: "Ver ficha de Profesional Sintético" }).click();
    await page.getByRole("button", { name: "Vista previa", exact: true }).click();
    const preview = page.getByRole("dialog", { name: "Vista previa: soporte-sintetico.pdf", exact: true });
    await expect(preview.getByRole("img", { name: "Documento PDF: soporte-sintetico.pdf, página 1", exact: true })).toHaveAttribute("data-rendered", "true");
    const download = page.waitForEvent("download");
    await preview.getByRole("button", { name: "Descargar original" }).click();
    expect((await download).suggestedFilename()).toBe("soporte-sintetico.pdf");
    if (path === "/informes/report-1") await page.screenshot({ path: testInfo.outputPath("vista-previa-soporte.png") });
    await preview.getByRole("button", { name: "Cerrar vista previa" }).click();
    await expect(preview).toHaveCount(0);
  }
});
