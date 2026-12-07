export type InvoiceLine = {
  sequence: number
  description: string | null
  item_identifier: string | null
  quantity: string | null
  unit_price: string | null
  discount: string | null
  tax: string | null
  line_amount: string | null
  source_sheet: string | null
  source_row: number | null
  source_cell: string | null
}

export type FieldEvidence = {
  field_name: string
  state: string
  segment_key: string | null
  page_number: number | null
  sheet_name: string | null
  row_number: number | null
  cell_address: string | null
  source_text: string | null
}

export type ValidationFinding = {
  rule_id: string
  severity: string
  message: string
  field_name: string | null
  invoice_id: string | null
}

export type InvoiceRecord = {
  id: string
  sequence: number
  version: number
  document_type: string
  invoice_number: string | null
  invoice_date: string | null
  invoice_date_raw: string | null
  supplier_name: string | null
  customer_name: string | null
  subtotal: string | null
  tax: string | null
  total: string | null
  currency: string | null
  method: string
  line_items_state: string
  review_state: string
  warnings: string[]
  line_items: InvoiceLine[]
  evidence: FieldEvidence[]
  corrections: {
    field_name: string
    previous_value: string | null
    new_value: string | null
  }[]
}

export type InvoiceList = {
  invoices: InvoiceRecord[]
  findings: ValidationFinding[]
}

export const CORRECTION_FIELDS = [
  "invoice_number",
  "invoice_date",
  "supplier_name",
  "customer_name",
  "currency",
  "subtotal",
  "tax",
  "total",
] as const

export type CorrectionField = (typeof CORRECTION_FIELDS)[number]
