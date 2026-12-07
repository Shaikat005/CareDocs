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
  indexDocument,
  isActiveStatus,
  retryDocument,
} from "@/services/documents.ts"

export function DocumentDetailPage() {
  const { documentId = "" } = useParams()
  const queryClient = useQueryClient()
  const [offset, setOffset] = useState(0)
  const [requestedPage, setRequestedPage] = useState<number | null>(null)
  const [retryError, setRetryError] = useState<string | null>(null)
  const [indexMessage, setIndexMessage] = useState<string | null>(null)
  const document = useQuery({
    queryKey: ["document", documentId],
    queryFn: () => fetchDocument(documentId),
    refetchInterval: (query) =>
      query.state.data && isActiveStatus(query.state.data.status)
        ? 2000
        : false,
  })
  const revision = document.data?.status ?? ""
  const content = useQuery({
    queryKey: ["document-content", documentId, offset, revision],
    queryFn: () => fetchContent(documentId, offset),
    enabled: document.isSuccess,
  })
  const history = useQuery({
    queryKey: ["document-history", documentId, revision],
    queryFn: () => fetchHistory(documentId),
    enabled: document.isSuccess,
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

  async function reindex() {
    setIndexMessage(null)
    setRetryError(null)
    try {
      const outcome = await indexDocument(documentId)
      setIndexMessage(
        outcome.detail ??
          `Search index ${outcome.status}: ${outcome.embeddings} embeddings.`
      )
      await queryClient.invalidateQueries({
        queryKey: ["document", documentId],
      })
    } catch (error) {
      setRetryError(
        error instanceof ApiError ? error.message : "Search indexing failed."
      )
    }
  }

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        title={item.filename}
        description="Parsed text stays separate from structured invoice values. Search indexing runs after extraction."
        actions={
          <div className="flex flex-wrap gap-2">
            {item.search_index_status === "failed" ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => void reindex()}
              >
                Retry search index
              </Button>
            ) : null}
            {canRetry ? (
              <Button type="button" onClick={() => void retry()}>
                Retry parsing
              </Button>
            ) : null}
          </div>
        }
      />
      {retryError ? (
        <p role="alert" className="text-sm text-destructive">
          {retryError}
        </p>
      ) : null}
      {indexMessage ? (
        <p role="status" className="text-sm text-muted-foreground">
          {indexMessage}
        </p>
      ) : null}
      <div className="flex min-w-0 flex-wrap gap-2 text-sm">
        <Badge variant="outline">{item.status}</Badge>
        <Badge variant="secondary">{item.file_format.toUpperCase()}</Badge>
        <Badge variant="outline">{indexLabel(item.search_index_status)}</Badge>
        {item.status === "FAILED" ? null : (
          <span className="text-muted-foreground">{item.progress}% parsed</span>
        )}
        {item.error_detail ? (
          <span className="text-destructive">{item.error_detail}</span>
        ) : null}
      </div>
      {statusNote(item.status) ? (
        <p className="text-sm text-muted-foreground">
          {statusNote(item.status)}
        </p>
      ) : null}
      {spreadsheetFormat(item.file_format) ? (
        <a
          className="text-sm text-foreground underline"
          href={`/api/v1/documents/${item.id}/file`}
        >
          Download the original file
        </a>
      ) : null}
      <div
        className={
          spreadsheetFormat(item.file_format)
            ? "grid min-w-0 gap-4"
            : "grid min-w-0 gap-4 lg:grid-cols-2"
        }
      >
        {spreadsheetFormat(item.file_format) ? null : (
          <section
            className="document-preview min-w-0 rounded-xl border border-border p-4"
            aria-label="Original file"
          >
            <h2 className="mb-3 text-sm font-semibold text-foreground">
              Original
            </h2>
            {item.status === "FAILED" && item.file_format === "pdf" ? (
              <p role="alert" className="text-sm text-destructive">
                {item.error_detail ?? "This PDF could not be opened."}
              </p>
            ) : null}
            {item.status !== "FAILED" &&
            preview.data &&
            item.file_format === "pdf" ? (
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
              className="mt-3 inline-block text-sm text-foreground underline"
              href={`/api/v1/documents/${item.id}/file`}
            >
              Download the original file
            </a>
          </section>
        )}
        <section
          className="min-w-0 overflow-hidden rounded-xl border border-border bg-card p-4"
          aria-label="Extracted content"
        >
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold text-foreground">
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
              {content.data ? (
                <span className="self-center text-xs text-muted-foreground">
                  {offset + 1}–{Math.min(offset + 10, content.data.total)} of{" "}
                  {content.data.total}
                </span>
              ) : null}
            </div>
          </div>
          {content.isPending ? <LoadingState /> : null}
          {content.data && content.data.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No parsed text is stored yet.
            </p>
          ) : null}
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
                  className="mt-1 text-xs text-foreground underline"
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
              {segment.tables.map((table) => (
                <SheetTable key={table.table_id} table={table} />
              ))}
              <details className="mt-3">
                <summary className="cursor-pointer text-sm text-foreground">
                  Raw extracted text
                </summary>
                <pre className="mt-2 overflow-x-auto text-sm break-words whitespace-pre-wrap text-foreground">
                  {segment.text || "No text"}
                </pre>
              </details>
            </article>
          ))}
        </section>
      </div>
      <section aria-label="Invoice review">
        <h2 className="mb-2 text-sm font-semibold text-foreground">
          Invoice review
        </h2>
        <InvoiceReview
          documentId={documentId}
          status={item.status}
          onOpenPage={setRequestedPage}
        />
      </section>
      <section aria-label="Processing history">
        <h2 className="mb-2 text-sm font-semibold text-foreground">
          Processing history
        </h2>
        <ul className="divide-y divide-border rounded-xl border border-border bg-card">
          {history.data?.map((job) => (
            <li key={job.id} className="px-4 py-3 text-sm">
              <p className="font-medium text-foreground">
                {job.stage} · {job.status} · {job.attempt_count} attempts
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

function spreadsheetFormat(fileFormat: string) {
  return fileFormat === "xlsx" || fileFormat === "xls" || fileFormat === "csv"
}

function SheetTable({
  table,
}: {
  table: { table_id: string; rows: (string | null)[][] }
}) {
  if (table.rows.length === 0) {
    return null
  }
  const [header, ...body] = table.rows
  const rows = body.length > 0 ? body : table.rows
  return (
    <div className="mt-3 max-w-full overflow-x-auto">
      <table className="w-max min-w-full text-left text-sm">
        {body.length > 0 ? (
          <thead>
            <tr className="border-b border-border text-xs text-muted-foreground">
              {header.map((cell, cellIndex) => (
                <th
                  key={`${table.table_id}-h-${cellIndex}`}
                  className="px-3 py-2 font-medium"
                >
                  {(cell ?? "").replaceAll("_", " ")}
                </th>
              ))}
            </tr>
          </thead>
        ) : null}
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr
              key={`${table.table_id}-${rowIndex}`}
              className="border-b border-border"
            >
              {row.map((cell, cellIndex) => (
                <td key={`${rowIndex}-${cellIndex}`} className="px-3 py-2">
                  {cell ?? ""}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function indexLabel(status: string | undefined) {
  if (status === "ready") {
    return "Search index ready"
  }
  if (status === "failed") {
    return "Search index failed"
  }
  return "Search index pending"
}

function statusNote(status: string) {
  if (status === "PARSED") {
    return "Parsing finished. Invoice extraction has not run."
  }
  if (status === "EXTRACTING") {
    return "Parsing finished. Invoice extraction is in progress."
  }
  if (status === "DEFERRED_QUOTA") {
    return "Parsing finished. Invoice extraction is waiting for the local quota."
  }
  if (status === "FAILED") {
    return "Processing failed before a completed invoice extraction."
  }
  if (
    status === "VALIDATED" ||
    status === "NEEDS_REVIEW" ||
    status === "COMPLETED"
  ) {
    return "Parsing finished and invoice extraction has run."
  }
  return ""
}
