export function Badge({ value, tone = "neutral" }: { value: string; tone?: string }) {
  return <span className={`badge badge-${tone}`}>{value}</span>;
}

