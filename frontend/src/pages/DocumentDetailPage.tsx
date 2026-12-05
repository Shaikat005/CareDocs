import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useMemo, useState } from "react"
import { useParams } from "react-router"

import { InvoiceReview } from "@/components/documents/InvoiceReview.tsx"
import { PdfPreview } from "@/components/documents/PdfPreview.tsx"
import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { ErrorState } from "@/components/states/ErrorState.tsx"
import { LoadingState } from "@/components/states/LoadingState.tsx"
import { Badge } from "@/components/ui/badge.tsx"
import { Button } from "@/components/ui/button.tsx"
import { ApiError } from "@/services/api.ts"
import {
  fetchContent,
  fetchDocument,
  fetchHistory,
  fetchPreview,
  isActiveStatus,
  retryDocument,
} from "@/services/documents.ts"

export function DocumentDetailPage() {
  const { documentId = "" } = useParams()
  const queryClient = useQueryClient()
  const [offset, setOffset] = useState(0)
  const [requestedPage, setRequestedPage] = useState<number | null>(null)
  const [retryError, setRetryError] = useState<string | null>(null)
  const document = useQuery({
    queryKey: ["document", documentId],
    queryFn: () => fetchDocument(documentId),
    refetchInterval: (query) =>
      query.state.data && isActiveStatus(query.state.data.status)
        ? 2000
        : false,
  })
  const content = useQuery({
    queryKey: ["document-content", documentId, offset],
    queryFn: () => fetchContent(documentId, offset),
  })
  const history = useQuery({
    queryKey: ["document-history", documentId],
    queryFn: () => fetchHistory(documentId),
  })
  const preview = useQuery({
    queryKey: ["document-preview", documentId, document.data?.file_format],
    queryFn: () => fetchPreview(documentId),
    enabled: Boolean(
      document.data &&
      ["pdf", "jpeg", "png"].includes(document.data.file_format)
    ),
  })

  const previewUrl = useMemo(
    () => (preview.data ? URL.createObjectURL(preview.data) : null),
    [preview.data]
  )
  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl)
      }
    }
  }, [previewUrl])

  if (document.isPending) {
    return <LoadingState />
  }
  if (document.isError || !document.data) {
    return (
      <ErrorState
        title="Document unavailable"
        description={
          document.error instanceof ApiError
            ? document.error.message
            : "This document could not be loaded."
        }
        onRetry={() => void document.refetch()}
      />
    )
  }
  const item = document.data
  const canRetry = item.status === "FAILED" || item.status === "NEEDS_REVIEW"

  async function retry() {
    setRetryError(null)
    try {
      await retryDocument(documentId)
      await queryClient.invalidateQueries({
        queryKey: ["document", documentId],
      })
    } catch (error) {
      setRetryError(error instanceof ApiError ? error.message : "Retry failed.")
    }
  }

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        title={item.filename}
        description="Parsed text stays separate from structured invoice values. A validated document has not been indexed for search."
        actions={
          canRetry ? (
            <Button type="button" onClick={() => void retry()}>
              Retry parsing
            </Button>
          ) : null
        }
      />
      {retryError ? (
        <p role="alert" className="text-sm text-destructive">
          {retryError}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2 text-sm">
        <Badge variant="outline">{item.status}</Badge>
        <Badge variant="secondary">{item.file_format.toUpperCase()}</Badge>
        <span className="text-muted-foreground">{item.progress}% parsed</span>
        {item.error_detail ? (
          <span className="text-destructive">{item.error_detail}</span>
        ) : null}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <section
          className="rounded-xl border border-border bg-white p-4"
          aria-label="Original file"
        >
          <h2 className="mb-3 text-sm font-semibold text-navy">Original</h2>
          {preview.data && item.file_format === "pdf" ? (
            <PdfPreview file={preview.data} requestedPage={requestedPage} />
          ) : null}
          {previewUrl && item.file_format !== "pdf" ? (
            <img
              src={previewUrl}
              alt=""
              className="max-h-[480px] w-full object-contain"
            />
          ) : null}
          <a
            className="mt-3 inline-block text-sm text-navy underline"
            href={`/api/v1/documents/${item.id}/file`}
          >
            Download the original file
          </a>
        </section>
        <section
          className="rounded-xl border border-border bg-white p-4"
          aria-label="Extracted content"
        >
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold text-navy">
              Extracted content
            </h2>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={offset === 0}
                onClick={() => setOffset((value) => Math.max(0, value - 10))}
              >
                Previous
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={!content.data || offset + 10 >= content.data.total}
                onClick={() => setOffset((value) => value + 10)}
              >
                Next
              </Button>
            </div>
          </div>
          {content.isPending ? <LoadingState /> : null}
          {content.data?.items.map((segment) => (
            <article
              key={segment.segment_key}
              className="mb-4 border-t border-border pt-3"
            >
              <p className="text-xs text-muted-foreground">
                {segment.segment_key} · {segment.extraction_method}
                {segment.ocr_mean_confidence !== null
                  ? ` · OCR score ${segment.ocr_mean_confidence.toFixed(0)}`
                  : ""}
                {segment.preprocessing ? ` · ${segment.preprocessing}` : ""}
              </p>
              {segment.page_number !== null ? (
                <button
                  type="button"
                  className="mt-1 text-xs text-navy underline"
                  onClick={() => {
                    if (segment.page_number !== null) {
                      setRequestedPage(segment.page_number)
                    }
                  }}
                >
                  Show page {segment.page_number}
                </button>
              ) : null}
              {segment.warnings.map((warning) => (
                <p key={warning} className="mt-1 text-xs text-muted-foreground">
                  {warning}
                </p>
              ))}
              <pre className="mt-2 text-sm whitespace-pre-wrap text-navy">
                {segment.text || "No text"}
              </pre>
              {segment.tables.map((table) => (
                <div key={table.table_id} className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <tbody>
                      {table.rows.slice(0, 20).map((row, rowIndex) => (
                        <tr
                          key={`${table.table_id}-${rowIndex}`}
                          className="border-b border-border"
                        >
                          {row.map((cell, cellIndex) => (
                            <td
                              key={`${rowIndex}-${cellIndex}`}
                              className="px-2 py-1"
                            >
                              {cell ?? ""}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </article>
          ))}
        </section>
      </div>
      <section aria-label="Invoice review">
        <h2 className="mb-2 text-sm font-semibold text-navy">Invoice review</h2>
        <InvoiceReview documentId={documentId} onOpenPage={setRequestedPage} />
      </section>
      <section aria-label="Processing history">
        <h2 className="mb-2 text-sm font-semibold text-navy">
          Processing history
        </h2>
        <ul className="divide-y divide-border rounded-xl border border-border bg-white">
          {history.data?.map((job) => (
            <li key={job.id} className="px-4 py-3 text-sm">
              <p className="font-medium text-navy">
                {job.status} · {job.attempt_count} attempts
              </p>
              {job.error_detail ? (
                <p className="text-destructive">{job.error_detail}</p>
              ) : null}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
