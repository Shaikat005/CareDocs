import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { MemoryRouter } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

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

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  document.documentElement.classList.remove("dark")
  vi.stubGlobal(
    "fetch",
    vi.fn(
      () =>
        new Promise(() => {
          /* Keep the shell visible while the API is pending. */
        })
    )
  )
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: query.includes("prefers-color-scheme: dark")
        ? false
        : query.includes("prefers-reduced-motion")
          ? false
          : false,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }))
  )
})

describe("theme and welcome", () => {
  it("persists the selected theme", async () => {
    sessionStorage.setItem("caredocs-welcome", "seen")
    const user = userEvent.setup()
    renderApp()
    const toggle = screen.getByRole("button", { name: /switch theme/i })
    await user.click(toggle)
    await user.click(toggle)
    expect(localStorage.getItem("caredocs-theme")).toBe("dark")
    expect(document.documentElement.classList.contains("dark")).toBe(true)
  })

  it("shows the welcome once per session", async () => {
    const user = userEvent.setup()
    const view = renderApp()
    expect(
      screen.getByRole("dialog", { name: "CareDocs welcome" })
    ).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Skip introduction" }))
    expect(
      screen.queryByRole("dialog", { name: "CareDocs welcome" })
    ).not.toBeInTheDocument()
    view.unmount()
    renderApp()
    expect(
      screen.queryByRole("dialog", { name: "CareDocs welcome" })
    ).not.toBeInTheDocument()
  })

  it("collapses the sidebar and keeps the navigation labels available", async () => {
    const user = userEvent.setup()
    sessionStorage.setItem("caredocs-welcome", "seen")
    renderApp()
    await user.click(screen.getByRole("button", { name: "Collapse sidebar" }))
    expect(localStorage.getItem("caredocs-sidebar")).toBe("collapsed")
    expect(screen.getByRole("link", { name: "Documents" })).toBeInTheDocument()
  })
})
