export type DocumentSummary = {
  id: string
  filename: string
  file_format: string
  content_type: string | null
  byte_size: number
  sha256: string
  status: string
  progress: number
  page_count: number | null
  sheet_count: number | null
  row_count: number | null
  warning_count: number
  error_code: string | null
  error_detail: string | null
  duplicate_of_id: string | null
  processor_version: string | null
  created_at: string
  parsed_at: string | null
  search_index_status?: string
  search_chunks?: number
  search_embeddings?: number
}

export type DocumentStats = {
  total: number
  queued: number
  processing: number
  parsed: number
  needs_review: number
  deferred?: number
  failed: number
  with_warnings: number
  recent: DocumentSummary[]
}

export type UploadFileResult = {
  filename: string
  accepted: boolean
  code: string
  message: string
  document_id: string | null
  status: string | null
  duplicate_of_id: string | null
}

export type Segment = {
  segment_key: string
  sequence: number
  content_type: string
  page_number: number | null
  frame_number: number | null
  sheet_name: string | null
  row_start: number | null
  row_end: number | null
  extraction_method: string
  text: string
  tables: { table_id: string; rows: (string | null)[][] }[]
  source_references: {
    page_number?: number | null
    frame_number?: number | null
    sheet_name?: string | null
    row_number?: number | null
    cell_address?: string | null
    bounding_box?: { coordinate_space: string } | null
  }[]
  ocr_mean_confidence: number | null
  warnings: string[]
  preprocessing: string | null
  failed: boolean
}

export type JobHistory = {
  id: string
  job_type: string
  stage: string
  status: string
  progress: number
  attempt_count: number
  error_code: string | null
  error_detail: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  attempts: {
    attempt_number: number
    status: string
    error_detail: string | null
    started_at: string | null
    finished_at: string | null
  }[]
}

export type SessionUser = {
  id: string
  email: string
}
