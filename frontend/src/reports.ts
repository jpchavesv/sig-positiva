export const reportStatusLabels: Record<string, string> = {
  PENDING_REVIEW: "Pendiente de revisión", IN_REVIEW: "En revisión de calidad",
  CORRECTIONS_REQUIRED: "Requiere correcciones", APPROVED: "Calidad aprobada",
};
export const reportDeliveryLabels: Record<string, string> = { PENDING_DELIVERY: "Pendiente de entrega", DELIVERED: "Entregado" };
export const reportAlertLabels: Record<string, string> = {
  ON_TIME: "En plazo", WARNING: "Alerta desde día 3", DUE_TODAY: "Vence hoy (día 5)", OVERDUE: "Vencido",
  UNKNOWN_EXECUTION_DATE: "Fecha de ejecución pendiente", DELIVERED_ON_TIME: "Entregado en plazo", DELIVERED_LATE: "Entregado tarde",
};
export const checkStatusLabels: Record<string, string> = { PENDING: "Pendiente", PASS: "Conforme", FAIL: "No conforme", NOT_APPLICABLE: "No aplica" };
export function todayBogota() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Bogota", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}
