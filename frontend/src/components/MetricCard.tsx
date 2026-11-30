export function MetricCard({ label, value, tone }: { label: string; value: number; tone: "blue" | "warning" | "danger" | "success" | "neutral" }) {
  return <article className={`panel metric-card metric-${tone}`} aria-label={label}><span>{label}</span><strong>{value}</strong></article>;
}
