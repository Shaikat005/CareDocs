import { useQuery } from "@tanstack/react-query"
import { useState, type FormEvent } from "react"

import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { LoadingState } from "@/components/states/LoadingState.tsx"
import { Button } from "@/components/ui/button.tsx"
import { ApiError, sendJson } from "@/services/api.ts"
import { fetchDocuments } from "@/services/documents.ts"

type Finding = {
  match_status: string
  field_name: string | null
  source_value: string | null
  reference_value: string | null
  difference: string | null
  outcome: string
  severity: string
}

export function ReconciliationPage() {
  const documents = useQuery({
    queryKey: ["documents", ""],
    queryFn: () => fetchDocuments(""),
  })
  const [sourceId, setSourceId] = useState("")
  const [referenceId, setReferenceId] = useState("")
  const [findings, setFindings] = useState<Finding[]>([])
  const [message, setMessage] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function compare(event: FormEvent) {
    event.preventDefault()
    setPending(true)
    setMessage(null)
    try {
      const response = await sendJson<{ findings: Finding[] }>(
        "/api/v1/reconciliation",
        "POST",
        { source_document_id: sourceId, reference_document_id: referenceId }
      )
      setFindings(response.data.findings)
    } catch (error) {
      setFindings([])
      setMessage(error instanceof ApiError ? error.message : "Comparison failed.")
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
      <form className="grid gap-3 sm:grid-cols-2" onSubmit={(event) => void compare(event)}>
        <DocumentSelect label="Source" value={sourceId} onChange={setSourceId} documents={documents.data?.items ?? []} />
        <DocumentSelect label="Reference" value={referenceId} onChange={setReferenceId} documents={documents.data?.items ?? []} />
        <Button type="submit" disabled={pending || sourceId === "" || referenceId === ""}>
          Compare
        </Button>
      </form>
      {message ? <p role="alert" className="text-sm text-destructive">{message}</p> : null}
      <div className="overflow-x-auto rounded-xl border border-border bg-white">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-border text-xs text-muted-foreground">
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Field</th>
              <th className="px-3 py-2">Source</th>
              <th className="px-3 py-2">Reference</th>
              <th className="px-3 py-2">Difference</th>
            </tr>
          </thead>
          <tbody>
            {findings.map((item, index) => (
              <tr key={`${item.outcome}-${index}`} className="border-b border-border">
                <td className="px-3 py-2">{item.match_status}</td>
                <td className="px-3 py-2">{item.field_name ?? item.outcome}</td>
                <td className="px-3 py-2">{item.source_value ?? "Not present"}</td>
                <td className="px-3 py-2">{item.reference_value ?? "Not present"}</td>
                <td className="px-3 py-2">{item.difference ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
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
        className="rounded-md border border-border bg-white px-3 py-2 text-sm text-navy"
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
