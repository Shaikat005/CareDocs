import { getJson, sendJson } from "@/services/api.ts"
import type {
  CorrectionField,
  InvoiceList,
  InvoiceRecord,
} from "@/types/invoices.ts"

export async function fetchInvoices(documentId: string) {
  const response = await getJson<InvoiceList>(
    `/api/v1/documents/${documentId}/invoices`
  )
  return response.data
}

export async function correctInvoice(
  documentId: string,
  invoice: InvoiceRecord,
  fieldName: CorrectionField,
  value: string
) {
  const response = await sendJson<{ version: number }>(
    `/api/v1/documents/${documentId}/invoices/${invoice.id}/corrections`,
    "POST",
    {
      version: invoice.version,
      field_name: fieldName,
      value: value.trim() === "" ? null : value,
    }
  )
  return response.data
}

export async function reviewInvoice(
  documentId: string,
  invoice: InvoiceRecord,
  decision: "accept" | "reject"
) {
  const response = await sendJson<{
    review_state: string
    document_status: string
    version: number
  }>(`/api/v1/documents/${documentId}/invoices/${invoice.id}/review`, "POST", {
    version: invoice.version,
    decision,
  })
  return response.data
}
