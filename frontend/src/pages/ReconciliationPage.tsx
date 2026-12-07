import { useQuery } from "@tanstack/react-query"
import { useState, type FormEvent } from "react"

import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { LoadingState } from "@/components/states/LoadingState.tsx"
import { Button } from "@/components/ui/button.tsx"
import { ApiError, sendJson } from "@/services/api.ts"
import { fetchDocuments } from "@/services/documents.ts"

type Finding = {
  match_status: string
  match_label: string
  outcome_label: string
  field_name: string | null
  source_value: string | null
  reference_value: string | null
  difference: string | null
  outcome: string
  severity: string
  source_invoice_number: string | null
  reference_invoice_number: string | null
  supplier_name: string | null
  source_filename: string | null
  reference_filename: string | null
}

type Comparison = {
  status: string
  summary: Record<string, number>
  findings: Finding[]
}

export function ReconciliationPage() {
  const documents = useQuery({
    queryKey: ["documents", ""],
    queryFn: () => fetchDocuments(""),
  })
  const [sourceId, setSourceId] = useState("")
  const [referenceId, setReferenceId] = useState("")
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function compare(event: FormEvent) {
    event.preventDefault()
    setPending(true)
    setMessage(null)
    try {
      const response = await sendJson<Comparison>(
        "/api/v1/reconciliation",
        "POST",
        { source_document_id: sourceId, reference_document_id: referenceId }
      )
      setComparison(response.data)
    } catch (error) {
      setComparison(null)
      setMessage(
        error instanceof ApiError ? error.message : "Comparison failed."
      )
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        title="Reconciliation"
        description="Compare a source document with a PDF or spreadsheet. Neither invoice is changed."
      />
      {documents.isPending ? <LoadingState /> : null}
      <form
        className="grid gap-3 sm:grid-cols-2"
        onSubmit={(event) => void compare(event)}
      >
        <DocumentSelect
          label="Source"
          value={sourceId}
          onChange={setSourceId}
          documents={documents.data?.items ?? []}
        />
        <DocumentSelect
          label="Reference"
          value={referenceId}
          onChange={setReferenceId}
          documents={documents.data?.items ?? []}
        />
        <Button
          type="submit"
          disabled={pending || sourceId === "" || referenceId === ""}
        >
          Compare
        </Button>
      </form>
      {message ? (
        <p role="alert" className="text-sm text-destructive">
          {message}
        </p>
      ) : null}
      {comparison ? (
        <div className="flex min-w-0 flex-col gap-3">
          <p className="text-sm text-muted-foreground">
            {comparison.status === "STALE"
              ? "This comparison is stale because a document was reprocessed."
              : "Comparison finished."}{" "}
            {Object.entries(comparison.summary)
              .map(([status, count]) => `${labelFor(status)} ${count}`)
              .join(" · ")}
          </p>
          <div className="max-w-full overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-max min-w-full text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground">
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Source invoice</th>
                  <th className="px-3 py-2">Reference invoice</th>
                  <th className="px-3 py-2">Supplier</th>
                  <th className="px-3 py-2">Field</th>
                  <th className="px-3 py-2">Source value</th>
                  <th className="px-3 py-2">Reference value</th>
                  <th className="px-3 py-2">Difference</th>
                </tr>
              </thead>
              <tbody>
                {comparison.findings.map((item, index) => (
                  <tr
                    key={`${item.outcome}-${index}`}
                    className="border-b border-border"
                  >
                    <td className="px-3 py-2">
                      {item.outcome === "not_comparable"
                        ? item.outcome_label
                        : item.match_label}
                    </td>
                    <td className="px-3 py-2">
                      {item.source_invoice_number ?? "Not present"}
                      <span className="block text-xs text-muted-foreground">
                        {item.source_filename ?? ""}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      {item.reference_invoice_number ?? "Not present"}
                      <span className="block text-xs text-muted-foreground">
                        {item.reference_filename ?? ""}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      {item.supplier_name ?? "Not present"}
                    </td>
                    <td className="px-3 py-2">
                      {item.field_name ?? item.outcome_label}
                    </td>
                    <td className="px-3 py-2">
                      {item.source_value ?? "Not present"}
                    </td>
                    <td className="px-3 py-2">
                      {item.reference_value ?? "Not present"}
                    </td>
                    <td className="px-3 py-2">{item.difference ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  )
}

function labelFor(status: string) {
  if (status === "matched") return "Matched"
  if (status === "unmatched_source") return "Unmatched source"
  if (status === "unmatched_reference") return "Unmatched reference"
  if (status === "ambiguous") return "Ambiguous"
  return status.replaceAll("_", " ")
}

function DocumentSelect({
  label,
  value,
  onChange,
  documents,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  documents: { id: string; filename: string }[]
}) {
  return (
    <label className="flex flex-col gap-1 text-xs text-muted-foreground">
      {label}
      <select
        className="rounded-md border border-border bg-card px-3 py-2 text-sm text-foreground"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">Select a document</option>
        {documents.map((item) => (
          <option key={item.id} value={item.id}>
            {item.filename}
          </option>
        ))}
      </select>
    </label>
  )
}
