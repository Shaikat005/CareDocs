import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { Link } from "react-router"

import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { EmptyState } from "@/components/states/EmptyState.tsx"
import { ErrorState } from "@/components/states/ErrorState.tsx"
import { LoadingState } from "@/components/states/LoadingState.tsx"
import { Badge } from "@/components/ui/badge.tsx"
import { fetchDocuments, isActiveStatus } from "@/services/documents.ts"

const filters = [
  "",
  "QUEUED",
  "PROCESSING",
  "PARSED",
  "VALIDATED",
  "NEEDS_REVIEW",
  "FAILED",
]

export function DocumentsPage() {
  const [status, setStatus] = useState("")
  const documents = useQuery({
    queryKey: ["documents", status],
    queryFn: () => fetchDocuments(status),
    refetchInterval: (query) =>
      query.state.data?.items.some((item) => isActiveStatus(item.status))
        ? 2000
        : false,
  })

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        title="Documents"
        description="Parsed means text and tables were stored. Validated means financial checks finished. Search indexing runs after extraction."
      />
      <div
        className="flex flex-wrap gap-2"
        role="group"
        aria-label="Filter by status"
      >
        {filters.map((filter) => (
          <button
            key={filter || "all"}
            type="button"
            onClick={() => setStatus(filter)}
            className={
              status === filter
                ? "rounded-md bg-primary px-3 py-1.5 text-sm text-primary-foreground"
                : "rounded-md border border-border bg-card px-3 py-1.5 text-sm text-foreground"
            }
          >
            {filter || "All"}
          </button>
        ))}
      </div>
      {documents.isPending ? <LoadingState /> : null}
      {documents.isError ? (
        <ErrorState
          title="Documents could not be loaded"
          description="The document list is unavailable."
          onRetry={() => void documents.refetch()}
        />
      ) : null}
      {documents.data && documents.data.items.length === 0 ? (
        <EmptyState
          title="No documents yet"
          description="Upload a PDF, image, spreadsheet, or CSV to start parsing."
        />
      ) : null}
      {documents.data && documents.data.items.length > 0 ? (
        <div className="overflow-x-auto rounded-xl border border-border bg-card">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="border-b border-border text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-medium">File</th>
                <th className="px-4 py-3 font-medium">Format</th>
                <th className="px-4 py-3 font-medium">Size</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Progress</th>
                <th className="px-4 py-3 font-medium">Units</th>
              </tr>
            </thead>
            <tbody>
              {documents.data.items.map((document) => (
                <tr
                  key={document.id}
                  className="border-b border-border last:border-0"
                >
                  <td className="px-4 py-3">
                    <Link
                      className="block max-w-xs truncate font-medium text-foreground underline"
                      to={`/documents/${document.id}`}
                    >
                      {document.filename}
                    </Link>
                    <p className="text-xs text-muted-foreground">
                      {new Date(document.created_at).toLocaleString()}
                    </p>
                  </td>
                  <td className="px-4 py-3 uppercase">
                    {document.file_format}
                  </td>
                  <td className="px-4 py-3">
                    {document.byte_size.toLocaleString()} B
                  </td>
                  <td className="px-4 py-3">
                    <Badge variant="outline">{document.status}</Badge>
                    {document.warning_count > 0 ? (
                      <span className="ml-2 text-xs text-muted-foreground">
                        {document.warning_count} warnings
                      </span>
                    ) : null}
                  </td>
                  <td className="px-4 py-3">{document.progress}%</td>
                  <td className="px-4 py-3">
                    {document.page_count ??
                      document.sheet_count ??
                      document.row_count ??
                      "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  )
}
