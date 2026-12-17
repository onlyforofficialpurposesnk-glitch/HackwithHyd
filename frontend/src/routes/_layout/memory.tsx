import { useMutation, useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Brain } from "lucide-react"
import { useState } from "react"

import { type InsightPublic, MemoryService } from "@/client"
import { pct, StatusBadge } from "@/components/Insights/StatusBadge"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"

export const Route = createFileRoute("/_layout/memory")({
  component: MemoryPage,
  head: () => ({ meta: [{ title: "Memory - FeedbackIQ" }] }),
})

function InsightCard({ i }: { i: InsightPublic }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-center gap-2 flex-wrap">
          <StatusBadge status={i.status} />
          <CardTitle className="text-lg">{i.theme_name}</CardTitle>
          <span className="text-xs text-muted-foreground ml-auto">
            {new Date(i.created_at).toLocaleString()}
          </span>
        </div>
      </CardHeader>
      <CardContent className="grid md:grid-cols-3 gap-4 text-sm">
        <div>
          <div className="font-semibold mb-1">1. What it remembered</div>
          {!i.memory_used && (
            <p className="text-muted-foreground">Memory was switched off.</p>
          )}
          {i.memory_used && i.recalled.length === 0 && (
            <p className="text-muted-foreground">
              Nothing yet: first time this was seen.
            </p>
          )}
          <ul className="flex flex-col gap-2">
            {i.recalled.map((m, k) => (
              <li key={k} className="rounded bg-muted p-2">
                {String(m.text ?? "")}
              </li>
            ))}
          </ul>
        </div>
        <div>
          <div className="font-semibold mb-1">2. New evidence (counted)</div>
          <ul className="flex flex-col gap-1">
            <li>{i.new_reports} new reports in this upload</li>
            <li>{i.total_reports} reports in total</li>
            <li>
              {i.previous_period} → {i.current_period} reports (previous vs
              latest period)
            </li>
            <li>
              Negative: {pct(i.previous_negative_share)} →{" "}
              {pct(i.current_negative_share)}
            </li>
          </ul>
        </div>
        <div>
          <div className="font-semibold mb-1">3. What changed</div>
          <p>{i.what_changed}</p>
          {i.recommendation && (
            <p className="mt-2">
              <span className="font-semibold">Suggested: </span>
              {i.recommendation}
              <span className="text-muted-foreground">
                {" "}
                ({i.evidence_ids.length} cited reports
                {i.confidence ? `, ${i.confidence} confidence` : ""})
              </span>
            </p>
          )}
          <div className="mt-2">
            <Badge variant="outline">
              {i.retained ? "Summary saved to memory" : "Not saved to memory"}
            </Badge>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

function MemoryPage() {
  const status = useQuery({
    queryKey: ["memory-status"],
    queryFn: async () => (await MemoryService.memoryStatus()).data,
  })
  const insights = useQuery({
    queryKey: ["insights", "all"],
    queryFn: async () =>
      (await MemoryService.listInsights({ query: { limit: 60 } })).data,
  })
  const [q, setQ] = useState("")
  const ask = useMutation({
    mutationFn: async (query: string) =>
      (await MemoryService.memoryReflect({ body: { query } })).data,
  })
  const runs: Record<string, InsightPublic[]> = {}
  for (const i of insights.data?.data ?? []) {
    if (!runs[i.run_id]) runs[i.run_id] = []
    runs[i.run_id].push(i)
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Brain className="h-6 w-6" /> Memory &amp; learning
        </h1>
        <p className="text-muted-foreground">
          After each upload the agent recalls what it learned before (Hindsight
          Cloud), compares it with the new feedback, and saves an updated
          summary for next time.
        </p>
        {status.data && (
          <p className="text-xs text-muted-foreground mt-1">
            Hindsight {status.data.configured ? "connected" : "not configured"}{" "}
            · recall {status.data.use_memory ? "on" : "off"} ·{" "}
            {status.data.summaries_retained} summaries saved · bank{" "}
            {status.data.bank_id}
          </p>
        )}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Ask the agent's memory</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              if (q.trim().length > 2) ask.mutate(q.trim())
            }}
          >
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="e.g. How has the login problem developed over time?"
            />
            <Button type="submit" disabled={ask.isPending}>
              {ask.isPending ? "Thinking…" : "Ask"}
            </Button>
          </form>
          {ask.data && (
            <p className="text-sm whitespace-pre-wrap rounded bg-muted p-3">
              {ask.data.answer}
            </p>
          )}
          {ask.isError && (
            <p className="text-sm text-destructive">
              Could not reach Hindsight.
            </p>
          )}
        </CardContent>
      </Card>

      {Object.entries(runs).map(([run, items], idx) => (
        <div key={run} className="flex flex-col gap-3">
          <h2 className="text-lg font-semibold">
            {idx === 0 ? "Latest analysis" : "Earlier analysis"} ·{" "}
            {new Date(items[0].created_at).toLocaleString()}
          </h2>
          {items.map((i) => (
            <InsightCard key={i.id} i={i} />
          ))}
        </div>
      ))}
      {insights.data?.count === 0 && (
        <p className="text-muted-foreground">
          No memory yet. Upload feedback twice to see the agent recall the first
          upload.
        </p>
      )}
    </div>
  )
}
