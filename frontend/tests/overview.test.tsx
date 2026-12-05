import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { MemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { AppRoutes } from "@/App.tsx"

function renderApp() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <MemoryRouter>{children}</MemoryRouter>
      </QueryClientProvider>
    )
  }
  return render(<AppRoutes />, { wrapper: Wrapper })
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("application shell", () => {
  it("renders the CareDocs brand and only the implemented navigation", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) =>
        Promise.resolve(responseFor(String(input)))
      )
    )
    renderApp()

    expect(screen.getAllByText("CareDocs").length).toBeGreaterThan(0)
    expect(
      screen.getAllByText("Extract. Validate. Reconcile.").length
    ).toBeGreaterThan(0)
    expect(screen.getByRole("link", { name: "Overview" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Upload" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Documents" })).toBeInTheDocument()
    expect(
      screen.queryByRole("link", { name: "Review Center" })
    ).not.toBeInTheDocument()
    expect(await screen.findByText("PostgreSQL")).toBeInTheDocument()
    expect(screen.getByText("Ready")).toBeInTheDocument()
  })

  it("shows account document counts after sign-in", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) =>
        Promise.resolve(signedInResponse(String(input)))
      )
    )
    renderApp()
    expect(await screen.findByText("Parsed")).toBeInTheDocument()
    expect(screen.getByText("12")).toBeInTheDocument()
    expect(screen.getByText("invoice.pdf")).toBeInTheDocument()
  })

  it("shows a loading state before the API responds", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => undefined))
    )
    renderApp()
    expect(screen.getByText("Loading system status")).toBeInTheDocument()
  })

  it("shows an error state when the API cannot be reached", async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(() => Promise.reject(new Error("offline")))
    vi.stubGlobal("fetch", fetchMock)
    renderApp()

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "CareDocs API is unreachable."
    )
    await user.click(screen.getByRole("button", { name: "Try again" }))
    await waitFor(() => {
      expect(fetchMock.mock.calls.length).toBeGreaterThan(3)
    })
  })
})

function signedInResponse(url: string) {
  if (url.includes("/auth/me")) {
    return jsonResponse({
      user: { id: "user-1", email: "owner@example.com" },
      csrf_token: "csrf-token",
    })
  }
  if (url.includes("/documents/stats")) {
    return jsonResponse({
      total: 12,
      queued: 1,
      processing: 2,
      parsed: 7,
      needs_review: 1,
      failed: 1,
      with_warnings: 3,
      recent: [
        {
          id: "doc-1",
          filename: "invoice.pdf",
          file_format: "pdf",
          content_type: "application/pdf",
          byte_size: 100,
          sha256: "abc",
          status: "PARSED",
          progress: 100,
          page_count: 1,
          sheet_count: null,
          row_count: null,
          warning_count: 0,
          error_code: null,
          error_detail: null,
          duplicate_of_id: null,
          processor_version: "parse-1.0",
          created_at: "2026-12-05T00:00:00Z",
          parsed_at: "2026-12-05T00:00:01Z",
          duration_seconds: 1,
        },
      ],
    })
  }
  return responseFor(url)
}

function responseFor(url: string) {
  if (url.includes("/auth/me")) {
    return jsonResponse(
      { error: { code: "unauthorized", message: "Sign in to continue." } },
      401
    )
  }
  if (url.includes("/health/live")) {
    return jsonResponse({ status: "live", service: "CareDocs" })
  }
  if (url.includes("/health/ready")) {
    return jsonResponse({
      status: "ready",
      checks: {
        postgresql: { status: "up", latency_ms: 4 },
        redis: { status: "up", latency_ms: 1 },
      },
    })
  }
  return jsonResponse({
    name: "CareDocs",
    version: "0.1.0",
    environment: "test",
    title: "CareDocs: AI-Powered Document Intelligence System",
    tagline: "Extract. Validate. Reconcile.",
  })
}
