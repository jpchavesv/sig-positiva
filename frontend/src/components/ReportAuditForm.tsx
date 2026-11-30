import { useState, type FormEvent } from "react";
import { colombianDate } from "../format";
import { checkStatusLabels } from "../reports";
import type { ReportCheck, ReportDetail } from "../types";
import { Badge } from "./Badge";
import { Icon } from "./Icon";
import { MetricCard } from "./MetricCard";

export interface AuditDraft {
  checks: Array<{ code: string; status: string; note: string | null }>;
  review_status: "IN_REVIEW" | "APPROVED" | "CORRECTIONS_REQUIRED";
  review_note: string | null;
}
const optionalChecks = ["EQUIPMENT_SERIAL", "CALIBRATION_VALIDITY", "OPS"];
const cleanNote = (note: string | null) => note?.trim() || null;

export function ReportAuditForm({ report, canReview, pending, onDirty, onSave }: { report: ReportDetail; canReview: boolean; pending: boolean; onDirty: (dirty: boolean) => void; onSave: (draft: AuditDraft) => void }) {
  const [checks, setChecks] = useState(report.checks);
  const [decision, setDecision] = useState<AuditDraft["review_status"]>("IN_REVIEW");
  const [conclusion, setConclusion] = useState("");
  const counts = { pending: 0, pass: 0, fail: 0, na: 0 };
  checks.forEach((check) => { if (check.status === "PASS") counts.pass++; else if (check.status === "FAIL") counts.fail++; else if (check.status === "NOT_APPLICABLE") counts.na++; else counts.pending++; });
  const disabled = !canReview || pending;
  const edited = (check: ReportCheck) => {
    const saved = report.checks.find((item) => item.code === check.code)!;
    return saved.status !== check.status || cleanNote(saved.note) !== cleanNote(check.note);
  };
  const dirtyChecks = checks.filter(edited).length;
  const dirty = dirtyChecks > 0 || Boolean(conclusion.trim()) || decision !== "IN_REVIEW";
  const complete = counts.pending === 0 && counts.fail === 0;
  function update(code: string, values: Partial<ReportCheck>) {
    const next = checks.map((check) => check.code === code ? { ...check, ...values } : check);
    setChecks(next); onDirty(next.some(edited) || Boolean(conclusion.trim()) || decision !== "IN_REVIEW");
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    onSave({ checks: checks.map(({ code, status, note }) => ({ code, status, note: cleanNote(note) })), review_status: decision, review_note: cleanNote(conclusion) });
  }
  return <form className="panel stack-lg report-audit-form" onSubmit={submit} aria-label="Auditoría del informe">
    <div className="section-heading"><div><span className="eyebrow">Auditoría del informe</span><h2>Control de calidad</h2></div><Badge value={`${checks.length - counts.pending}/${checks.length} revisados`} tone={counts.fail > 0 ? "danger" : complete ? "success" : "warning"} /></div>
    <p className="form-note">Revise el informe, seleccione el resultado de cada criterio y guarde todos los cambios al final. Los criterios editados se identifican en verde. Los hallazgos no conformes y los criterios que no aplican requieren una explicación.</p>
    <section className="audit-metrics" aria-label="Indicadores de auditoría" aria-live="polite">
      <MetricCard label="Pendientes" value={counts.pending} tone="warning" />
      <MetricCard label="Conformes" value={counts.pass} tone="success" />
      <MetricCard label="No conformes" value={counts.fail} tone="danger" />
      {counts.na > 0 && <MetricCard label="No aplica" value={counts.na} tone="neutral" />}
    </section>
    <p className="form-note">La revisión de calidad es independiente de la entrega: guardar esta auditoría no registra ni modifica la fecha de entrega.</p>
    {checks.map((check) => {
      const changed = edited(check); const reviewed = Boolean(check.checked_at);
      return <fieldset key={check.code} className={`report-check ${changed || reviewed ? "is-edited" : ""}`}>
        <legend>{check.label}</legend>
        <div className="stack"><p className="form-note">{check.instruction}</p><Badge value={checkStatusLabels[check.status]} tone={check.status === "FAIL" ? "danger" : check.status === "PASS" ? "success" : check.status === "PENDING" ? "warning" : "neutral"} />
          {(changed || reviewed) && <span className="audit-edited-marker"><Icon name="check" />{changed ? "Editado · sin guardar" : "Revisión guardada"}</span>}
          {reviewed && <small>Última revisión: {colombianDate(check.checked_at)}</small>}
        </div>
        <label>Resultado: {check.label}<select value={check.status} disabled={disabled} onChange={(event) => update(check.code, { status: event.target.value })}>{Object.entries(checkStatusLabels).filter(([value]) => value !== "NOT_APPLICABLE" || (optionalChecks.includes(check.code) && (check.code !== "OPS" || !report.ops))).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Hallazgo o evidencia: {check.label}<textarea rows={2} maxLength={2000} required={["FAIL", "NOT_APPLICABLE"].includes(check.status)} value={check.note ?? ""} disabled={disabled} onChange={(event) => update(check.code, { note: event.target.value })} /></label>
      </fieldset>;
    })}
    {canReview && <div className="stack audit-save-section">
      <label>Resultado de la revisión<select value={decision} disabled={pending} onChange={(event) => { setDecision(event.target.value as AuditDraft["review_status"]); onDirty(dirtyChecks > 0 || Boolean(conclusion.trim()) || event.target.value !== "IN_REVIEW"); }}><option value="IN_REVIEW">Guardar avance de auditoría</option><option value="CORRECTIONS_REQUIRED">Solicitar correcciones</option><option value="APPROVED" disabled={!complete}>Aprobar calidad del informe</option></select></label>
      {decision === "APPROVED" && !complete && <p className="alert alert-warning">Resuelva los criterios pendientes y no conformes para aprobar.</p>}
      <label>Conclusión de revisión<textarea value={conclusion} required={decision !== "IN_REVIEW"} minLength={decision !== "IN_REVIEW" ? 3 : undefined} maxLength={2000} rows={3} disabled={pending} onChange={(event) => { setConclusion(event.target.value); onDirty(dirtyChecks > 0 || Boolean(event.target.value.trim()) || decision !== "IN_REVIEW"); }} /></label>
      <div className="audit-save-bar"><p role="status">{dirtyChecks > 0 ? `${dirtyChecks} criterios con cambios sin guardar` : "Los cambios se guardan con el botón al final de la revisión."}</p><button className="primary-button" disabled={pending || !dirty || (decision === "APPROVED" && !complete)}>{pending ? "Guardando…" : "Guardar cambios"}</button></div>
    </div>}
  </form>;
}
