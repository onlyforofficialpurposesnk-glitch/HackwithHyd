import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

import { InsightsService, ThemesService } from "@/client"
import { pct, StatusBadge } from "@/components/Insights/StatusBadge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"

export const Route = createFileRoute("/_layout/themes")({
  component: ThemesPage,
  head: () => ({ meta: [{ title: "Themes & trends - FeedbackIQ" }] }),
})

const COLORS = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c"]

function ThemesPage() {
  const [days, setDays] = useState(7)
  const trends = useQuery({
    queryKey: ["trends", days],
    queryFn: async () =>
      (await InsightsService.trends({ query: { period_days: days } })).data,
    retry: false,
  })
  const themes = useQuery({
    queryKey: ["themes"],
    queryFn: async () => (await ThemesService.listThemes()).data,
  })
  const t = trends.data
  const names = Object.keys(t?.theme_series ?? {})
  const chart = (t?.series ?? []).map((b, i) => {
    const row: Record<string, string | number> = {
      period: new Date(b.start).toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
      }),
      All: b.count,
    }
    for (const n of names) row[n] = t?.theme_series[n][i]?.count ?? 0
    return row
  })

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Themes &amp; trends
          </h1>
          <p className="text-muted-foreground">
            Every number here is counted from stored feedback.
          </p>
        </div>
        <label className="text-sm flex items-center gap-2">
          Period
          <select
            className="border rounded px-2 py-1 bg-background"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          >
            <option value={7}>7 days</option>
            <option value={14}>14 days</option>
            <option value={30}>30 days</option>
          </select>
        </label>
      </div>

      {trends.isError && (
        <p className="text-muted-foreground">
          No analysed feedback yet. Upload a CSV on the Feedback page.
        </p>
      )}

      {t && (
        <Card>
          <CardHeader>
            <CardTitle>Reports per {days}-day period (top themes)</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chart}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                <XAxis dataKey="period" fontSize={12} />
                <YAxis allowDecimals={false} fontSize={12} />
                <Tooltip />
                <Legend />
                <Line dataKey="All" stroke="#94a3b8" strokeDasharray="4 4" />
                {names.map((n, i) => (
                  <Line
                    key={n}
                    dataKey={n}
                    stroke={COLORS[i % COLORS.length]}
                    strokeWidth={2}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}

      {t && (
        <Card>
          <CardHeader>
            <CardTitle>
              Latest {days} days vs the {days} days before (
              {new Date(t.previous_start).toLocaleDateString()} –{" "}
              {new Date(t.current_end).toLocaleDateString()})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Theme</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Before</TableHead>
                  <TableHead className="text-right">Now</TableHead>
                  <TableHead className="text-right">
                    Negative (before → now)
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {t.themes.map((x) => (
                  <TableRow key={x.theme_id}>
                    <TableCell>{x.name}</TableCell>
                    <TableCell>
                      <StatusBadge status={x.status} />
                    </TableCell>
                    <TableCell className="text-right">{x.previous}</TableCell>
                    <TableCell className="text-right">{x.current}</TableCell>
                    <TableCell className="text-right">
                      {pct(x.previous_negative_share)} →{" "}
                      {pct(x.current_negative_share)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <details className="mt-4 text-sm text-muted-foreground">
              <summary className="cursor-pointer">
                How is the status decided?
              </summary>
              <pre className="whitespace-pre-wrap mt-2">{t.rules}</pre>
            </details>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>All themes</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Theme</TableHead>
                <TableHead>Main category</TableHead>
                <TableHead className="text-right">Reports</TableHead>
                <TableHead className="text-right">Negative</TableHead>
                <TableHead>First seen</TableHead>
                <TableHead>Last seen</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(themes.data?.data ?? []).map((th) => (
                <TableRow key={th.id}>
                  <TableCell className="font-medium">{th.name}</TableCell>
                  <TableCell>
                    {th.top_category?.replace("_", " ") ?? "–"}
                  </TableCell>
                  <TableCell className="text-right">{th.size}</TableCell>
                  <TableCell className="text-right">
                    {pct(th.size ? (th.negative ?? 0) / th.size : 0)}
                  </TableCell>
                  <TableCell>
                    {th.first_seen
                      ? new Date(th.first_seen).toLocaleDateString()
                      : "–"}
                  </TableCell>
                  <TableCell>
                    {th.last_seen
                      ? new Date(th.last_seen).toLocaleDateString()
                      : "–"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  )
}
