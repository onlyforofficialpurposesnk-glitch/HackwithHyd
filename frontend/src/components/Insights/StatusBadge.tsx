import { Badge } from "@/components/ui/badge"

const LABELS: Record<string, string> = {
  worsening: "Worsening",
  new: "New this period",
  recurring: "Recurring",
  improving: "Improving",
  quiet: "Quiet",
  too_little_data: "Too little data",
}

export function StatusBadge({ status }: { status: string }) {
  const variant =
    status === "worsening"
      ? "destructive"
      : status === "improving"
        ? "default"
        : status === "new"
          ? "secondary"
          : "outline"
  return <Badge variant={variant}>{LABELS[status] ?? status}</Badge>
}

export function pct(x: number) {
  return `${Math.round(x * 100)}%`
}
