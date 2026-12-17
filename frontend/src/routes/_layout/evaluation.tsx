import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { MemoryService } from "@/client"
import { StatusBadge } from "@/components/Insights/StatusBadge"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const Route = createFileRoute("/_layout/evaluation")({
  component: EvaluationPage,
  head: () => ({ meta: [{ title: "Evaluation - FeedbackIQ" }] }),
})

function ratio(x: number, n: number) {
  return n ? `${x}/${n} (${Math.round((100 * x) / n)}%)` : "0/0"
}

function EvaluationPage() {
  const ev = useQuery({
    queryKey: ["eval"],
    queryFn: async () => (await MemoryService.evalResults()).data,
    retry: false,
  })
  const d = ev.data
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">
          Evaluation: does memory help?
        </h1>
        <p className="text-muted-foreground">
          The same synthetic feedback (January, then late January) loaded into
          two fresh teams, each with its own new Hindsight memory bank. Same
          pipeline; the only difference is whether the agent recalls past
          memories. Ground truth comes from the database: a theme is "recurring"
          if it had feedback in January.
        </p>
      </div>
      {ev.isError && (
        <p className="text-muted-foreground">
          No eval yet. Run backend/scripts/eval_memory.py.
        </p>
      )}
      {d && (
        <>
          <div className="grid gap-4 md:grid-cols-2">
            <Card className="border-primary">
              <CardHeader className="pb-2">
                <CardTitle>With Hindsight memory</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-4xl font-bold">
                  {ratio(d.on.recognised, d.on.recurring_themes)}
                </div>
                <p className="text-sm text-muted-foreground">
                  recurring issues recognised as "seen before"
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle>Without memory</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-4xl font-bold">
                  {ratio(d.off.recognised, d.off.recurring_themes)}
                </div>
                <p className="text-sm text-muted-foreground">
                  recurring issues recognised as "seen before"
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle>All metrics</CardTitle>
            </CardHeader>
            <CardContent>
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-muted-foreground">
                    <th className="py-1">Metric</th>
                    <th>Memory ON</th>
                    <th>Memory OFF</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-t">
                    <td className="py-1">Recurring issues recognised</td>
                    <td>{ratio(d.on.recognised, d.on.recurring_themes)}</td>
                    <td>{ratio(d.off.recognised, d.off.recurring_themes)}</td>
                  </tr>
                  <tr className="border-t">
                    <td className="py-1">
                      New issues wrongly called "seen before"
                    </td>
                    <td>{ratio(d.on.new_called_seen, d.on.new_themes)}</td>
                    <td>{ratio(d.off.new_called_seen, d.off.new_themes)}</td>
                  </tr>
                  <tr className="border-t">
                    <td className="py-1">
                      Memories recalled per insight (avg)
                    </td>
                    <td>{d.on.recalled_avg}</td>
                    <td>{d.off.recalled_avg}</td>
                  </tr>
                  <tr className="border-t">
                    <td className="py-1">
                      Insights with evidence-backed recommendation
                    </td>
                    <td>
                      {d.on.with_recommendation}/{d.on.insights}
                    </td>
                    <td>
                      {d.off.with_recommendation}/{d.off.insights}
                    </td>
                  </tr>
                </tbody>
              </table>
              <p className="mt-3 text-xs text-muted-foreground">
                Trend numbers are computed in code and are identical in both
                runs; memory changes what the agent knows about history.
                "Recognised" is a keyword check on the agent's sentence, so it
                is approximate. Run {d.run},{" "}
                {new Date(d.ran_at).toLocaleString()}.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle>Team isolation</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2 text-sm">
              <Badge
                variant={d.hindsight_leaks === 0 ? "default" : "destructive"}
              >
                Hindsight: {d.hindsight_leaks} memories leaked between teams
              </Badge>
              <Badge variant={d.db_leak ? "destructive" : "default"}>
                Database: {d.db_leak ? "leak found" : "no rows shared"}
              </Badge>
            </CardContent>
          </Card>

          <div className="flex flex-col gap-3">
            <h2 className="text-lg font-semibold">
              Same theme, same data: what the agent said
            </h2>
            {d.pairs.map((p) => (
              <Card key={p.theme}>
                <CardHeader className="pb-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <StatusBadge status={p.status} />
                    <CardTitle className="text-base">{p.theme}</CardTitle>
                  </div>
                </CardHeader>
                <CardContent className="grid gap-3 md:grid-cols-2 text-sm">
                  <div className="rounded bg-muted p-2">
                    <div className="font-semibold mb-1">
                      Memory ON (recalled {p.recalled})
                    </div>
                    {p.on}
                  </div>
                  <div className="rounded border p-2">
                    <div className="font-semibold mb-1">Memory OFF</div>
                    {p.off ?? (
                      <span className="text-muted-foreground">
                        Theme grouped differently in this run.
                      </span>
                    )}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
