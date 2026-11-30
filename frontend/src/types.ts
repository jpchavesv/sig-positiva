export interface Project {
  id: string;
  code: string;
  name: string;
  role_code: string;
  permission_codes: string[];
}

export interface User {
  id: string;
  email: string;
  full_name: string;
}

export interface Session {
  access_token: string;
  token_type: "bearer";
  user: User;
  projects: Project[];
}

export interface DataQualityIssue {
  id: string;
  import_row_id: string | null;
  severity: "ERROR" | "WARNING" | "INFO";
  code: string;
  message: string;
  sheet_name: string | null;
  cell_reference: string | null;
  original_header: string | null;
}

export interface Activity {
  id: string;
  company_name: string;
  company_tax_id: string;
  activity_code: string | null;
  description: string | null;
  workflow_stage: string;
  quality_status: string;
  scheduled_date: string | null;
  authorized_points: string | null;
  legacy_ops: string | null;
  version: number;
}

export interface ActivityPage {
  items: Activity[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
}

export type ActivityApprovalCode = "CLIENT_SIGNATURE" | "EIS_APPROVAL" | "LAB_APPROVAL";

export interface ActivityApproval {
  code: ActivityApprovalCode;
  label: string;
  completed: boolean;
  completed_at: string | null;
}

export interface ActivityApprovalsResponse {
  activity_id: string;
  approvals: ActivityApproval[];
  all_approved: boolean;
  workflow_stage: string;
  version: number;
}

export interface ActivityDetail extends Activity {
  executed_on?: string | null;
  report_id?: string | null;
  approvals: ActivityApproval[];
  all_approved: boolean;
  external_activity_number: string | null;
  external_activity_id: string | null;
  legacy_status_raw: string | null;
  secondary_legacy_status: string | null;
  validation_status: string | null;
  assignment_status: string | null;
  execution_status: string | null;
  act_status: string | null;
  report_status: string | null;
  approval_status: string | null;
  payables_status: string | null;
  billing_status: string | null;
  closure_status: string | null;
  executed_points: string | null;
  pending_points: string | null;
  points_resolution_status: string;
  points_resolution_reason: string | null;
  points_resolution_advisor_id: string | null;
  points_resolution_advisor_name: string | null;
  points_resolved_at: string | null;
  operational_notes: string | null;
  scheduled_time_legacy: string | null;
  advisor_legacy: string | null;
  eis_legacy: string | null;
  equipment_source_legacy: string | null;
  positive_income_snapshot: string | null;
  oca_cost_snapshot: string | null;
  positive_unit_rate_snapshot: string | null;
  oca_unit_rate_snapshot: string | null;
  rate_snapshot_source: string | null;
  legacy_upload_deadline: string | null;
  source_sheet: string | null;
  source_row: number | null;
  issues: DataQualityIssue[];
  history: Array<{
    id: string;
    previous_status: string | null;
    new_status: string;
    reason: string;
    created_at: string;
  }>;
  allowed_transitions: string[];
  deadline_metrics: {
    status: string;
    remaining_days: number | null;
    overdue_days: number | null;
    rule_approved: boolean;
    legacy_snapshot?: boolean;
  };
}

export interface ReportSummary {
  total: number; pending_delivery: number; warning: number; due_today: number; overdue: number;
  unknown_execution_date: number; quality_pending: number; corrections: number; approved: number; actionable: number;
}
export interface ReportItem {
  delivery_status?: string; quality_status?: string; quality_version?: number;
  id: string; activity_id: string; activity_code: string | null; company_name: string; ops: string | null;
  advisor_name: string | null; status: string; executed_on: string | null; warning_on: string | null;
  due_on: string | null; delivered_on: string | null; alert: string; days_elapsed: number | null; version: number;
}
export interface ReportAuditData {
  company_name?: string | null; tax_id?: string | null; ops?: string | null; executive_name?: string | null;
  reported_points?: string | null; results_points?: string | null; methodology_serial?: string | null;
  certificate_serial?: string | null; certificate_issued_on?: string | null; certificate_expires_on?: string | null;
  license_number?: string | null; license_expires_on?: string | null;
}
export interface ReportCheck {
  code: string; label: string; instruction: string; status: string; note: string | null; checked_at: string | null;
}
export interface ReportDetail extends ReportItem {
  equipment_id: string | null; audit_data: ReportAuditData; notes: string | null; delivery_reference: string | null;
  reviewed_at: string | null; reference: Record<string, string | null>; checks: ReportCheck[];
  attachments: Array<{ id: string; original_filename: string; created_at: string }>;
  issues: DataQualityIssue[];
  history: Array<{ id: string; action: string; reason: string | null; created_at: string }>;
}
export interface ReportPage { items: ReportItem[]; total: number; page: number; pages: number; summary: ReportSummary }

export interface ProcedureTask {
  id: string;
  sequence: number;
  legacy_step_number: string;
  action: string;
  responsible_role: string;
  expected_result: string;
  acceptance_criteria: string;
  novelty_action: string;
  evidence_required: boolean;
  status: string;
  completion_note: string | null;
  evidence_summary: string | null;
  completed_at: string | null;
  version: number;
}

export interface ProcedurePhase {
  order: number;
  code: string;
  name: string;
  completed: number;
  total: number;
  progress_percent: number;
  tasks: ProcedureTask[];
}

export interface ClosureCheck {
  id: string;
  sequence: number;
  name: string;
  validation_required: string;
  minimum_evidence: string;
  responsible_role: string;
  status: string;
  note: string | null;
  evidence_summary: string | null;
  verified_at: string | null;
  version: number;
}

export interface ActivityProcedure {
  activity_id: string;
  procedure_version: number;
  completed: number;
  total: number;
  progress_percent: number;
  phases: ProcedurePhase[];
  closure_checks: ClosureCheck[];
}

export interface Advisor {
  id: string;
  full_name: string;
  document_number: string | null;
  email: string;
  city: string | null;
  license_number: string | null;
  license_expires_on: string | null;
  competencies: string[];
  is_available: boolean;
  is_active: boolean;
  version: number;
}

export type AdvisorDocumentType =
  | "EPS_CERTIFICATE"
  | "ARL_CERTIFICATE"
  | "PROFESSIONAL_LICENSE"
  | "IDENTITY_DOCUMENT";

export interface AdvisorDocument {
  id: string;
  advisor_id: string;
  document_type: AdvisorDocumentType;
  original_filename: string;
  detected_media_type: string;
  size_bytes: number;
  uploaded_by_id: string;
  created_at: string;
  replaced_at: string | null;
  is_current: boolean;
}

export interface AdvisorDetail extends Advisor {
  documents: AdvisorDocument[];
  document_status: {
    present_types: AdvisorDocumentType[];
    missing_types: AdvisorDocumentType[];
  };
}

export interface Assignment {
  id: string;
  activity_id: string;
  advisor_id: string;
  advisor_name: string;
  advisor_email: string;
  external_activity_id: string | null;
  status: string;
  uses_oca_equipment: boolean;
  scheduled_start: string;
  scheduled_end: string | null;
  location: string;
  notes: string | null;
  accepted_at: string | null;
  version: number;
}

export interface Equipment {
  id: string;
  ownership_type: "OCA" | "FREELANCE";
  responsible_advisor_id: string | null;
  owner_name: string | null;
  equipment_name: string;
  brand: string | null;
  model: string | null;
  serial_number: string;
  calibration_provider: string | null;
  laboratory: string | null;
  calibration_service: string | null;
  certificate_number: string | null;
  calibration_date: string | null;
  next_calibration_date: string | null;
  alert_level: "OVERDUE" | "ONE_WEEK" | "ONE_MONTH" | "TWO_MONTHS" | "CURRENT" | "NO_DATE";
  alert_label: string;
  days_until_due: number | null;
  calibration_status: "VALID" | "EXPIRED" | "UNKNOWN";
  warnings: Array<{
    code: string;
    reason: string;
    related_date: string | null;
  }>;
  is_active: boolean;
  version: number;
}

export interface EquipmentNotificationSummary {
  total_active: number;
  actionable: number;
  overdue: number;
  one_week: number;
  one_month: number;
  two_months: number;
  missing_date: number;
}

export interface Attachment {
  id: string;
  entity_type: string;
  entity_id: string;
  original_filename: string;
  media_type: string | null;
  size_bytes: number;
  uploaded_by_id: string;
  created_at: string;
}

export interface Dashboard {
  total_activities: number;
  needs_review: number;
  stages: Array<{ code: string; label: string; count: number }>;
  procedure_completed: number;
  procedure_total: number;
  blocked_controls: number;
  positive_value_total: string;
  authorization_summaries: Array<{
    authorization_record: string;
    activity_count: number;
    positive_value_total: string;
  }>;
}

export interface BusinessRule {
  id: string;
  key: string;
  description: string;
  proposed_value: string | null;
  unit: string | null;
  calendar_type: string | null;
  status: string;
  approver: string | null;
  version: number;
  is_active: boolean;
}

export interface CatalogItem {
  id: string;
  code: string;
  description: string | null;
  declared_minimum_points: string | null;
  written_minimum_points: string | null;
  review_status: string;
  is_active: boolean;
  version: number;
}
