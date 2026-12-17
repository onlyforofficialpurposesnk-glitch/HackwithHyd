import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { MemoryService } from "@/client"
import { StatusBadge } from "@/components/Insights/StatusBadge"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export const Route = createFileRoute("/_layout/recommendations")({
  component: RecommendationsPage,
  head: () => ({ meta: [{ title: "Recommendations - FeedbackIQ" }] }),
})

function RecommendationsPage() {
  const recs = useQuery({
    queryKey: ["recommendations"],
    queryFn: async () => (await MemoryService.recommendations()).data,
  })
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Recommendations</h1>
        <p className="text-muted-foreground">
          One suggested next step per theme. Each one shows the customer
          feedback it is based on.
        </p>
      </div>
      {recs.data?.length === 0 && (
        <p className="text-muted-foreground">No recommendations yet.</p>
      )}
      {(recs.data ?? []).map((r) => (
        <Card key={r.insight_id}>
          <CardHeader className="pb-2">
            <div className="flex items-center gap-2 flex-wrap">
              <StatusBadge status={r.status} />
              <CardTitle className="text-lg">{r.theme_name}</CardTitle>
              {r.confidence && (
                <Badge variant="outline">{r.confidence} confidence</Badge>
              )}
              {r.memory_used && <Badge variant="outline">uses memory</Badge>}
            </div>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 text-sm">
            <p className="text-base font-medium">{r.recommendation}</p>
            <p className="text-muted-foreground">{r.what_changed}</p>
            <div>
              <div className="font-semibold mb-1">
                Evidence ({r.evidence.length})
              </div>
              <ul className="flex flex-col gap-1">
                {r.evidence.map((e) => (
                  <li key={e.id} className="rounded bg-muted px-2 py-1">
                    “{e.text}”
                    <span className="text-xs text-muted-foreground">
                      {" "}
                      · {e.sentiment} · id {e.id.slice(0, 8)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
