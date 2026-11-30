export const cop = new Intl.NumberFormat("es-CO", {
  style: "currency",
  currency: "COP",
  maximumFractionDigits: 0,
});

export function colombianDate(value: string | null | undefined): string {
  if (!value) return "Sin fecha";
  const date = new Date(value.includes("T") ? value : `${value}T12:00:00-05:00`);
  return new Intl.DateTimeFormat("es-CO", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "America/Bogota",
  }).format(date);
}

export const statusLabels: Record<string, string> = {
  RECEIVED: "Recibida",
  VALIDATION_PENDING: "Validación pendiente",
  READY_TO_ASSIGN: "Lista para asignar",
  ASSIGNMENT_IN_PROGRESS: "Proceso de asignación",
  SCHEDULED: "Asignada al higienista",
  IN_EXECUTION: "En ejecución",
  EXECUTION_NOVELTY: "Novedad de ejecución",
  EXECUTED: "Ejecutada",
  APPROVALS_PENDING: "Firma y aprobaciones pendientes",
  DELETED: "Eliminada",
  ACTA_PENDING: "Pendiente firma cliente",
  EIS_APPROVAL_PENDING: "Pendiente aprobación EIS",
  ACE_APPROVAL_PENDING: "Pendiente aprobación EIS",
  LAB_APPROVAL_PENDING: "Pendiente aprobación laboratorio",
  REPORT_PENDING: "Informe pendiente",
  INTERNAL_REVIEW: "Revisión interna",
  CORRECTION_PENDING: "Corrección pendiente",
  EXTERNAL_APPROVAL_PENDING: "Aprobación externa pendiente",
  READY_TO_BILL: "Lista para facturar",
  BILLED: "Facturada",
  CLOSED: "Cerrada",
  CANCELLATION_IN_PROGRESS: "Cancelación en proceso",
  CANCELLED: "Cancelada",
  POINTS_RELEASE_PENDING: "Liberación de puntos pendiente",
  POINTS_RELEASED: "Puntos liberados",
  ALISSTA_ADJUSTMENT_PENDING: "Ajuste ALISSTA pendiente",
};

