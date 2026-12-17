import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { InsightsService, MemoryService, ThemesService } from "@/client"
import { pct, StatusBadge } from "@/components/Insights/StatusBadge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({ meta: [{ title: "Dashboard - FeedbackIQ" }] }),
})

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <Card>
      <CardContent className="pt-6">
        <div className="text-3xl font-semibold">{value}</div>
        <div className="text-sm text-muted-foreground">{label}</div>
      </CardContent>
    </Card>
  )
}

function Dashboard() {
  const analytics = useQuery({
    queryKey: ["analytics"],
    queryFn: async () => (await InsightsService.analytics()).data,
  })
  const themes = useQuery({
    queryKey: ["themes"],
    queryFn: async () => (await ThemesService.listThemes()).data,
  })
  const insights = useQuery({
    queryKey: ["insights"],
    queryFn: async () =>
      (await MemoryService.listInsights({ query: { limit: 20 } })).data,
  })
  const a = analytics.data
  const latestRun = insights.data?.data[0]?.run_id
  const rank: Record<string, number> = {
    worsening: 0,
    improving: 1,
    recurring: 2,
    new: 3,
  }
  const latest = (
    insights.data?.data.filter((i) => i.run_id === latestRun) ?? []
  ).sort(
    (x, y) =>
      (rank[x.status] ?? 4) - (rank[y.status] ?? 4) ||
      y.new_reports - x.new_reports,
  )

  if (a && a.total === 0) {
    return (
      <div className="flex flex-col items-center justify-center text-center py-16 gap-4">
        <h1 className="text-2xl font-semibold">Welcome to FeedbackIQ</h1>
        <p className="text-muted-foreground max-w-md">
          Upload customer feedback as a CSV. FeedbackIQ cleans it, classifies
          it, groups it into themes and remembers what it learned for next time.
        </p>
        <Button asChild>
          <Link to="/feedback">Upload feedback</Link>
        </Button>
      </div>
    )
  }

  const neg = a?.by_sentiment?.negative ?? 0
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
          <p className="text-muted-foreground">
            {a?.first_date && a?.last_date
              ? `Feedback from ${new Date(a.first_date).toLocaleDateString()} to ${new Date(a.last_date).toLocaleDateString()}`
              : "Loading…"}
          </p>
        </div>
        <Button asChild>
          <Link to="/feedback">Upload feedback</Link>
        </Button>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Stat label="Feedback items" value={a?.total ?? "–"} />
        <Stat label="Themes found" value={a?.themes ?? "–"} />
        <Stat label="Negative" value={a?.total ? pct(neg / a.total) : "–"} />
        <Stat
          label="Awaiting analysis"
          value={(a?.by_status?.pending ?? 0) + (a?.by_status?.processing ?? 0)}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>What changed in the latest upload</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {latest.length === 0 && (
            <p className="text-muted-foreground">No analysis yet.</p>
          )}
          {latest.slice(0, 5).map((i) => (
            <div key={i.id} className="border-b pb-3 last:border-0">
              <div className="flex items-center gap-2">
                <StatusBadge status={i.status} />
                <span className="font-medium">{i.theme_name}</span>
                <span className="text-xs text-muted-foreground">
                  {i.memory_used
                    ? `recalled ${i.recalled.length} memories`
                    : "memory off"}
                </span>
              </div>
              <p className="text-sm mt-1">{i.what_changed}</p>
            </div>
          ))}
          {latest.length > 0 && (
            <Link to="/memory" className="text-sm underline">
              See what the agent remembered →
            </Link>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Biggest themes</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2">
          {(themes.data?.data ?? []).slice(0, 6).map((t) => (
            <div key={t.id} className="flex items-center gap-3">
              <div className="w-48 truncate text-sm">{t.name}</div>
              <div className="flex-1 h-3 rounded bg-muted overflow-hidden">
                <div
                  className="h-full bg-primary"
                  style={{
                    width: `${(100 * t.size) / Math.max(1, themes.data?.data[0]?.size ?? 1)}%`,
                  }}
                />
              </div>
              <div className="w-24 text-right text-sm text-muted-foreground">
                {t.size} · {pct(t.size ? (t.negative ?? 0) / t.size : 0)} neg
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  )
}
