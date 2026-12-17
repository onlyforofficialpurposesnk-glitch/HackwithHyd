import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import {
  type ImpactReport,
  InsightsService,
  ProductUpdatesService,
} from "@/client"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute("/_layout/updates")({
  component: UpdatesPage,
  head: () => ({ meta: [{ title: "Product updates - FeedbackIQ" }] }),
})

const VERDICT: Record<string, string> = {
  fewer_reports_after: "Fewer reports after",
  more_reports_after: "More reports after",
  no_clear_change: "No clear change",
  too_little_data: "Too little data",
  no_data_after: "No feedback after this date yet",
}

function Impact({ r }: { r: ImpactReport }) {
  const rows = [r.overall, ...r.themes]
  return (
    <div className="flex flex-col gap-2 mt-3">
      <p className="text-sm rounded-md border-l-4 border-amber-500 bg-muted p-2">
        {r.note}
      </p>
      <p className="text-xs text-muted-foreground">
        Compared {r.before_days} days before with {r.after_days} days after
        (rates are per day, so different window lengths are fair).
      </p>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Theme</TableHead>
            <TableHead className="text-right">Before</TableHead>
            <TableHead className="text-right">After</TableHead>
            <TableHead className="text-right">
              Per day (before → after)
            </TableHead>
            <TableHead>Result</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((x, i) => (
            <TableRow
              key={x.theme_id ?? `all-${i}`}
              className={i === 0 ? "font-medium" : ""}
            >
              <TableCell>{x.name}</TableCell>
              <TableCell className="text-right">{x.before}</TableCell>
              <TableCell className="text-right">{x.after}</TableCell>
              <TableCell className="text-right">
                {x.before_per_day} → {x.after_per_day}
              </TableCell>
              <TableCell>{VERDICT[x.verdict] ?? x.verdict}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function UpdateCard({
  u,
}: {
  u: {
    id: string
    title: string
    description?: string | null
    released_at: string
  }
}) {
  const [report, setReport] = useState<ImpactReport | null>(null)
  const load = useMutation({
    mutationFn: async () =>
      (
        await InsightsService.updateImpact({
          path: { update_id: u.id },
          query: { window_days: 14 },
        })
      ).data,
    onSuccess: setReport,
  })
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-lg">{u.title}</CardTitle>
        <p className="text-sm text-muted-foreground">
          Released {new Date(u.released_at).toLocaleDateString()}
          {u.description ? ` · ${u.description}` : ""}
        </p>
      </CardHeader>
      <CardContent>
        <Button
          variant="outline"
          onClick={() => load.mutate()}
          disabled={load.isPending}
        >
          {load.isPending ? "Comparing…" : "Compare before / after"}
        </Button>
        {report && <Impact r={report} />}
      </CardContent>
    </Card>
  )
}

function UpdatesPage() {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [title, setTitle] = useState("")
  const [description, setDescription] = useState("")
  const [date, setDate] = useState("")
  const list = useQuery({
    queryKey: ["updates"],
    queryFn: async () =>
      (await ProductUpdatesService.updatesListProductUpdates()).data,
  })
  const create = useMutation({
    mutationFn: async () =>
      (
        await ProductUpdatesService.updatesCreateProductUpdate({
          body: {
            title,
            description: description || null,
            released_at: `${date}T00:00:00Z`,
          },
        })
      ).data,
    onSuccess: () => {
      setTitle("")
      setDescription("")
      showSuccessToast("Product update recorded")
      qc.invalidateQueries({ queryKey: ["updates"] })
    },
    onError: () => showErrorToast("Could not save the update."),
  })
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Product updates</h1>
        <p className="text-muted-foreground">
          Record a change, then compare feedback before and after it.
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Record an update</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            className="grid md:grid-cols-4 gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              if (title && date) create.mutate()
            }}
          >
            <Input
              placeholder="Title, e.g. Faster login"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
            <Input
              placeholder="Description (optional)"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
            <Input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              required
            />
            <Button type="submit" disabled={create.isPending}>
              Save
            </Button>
          </form>
        </CardContent>
      </Card>
      {list.data?.count === 0 && (
        <p className="text-muted-foreground">
          No product updates recorded yet.
        </p>
      )}
      {(list.data?.data ?? []).map((u) => (
        <UpdateCard key={u.id} u={u} />
      ))}
    </div>
  )
}
