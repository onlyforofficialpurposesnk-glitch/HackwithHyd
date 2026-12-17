import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Search } from "lucide-react"
import { useState } from "react"

import { FeedbackService, type UploadResult } from "@/client"
import { Badge } from "@/components/ui/badge"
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

export const Route = createFileRoute("/_layout/feedback")({
  component: FeedbackPage,
  head: () => ({ meta: [{ title: "Feedback - FeedbackIQ" }] }),
})

const CATEGORIES = [
  "bug",
  "feature_request",
  "performance",
  "ui_ux",
  "positive",
  "other",
]
const SENTIMENTS = ["positive", "negative", "neutral"]

function apiDetail(err: unknown): string {
  const e = err as {
    response?: { data?: { detail?: unknown } }
    message?: string
  }
  const d = e.response?.data?.detail
  return typeof d === "string" ? d : (e.message ?? "Request failed")
}

function Select({
  value,
  onChange,
  options,
  label,
}: {
  value: string
  onChange: (v: string) => void
  options: string[]
  label: string
}) {
  return (
    <select
      aria-label={label}
      className="border rounded-md px-2 h-9 bg-background text-sm"
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      <option value="">All {label}</option>
      {options.map((o) => (
        <option key={o} value={o}>
          {o.replace("_", " ")}
        </option>
      ))}
    </select>
  )
}

function UploadCard() {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<UploadResult | null>(null)
  const upload = useMutation({
    mutationFn: async (f: File) =>
      (await FeedbackService.uploadFeedback({ body: { file: f } })).data,
    onSuccess: (data) => {
      setResult(data)
      showSuccessToast(`${data.batch.rows_kept} new feedback items added`)
      qc.invalidateQueries()
    },
    onError: (err) => showErrorToast(apiDetail(err)),
  })
  const b = result?.batch
  return (
    <Card>
      <CardHeader>
        <CardTitle>Upload CSV</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div className="flex gap-2">
          <Input
            type="file"
            accept=".csv,.tsv,.txt"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <Button
            disabled={!file || upload.isPending}
            onClick={() => file && upload.mutate(file)}
          >
            {upload.isPending ? "Uploading…" : "Upload"}
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Any CSV with a feedback column works. Column names, separators,
          encodings and date formats are detected automatically.
        </p>
        {b && (
          <div className="rounded-md bg-muted p-3 text-sm">
            <div className="font-medium mb-1">
              {b.filename}: kept {b.rows_kept} of {b.rows_total} rows
            </div>
            <div className="text-muted-foreground">
              Duplicates {b.rows_duplicate} · Empty {b.rows_empty} · Junk{" "}
              {b.rows_junk} · Bad dates {b.rows_bad_date} · Personal data
              removed in {b.rows_pii_redacted}
            </div>
            <div className="text-muted-foreground">
              Text column “{b.text_column}”
              {b.date_column ? `, date column “${b.date_column}”` : ""}
            </div>
            {result.warnings.length > 0 && (
              <ul className="list-disc pl-5 mt-1">
                {result.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function AddOneCard() {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [text, setText] = useState("")
  const [source, setSource] = useState("")
  const add = useMutation({
    mutationFn: async () =>
      (
        await FeedbackService.createFeedback({
          body: { text, source: source || null },
        })
      ).data,
    onSuccess: () => {
      setText("")
      showSuccessToast("Feedback added")
      qc.invalidateQueries()
    },
    onError: (err) => {
      const status = (err as { response?: { status?: number } }).response
        ?.status
      showErrorToast(
        status === 409 ? "This feedback already exists." : apiDetail(err),
      )
    },
  })
  return (
    <Card>
      <CardHeader>
        <CardTitle>Add one item</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        <textarea
          className="border rounded-md p-2 min-h-20 bg-background text-sm"
          placeholder="What did the customer say?"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="flex gap-2">
          <Input
            placeholder="Source (optional), e.g. support"
            value={source}
            onChange={(e) => setSource(e.target.value)}
          />
          <Button
            disabled={!text.trim() || add.isPending}
            onClick={() => add.mutate()}
          >
            Add
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function AnalysisBar() {
  const qc = useQueryClient()
  const status = useQuery({
    queryKey: ["analysis"],
    queryFn: async () => (await FeedbackService.analysisStatus()).data,
    refetchInterval: (q) => {
      const d = q.state.data
      const busy = d && (d.running || d.pending > 0 || d.processing > 0)
      if (!busy && d) qc.invalidateQueries({ queryKey: ["feedback"] })
      return busy ? 2000 : false
    },
  })
  const retry = useMutation({
    mutationFn: async () => (await FeedbackService.startAnalysis()).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["analysis"] }),
  })
  const d = status.data
  if (!d) return null
  const busy = d.running || d.pending > 0 || d.processing > 0
  return (
    <div className="flex items-center gap-3 text-sm rounded-md border px-3 py-2">
      <span className={busy ? "animate-pulse" : ""}>
        {busy ? "Analysing… " : "Analysis up to date. "}
        Classified {d.done} · Pending {d.pending + d.processing} · Failed{" "}
        {d.failed}
      </span>
      {d.failed > 0 && !busy && (
        <Button size="sm" variant="outline" onClick={() => retry.mutate()}>
          Retry failed
        </Button>
      )}
    </div>
  )
}

function FeedbackTable() {
  const [q, setQ] = useState("")
  const [category, setCategory] = useState("")
  const [sentiment, setSentiment] = useState("")
  const list = useQuery({
    queryKey: ["feedback", q, category, sentiment],
    queryFn: async () =>
      (
        await FeedbackService.listFeedback({
          query: {
            q: q || undefined,
            category: category || undefined,
            sentiment: sentiment || undefined,
            limit: 100,
          },
        })
      ).data,
  })
  const rows = list.data?.data ?? []
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          Feedback inbox {list.data ? `(${list.data.count})` : ""}
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div className="flex gap-2 flex-wrap">
          <Input
            className="max-w-xs"
            placeholder="Search text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <Select
            label="categories"
            value={category}
            onChange={setCategory}
            options={CATEGORIES}
          />
          <Select
            label="sentiments"
            value={sentiment}
            onChange={setSentiment}
            options={SENTIMENTS}
          />
        </div>
        {rows.length === 0 && !list.isLoading ? (
          <div className="flex flex-col items-center text-center py-10">
            <div className="rounded-full bg-muted p-4 mb-3">
              <Search className="h-6 w-6 text-muted-foreground" />
            </div>
            <p className="text-muted-foreground">
              No feedback yet. Upload a CSV to get started.
            </p>
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Date</TableHead>
                <TableHead>Feedback</TableHead>
                <TableHead>Category</TableHead>
                <TableHead>Sentiment</TableHead>
                <TableHead>Issue</TableHead>
                <TableHead>Source</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((f) => (
                <TableRow key={f.id}>
                  <TableCell className="whitespace-nowrap">
                    {new Date(f.received_at).toLocaleDateString()}
                  </TableCell>
                  <TableCell className="max-w-md whitespace-normal">
                    {f.text}
                  </TableCell>
                  <TableCell>
                    {f.category?.replace("_", " ") ??
                      (f.analysis_status === "failed" ? "failed" : "…")}
                  </TableCell>
                  <TableCell>
                    {f.sentiment && (
                      <Badge
                        variant={
                          f.sentiment === "negative"
                            ? "destructive"
                            : f.sentiment === "positive"
                              ? "default"
                              : "outline"
                        }
                      >
                        {f.sentiment}
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {f.issue}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {f.source}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  )
}

function FeedbackPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Feedback</h1>
        <p className="text-muted-foreground">
          Upload a CSV or add feedback by hand. It is cleaned, classified and
          grouped automatically.
        </p>
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <UploadCard />
        <AddOneCard />
      </div>
      <AnalysisBar />
      <FeedbackTable />
      <p className="text-xs text-muted-foreground">
        Emails, phone numbers and card numbers are removed before anything is
        stored or sent to the AI.
      </p>
    </div>
  )
}
