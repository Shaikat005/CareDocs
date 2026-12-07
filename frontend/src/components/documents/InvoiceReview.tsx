import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { ErrorState } from "@/components/states/ErrorState.tsx"
import { LoadingState } from "@/components/states/LoadingState.tsx"
import { Badge } from "@/components/ui/badge.tsx"
import { Button } from "@/components/ui/button.tsx"
import { ApiError } from "@/services/api.ts"
import {
  correctInvoice,
  fetchInvoices,
  reviewInvoice,
} from "@/services/invoices.ts"
import {
  CORRECTION_FIELDS,
  type CorrectionField,
  type InvoiceRecord,
  type ValidationFinding,
} from "@/types/invoices.ts"

type InvoiceReviewProps = {
  documentId: string
  status: string
  onOpenPage: (page: number) => void
}

const labels: Record<CorrectionField, string> = {
  invoice_number: "Invoice number",
  invoice_date: "Invoice date",
  supplier_name: "Supplier",
  customer_name: "Customer",
  currency: "Currency",
  subtotal: "Subtotal",
  tax: "Tax",
  total: "Total",
}

function displayValue(
  name: CorrectionField,
  value: string | null,
  currency: string | null
) {
  if (value === null || value === "") {
    return "Not present"
  }
  if (name !== "subtotal" && name !== "tax" && name !== "total") {
    return value
  }
  const amount = Number(value)
  if (
    !Number.isFinite(amount) ||
    currency === null ||
    !/^[A-Z]{3}$/.test(currency)
  ) {
    return value
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
  }).format(amount)
}

export function InvoiceReview({
  documentId,
  status,
  onOpenPage,
}: InvoiceReviewProps) {
  const invoices = useQuery({
    queryKey: ["invoices", documentId, status],
    queryFn: () => fetchInvoices(documentId),
  })

  if (invoices.isPending) {
    return <LoadingState />
  }
  if (invoices.isError) {
    return (
      <ErrorState
        title="Invoices unavailable"
        description={
          invoices.error instanceof ApiError
            ? invoices.error.message
            : "Invoice records could not be loaded."
        }
        onRetry={() => void invoices.refetch()}
      />
    )
  }
  if (invoices.data.invoices.length === 0) {
    return (
      <div className="flex flex-col gap-2">
        <p className="text-sm text-muted-foreground">
          No financial invoice was stored for this document.
        </p>
        <FindingGroups findings={invoices.data.findings} />
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {invoices.data.invoices.map((invoice) => (
        <InvoiceCard
          key={invoice.id}
          documentId={documentId}
          invoice={invoice}
          findings={invoices.data.findings.filter(
            (item) => item.invoice_id === invoice.id || item.invoice_id === null
          )}
          onOpenPage={onOpenPage}
        />
      ))}
    </div>
  )
}

function InvoiceCard({
  documentId,
  invoice,
  findings,
  onOpenPage,
}: {
  documentId: string
  invoice: InvoiceRecord
  findings: ValidationFinding[]
  onOpenPage: (page: number) => void
}) {
  const queryClient = useQueryClient()
  const [fieldName, setFieldName] = useState<CorrectionField>("total")
  const [value, setValue] = useState("")
  const [message, setMessage] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const fields: [CorrectionField, string | null][] = CORRECTION_FIELDS.map(
    (name) => [name, invoice[name]]
  )

  async function save() {
    setPending(true)
    setMessage(null)
    try {
      await correctInvoice(documentId, invoice, fieldName, value)
      setValue("")
      await queryClient.invalidateQueries({
        queryKey: ["invoices", documentId],
      })
      await queryClient.invalidateQueries({
        queryKey: ["document", documentId],
      })
    } catch (error) {
      setMessage(
        error instanceof ApiError ? error.message : "Correction failed."
      )
    } finally {
      setPending(false)
    }
  }

  async function decide(decision: "accept" | "reject") {
    setPending(true)
    setMessage(null)
    try {
      await reviewInvoice(documentId, invoice, decision)
      await queryClient.invalidateQueries({
        queryKey: ["invoices", documentId],
      })
      await queryClient.invalidateQueries({
        queryKey: ["document", documentId],
      })
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "Review failed.")
    } finally {
      setPending(false)
    }
  }

  if (invoice.document_type === "non_invoice") {
    return (
      <article className="rounded-xl border border-border bg-card p-4">
        <h3 className="text-sm font-semibold text-foreground">
          Not an invoice
        </h3>
        <p className="mt-2 text-sm text-muted-foreground">
          This document was classified as a non-invoice. No invoice fields were
          extracted, and invoice validation was not applied.
        </p>
        {invoice.warnings.map((warning) => (
          <p key={warning} className="mt-2 text-xs text-muted-foreground">
            {warning}
          </p>
        ))}
      </article>
    )
  }

  return (
    <article className="min-w-0 rounded-xl border border-border bg-card p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold text-foreground">
          {invoice.document_type.replaceAll("_", " ")} {invoice.sequence}
        </h3>
        <Badge variant="outline">{invoice.review_state}</Badge>
        <Badge variant="secondary">{invoice.method}</Badge>
        <span className="text-xs text-muted-foreground">
          Version {invoice.version}
        </span>
      </div>
      <dl className="grid gap-2 sm:grid-cols-2">
        {fields.map(([name, fieldValue]) => (
          <div key={name}>
            <dt className="text-xs text-muted-foreground">{labels[name]}</dt>
            <dd className="metric text-sm text-foreground">
              {displayValue(name, fieldValue, invoice.currency)}
              {name === "invoice_date" && invoice.invoice_date_raw
                ? ` (source ${invoice.invoice_date_raw})`
                : ""}
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-xs text-muted-foreground">
        Line items: {invoice.line_items_state}
      </p>
      {invoice.line_items.length > 0 ? (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-border text-muted-foreground">
                <th className="px-2 py-1">Description</th>
                <th className="px-2 py-1">Qty</th>
                <th className="px-2 py-1">Price</th>
                <th className="px-2 py-1">Amount</th>
              </tr>
            </thead>
            <tbody>
              {invoice.line_items.map((line) => (
                <tr key={line.sequence} className="border-b border-border">
                  <td className="px-2 py-1">
                    {line.description ?? "Not present"}
                  </td>
                  <td className="px-2 py-1">
                    {line.quantity ?? "Not present"}
                  </td>
                  <td className="px-2 py-1">
                    {line.unit_price ?? "Not present"}
                  </td>
                  <td className="px-2 py-1">
                    {line.line_amount ?? "Not present"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {invoice.evidence.length > 0 ? (
        <ul className="mt-3 flex flex-col gap-1 text-xs text-muted-foreground">
          {invoice.evidence.map((item) => (
            <li key={`${item.field_name}-${item.segment_key}`}>
              {item.field_name.replaceAll("_", " ")}: {item.state}
              {item.page_number !== null ? (
                <button
                  type="button"
                  className="ml-2 text-foreground underline"
                  onClick={() => onOpenPage(item.page_number ?? 1)}
                >
                  Page {item.page_number}
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      <FindingGroups findings={findings} />
      {invoice.corrections.length > 0 ? (
        <div className="mt-3">
          <h4 className="text-xs font-semibold text-foreground">
            Correction history
          </h4>
          <ul className="mt-1 flex flex-col gap-1 text-sm">
            {invoice.corrections.map((item, index) => (
              <li key={`${item.field_name}-${index}`}>
                {labels[item.field_name as CorrectionField] ?? item.field_name}:{" "}
                {item.previous_value ?? "Not present"} changed to{" "}
                {item.new_value ?? "Not present"}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {invoice.warnings.map((warning) => (
        <p key={warning} className="mt-2 text-xs text-muted-foreground">
          {warning}
        </p>
      ))}
      {message ? (
        <p role="alert" className="mt-3 text-sm text-destructive">
          {message}
        </p>
      ) : null}
      <form
        className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-end"
        onSubmit={(event) => {
          event.preventDefault()
          void save()
        }}
      >
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          Field
          <select
            className="rounded-md border border-border bg-card px-2 py-2 text-sm text-foreground"
            value={fieldName}
            onChange={(event) =>
              setFieldName(event.target.value as CorrectionField)
            }
          >
            {CORRECTION_FIELDS.map((name) => (
              <option key={name} value={name}>
                {labels[name]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-1 flex-col gap-1 text-xs text-muted-foreground">
          Corrected value
          <input
            className="rounded-md border border-border px-2 py-2 text-sm text-foreground"
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
        </label>
        <Button type="submit" disabled={pending}>
          Save correction
        </Button>
      </form>
      <div className="mt-3 flex gap-2">
        <Button
          type="button"
          disabled={pending}
          onClick={() => void decide("accept")}
        >
          Accept
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={pending}
          onClick={() => void decide("reject")}
        >
          Reject
        </Button>
      </div>
    </article>
  )
}

function FindingGroups({ findings }: { findings: ValidationFinding[] }) {
  const groups = new Map<string, ValidationFinding[]>()
  for (const item of findings) {
    const current = groups.get(item.rule_id) ?? []
    current.push(item)
    groups.set(item.rule_id, current)
  }
  if (groups.size === 0) {
    return null
  }
  return (
    <div className="mt-3 flex flex-col gap-3">
      {[...groups.entries()].map(([ruleId, items]) => (
        <section key={ruleId}>
          <h4 className="text-xs font-semibold text-foreground">
            {ruleId} · {items.length} finding{items.length === 1 ? "" : "s"}
          </h4>
          <ul className="mt-1 flex flex-col gap-1">
            {items.map((item, index) => (
              <li
                key={`${ruleId}-${item.field_name ?? "document"}-${index}`}
                className={
                  item.severity === "error"
                    ? "text-sm text-destructive"
                    : "text-sm text-muted-foreground"
                }
              >
                {item.message}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}
