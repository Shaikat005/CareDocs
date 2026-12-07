import { getCsrfToken } from "@/services/api.ts"
import { ApiError, getJson, sendJson } from "@/services/api.ts"
import type {
  DocumentStats,
  DocumentSummary,
  JobHistory,
  Segment,
  UploadFileResult,
} from "@/types/documents.ts"

const ACTIVE = new Set([
  "UPLOADED",
  "QUEUED",
  "PROCESSING",
  "EXTRACTING",
  "VALIDATING",
])

export function isActiveStatus(status: string) {
  return ACTIVE.has(status)
}

export async function fetchDocumentStats() {
  const response = await getJson<DocumentStats>("/api/v1/documents/stats")
  return response.data
}

export async function fetchDocuments(status = "") {
  const query = status
    ? `?status=${encodeURIComponent(status)}&limit=50`
    : "?limit=50"
  const response = await getJson<{
    items: DocumentSummary[]
    total: number
  }>(`/api/v1/documents${query}`)
  return response.data
}

export async function fetchDocument(id: string) {
  const response = await getJson<DocumentSummary>(`/api/v1/documents/${id}`)
  return response.data
}

export async function fetchContent(id: string, offset: number) {
  const response = await getJson<{
    items: Segment[]
    total: number
    limit: number
    offset: number
  }>(`/api/v1/documents/${id}/content?limit=10&offset=${offset}`)
  return response.data
}

export async function fetchHistory(id: string) {
  const response = await getJson<{ jobs: JobHistory[] }>(
    `/api/v1/documents/${id}/history`
  )
  return response.data.jobs
}

export async function retryDocument(id: string) {
  const response = await sendJson<{ status: string }>(
    `/api/v1/documents/${id}/retry`,
    "POST"
  )
  return response.data
}

export async function indexDocument(id: string) {
  const response = await sendJson<{
    chunks: number
    embeddings: number
    status: string
    detail: string | null
  }>(`/api/v1/documents/${id}/index`, "POST")
  return response.data
}

export async function fetchPreview(id: string) {
  const response = await fetch(`/api/v1/documents/${id}/file?inline=true`, {
    credentials: "include",
  })
  if (!response.ok) {
    throw new ApiError(
      "The file could not be loaded.",
      response.status,
      "http_error",
      null
    )
  }
  return response.blob()
}

export function uploadFiles(
  files: File[],
  onProgress: (ratio: number) => void
): Promise<UploadFileResult[]> {
  return new Promise((resolve, reject) => {
    const body = new FormData()
    for (const file of files) {
      body.append("files", file)
    }
    const request = new XMLHttpRequest()
    request.open("POST", "/api/v1/documents/upload")
    request.withCredentials = true
    request.timeout = 120000
    const token = getCsrfToken()
    if (token) {
      request.setRequestHeader("X-CSRF-Token", token)
    }
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress(event.loaded / event.total)
      }
    }
    request.onload = () => {
      const payload = parseJson(request.responseText)
      if (request.status < 200 || request.status >= 300) {
        const error = isError(payload) ? payload.error : undefined
        reject(
          new ApiError(
            error?.message ?? "The upload failed.",
            request.status,
            error?.code ?? "http_error",
            error?.request_id ?? null
          )
        )
        return
      }
      const results = isUpload(payload) ? payload.results : []
      resolve(results)
    }
    request.onerror = () =>
      reject(
        new ApiError("CareDocs API is unreachable.", 0, "network_error", null)
      )
    request.ontimeout = () =>
      reject(new ApiError("The upload timed out.", 0, "timeout", null))
    request.send(body)
  })
}

function parseJson(text: string): unknown {
  if (!text) {
    return null
  }
  try {
    return JSON.parse(text) as unknown
  } catch {
    return null
  }
}

function isError(value: unknown): value is {
  error?: { message?: string; code?: string; request_id?: string | null }
} {
  return typeof value === "object" && value !== null && "error" in value
}

function isUpload(value: unknown): value is { results: UploadFileResult[] } {
  return typeof value === "object" && value !== null && "results" in value
}
