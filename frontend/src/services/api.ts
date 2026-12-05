export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null

  constructor(
    message: string,
    status: number,
    code: string,
    requestId: string | null
  ) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.code = code
    this.requestId = requestId
  }
}

type ErrorPayload = {
  error?: {
    code?: string
    message?: string
    request_id?: string | null
  }
}

const configuredBase = import.meta.env.VITE_API_BASE_URL
const API_BASE =
  typeof configuredBase === "string" ? configuredBase.replace(/\/$/, "") : ""

const REQUEST_TIMEOUT_MS = 15000

let csrfToken: string | null = null

export function setCsrfToken(token: string | null) {
  csrfToken = token
}

export function getCsrfToken() {
  return csrfToken
}

export async function getJson<T>(
  path: string,
  acceptedStatuses: readonly number[] = [200]
): Promise<{ status: number; data: T }> {
  return requestJson<T>(path, { method: "GET" }, acceptedStatuses)
}

export async function sendJson<T>(
  path: string,
  method: "POST" | "PUT" | "PATCH" | "DELETE",
  body?: unknown,
  acceptedStatuses: readonly number[] = [200]
): Promise<{ status: number; data: T }> {
  return requestJson<T>(
    path,
    {
      method,
      body: body === undefined ? undefined : JSON.stringify(body),
      headers: { "Content-Type": "application/json" },
    },
    acceptedStatuses
  )
}

async function requestJson<T>(
  path: string,
  init: RequestInit,
  acceptedStatuses: readonly number[]
): Promise<{ status: number; data: T }> {
  const controller = new AbortController()
  const timeout = window.setTimeout(
    () => controller.abort(),
    REQUEST_TIMEOUT_MS
  )
  try {
    const headers = new Headers(init.headers)
    headers.set("Accept", "application/json")
    if (init.method && init.method !== "GET" && csrfToken) {
      headers.set("X-CSRF-Token", csrfToken)
    }
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      credentials: "include",
      headers,
      signal: controller.signal,
    })
    const payload: unknown = await readBody(response)
    if (!acceptedStatuses.includes(response.status)) {
      const error = isErrorPayload(payload) ? payload.error : undefined
      throw new ApiError(
        error?.message ?? `Request failed with status ${response.status}`,
        response.status,
        error?.code ?? "http_error",
        error?.request_id ?? response.headers.get("X-Request-ID")
      )
    }
    return { status: response.status, data: payload as T }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The request timed out.", 0, "timeout", null)
    }
    throw new ApiError("CareDocs API is unreachable.", 0, "network_error", null)
  } finally {
    window.clearTimeout(timeout)
  }
}

async function readBody(response: Response): Promise<unknown> {
  const text = await response.text()
  if (!text) {
    return null
  }
  try {
    return JSON.parse(text) as unknown
  } catch {
    return null
  }
}

function isErrorPayload(value: unknown): value is ErrorPayload {
  return typeof value === "object" && value !== null && "error" in value
}
