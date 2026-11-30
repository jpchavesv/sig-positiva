import { expect, test } from "@playwright/test";

test("aprobaciones en cualquier orden y eliminación desde la ficha", async ({ page }, testInfo) => {
  const session = {
    access_token: "synthetic-action-token", token_type: "bearer",
    user: { id: "user-1", email: "actions@example.test", full_name: "Usuario Sintético" },
    projects: [{ id: "project-1", code: "TEST", name: "Proyecto Sintético", role_code: "ADMIN",
      permission_codes: ["activity.read", "activity.manage", "activity.transition", "activity.delete", "advisor.read", "assignment.manage"] }],
  };
  const activity = {
    id: "activity-1", company_name: "Empresa Sintética de Acciones", company_tax_id: "SYNTHETIC-001",
    activity_code: "SYNTHETIC-ACT-001", description: "Actividad sintética de prueba",
    workflow_stage: "EXECUTED", quality_status: "READY", assignment_status: "ACCEPTED",
    authorized_points: "3", executed_points: "3", pending_points: "0",
    points_resolution_status: "NOT_REQUIRED", points_resolution_reason: null,
    legacy_ops: "SYNTHETIC-OPS", scheduled_date: null, version: 8,
    approvals: [
      { code: "CLIENT_SIGNATURE", label: "Firma cliente", completed: false, completed_at: null as string | null },
      { code: "EIS_APPROVAL", label: "Aprobación EIS", completed: false, completed_at: null as string | null },
      { code: "LAB_APPROVAL", label: "Aprobación laboratorio", completed: false, completed_at: null as string | null },
    ],
    all_approved: false, allowed_transitions: ["APPROVALS_PENDING"],
    history: [], issues: [], deadline_metrics: { status: "NO_APPROVED_RULE", overdue_days: 0, remaining_days: null },
  };
  let deleted = false;
  let deletionReason = "";
  await page.addInitScript((value) => {
    localStorage.setItem("sig-positiva-session", JSON.stringify(value));
    localStorage.setItem("sig-positiva-project", "project-1");
  }, session);
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path.endsWith("/auth/me")) return route.fulfill({ json: session });
    const approvalCode = path.match(/\/approvals\/(CLIENT_SIGNATURE|EIS_APPROVAL|LAB_APPROVAL)$/)?.[1];
    if (approvalCode && request.method() === "PATCH") {
      const payload = request.postDataJSON();
      expect(payload.expected_version).toBe(activity.version);
      expect(url.searchParams.get("project_id")).toBe("project-1");
      const check = activity.approvals.find((item) => item.code === approvalCode)!;
      check.completed = payload.completed;
      check.completed_at = payload.completed ? "2026-11-19T15:00:00Z" : null;
      activity.version++;
      activity.all_approved = activity.approvals.every((item) => item.completed);
      activity.workflow_stage = activity.all_approved ? "READY_TO_BILL" : "APPROVALS_PENDING";
      activity.allowed_transitions = activity.all_approved ? ["BILLED"] : ["READY_TO_BILL"];
      return route.fulfill({ json: { activity_id: activity.id, approvals: activity.approvals, all_approved: activity.all_approved, workflow_stage: activity.workflow_stage, version: activity.version } });
    }
    if (path.endsWith("/activities/activity-1")) {
      if (request.method() === "DELETE") {
        const payload = request.postDataJSON();
        expect(payload.expected_version).toBe(activity.version);
        deletionReason = payload.reason;
        deleted = true;
        activity.workflow_stage = "DELETED";
        return route.fulfill({ json: { activity_id: activity.id, workflow_stage: "DELETED", version: ++activity.version } });
      }
      return route.fulfill({ json: activity });
    }
    if (path.endsWith("/activities")) return route.fulfill({ json: { items: deleted ? [] : [activity], page: 1, page_size: 20, pages: deleted ? 0 : 1, total: deleted ? 0 : 1 } });
    if (path.endsWith("/assignment")) return route.fulfill({ json: null });
    if (path.endsWith("/advisors")) return route.fulfill({ json: [] });
    return route.fulfill({ status: 404, json: { error: { message: "Ruta sintética no configurada" } } });
  });

  await page.goto("/actividades");
  await page.getByRole("button", { name: /Eliminar actividad SYNTHETIC/ }).click();
  await expect(page.getByRole("dialog", { name: "Eliminar actividad" })).toBeVisible();
  await page.getByRole("button", { name: "Cancelar", exact: true }).click();
  expect(deleted).toBe(false);
  await page.getByRole("link", { name: "Ver detalle" }).click();
  await expect(page.getByLabel("Nuevo estado")).toHaveCount(0);
  await expect(page.getByLabel("Motivo", { exact: true })).toHaveCount(0);
  const pointsPanel = page.getByRole("heading", { name: "Control de puntos", exact: true });
  const approvalsHeading = page.getByRole("heading", { name: "Firmas y aprobaciones", exact: true });
  expect((await approvalsHeading.boundingBox())!.y).toBeGreaterThan((await pointsPanel.boundingBox())!.y);
  await expect(page.getByRole("button", { name: "Registrar facturación" })).toBeDisabled();
  const client = page.getByRole("checkbox", { name: /^Firma cliente/ });
  const eis = page.getByRole("checkbox", { name: /^Aprobación EIS/ });
  const laboratory = page.getByRole("checkbox", { name: /^Aprobación laboratorio/ });
  await laboratory.click();
  await expect(laboratory).toBeChecked();
  await expect(eis).toBeEnabled();
  await expect(client).not.toBeChecked();
  await eis.click();
  await expect(eis).toBeChecked();
  await page.reload();
  await expect(laboratory).toBeChecked();
  await expect(eis).toBeChecked();
  await expect(client).not.toBeChecked();
  await client.click();
  await expect(page.getByText("3/3 completas")).toBeVisible();
  await expect(page.getByRole("button", { name: "Registrar facturación" })).toBeEnabled();
  await page.getByRole("link", { name: "Volver al listado de actividades" }).click();
  await expect(page.getByRole("heading", { name: "Bandeja de actividades" })).toBeVisible();
  await page.getByRole("link", { name: "Ver detalle" }).click();
  await expect(page.getByText("3/3 completas")).toBeVisible();
  await expect(page.getByText("Lista para facturar").first()).toBeVisible();
  await page.locator(".approval-checklist").screenshot({ path: testInfo.outputPath("aprobaciones.png") });
  await page.getByRole("button", { name: "Eliminar actividad", exact: true }).click();
  await expect(page.getByRole("button", { name: "Confirmar eliminación" })).toBeDisabled();
  await page.getByLabel("Motivo de eliminación").fill("Registro sintético duplicado");
  await page.getByRole("button", { name: "Confirmar eliminación" }).click();
  await expect(page).toHaveURL(/\/actividades$/);
  await expect(page.getByText("No hay actividades para los filtros seleccionados.")).toBeVisible();
  expect(deleted).toBe(true);
  expect(deletionReason).toBe("Registro sintético duplicado");
});
