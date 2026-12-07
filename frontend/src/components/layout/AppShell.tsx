import { useEffect, useId, useRef, useState } from "react"
import { Menu, PanelLeft, Search, X } from "lucide-react"
import { Link, Outlet, useLocation } from "react-router"

import { BrandMark } from "@/components/brand/BrandMark.tsx"
import { SidebarNav } from "@/components/layout/SidebarNav.tsx"
import { ThemeToggle } from "@/components/layout/ThemeToggle.tsx"
import { Button } from "@/components/ui/button.tsx"
import { useAuth } from "@/lib/auth.tsx"
import { cn } from "@/lib/utils.ts"

const SIDEBAR_KEY = "caredocs-sidebar"

const titles: Record<string, string> = {
  "/": "Overview",
  "/upload": "Upload",
  "/review": "Review",
  "/reconciliation": "Reconciliation",
  "/search": "Search",
  "/analytics": "Analytics",
  "/documents": "Documents",
  "/login": "Sign in",
}

export function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem(SIDEBAR_KEY) === "collapsed"
  )
  const closeRef = useRef<HTMLButtonElement>(null)
  const titleId = useId()
  const location = useLocation()
  const pageTitle = location.pathname.startsWith("/documents/")
    ? "Document"
    : (titles[location.pathname] ?? "CareDocs")

  useEffect(() => {
    localStorage.setItem(SIDEBAR_KEY, collapsed ? "collapsed" : "expanded")
  }, [collapsed])

  useEffect(() => {
    if (!menuOpen) {
      return
    }
    closeRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [menuOpen])

  return (
    <div className="min-h-screen bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <div
        className={cn(
          "md:grid",
          collapsed
            ? "md:grid-cols-[4.5rem_minmax(0,1fr)]"
            : "md:grid-cols-[15rem_minmax(0,1fr)]"
        )}
      >
        <aside className="hidden min-h-screen flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground md:flex">
          <BrandBlock collapsed={collapsed} />
          <div className="px-3 py-4">
            <SidebarNav collapsed={collapsed} />
          </div>
          <p
            className={cn(
              "mt-auto px-5 py-4 text-xs text-sidebar-foreground/60",
              collapsed && "sr-only"
            )}
          >
            Extract. Validate. Reconcile.
          </p>
        </aside>
        <div className="min-w-0">
          <header className="flex items-center gap-3 border-b border-border bg-card px-4 py-3 md:px-8">
            <Button
              type="button"
              variant="outline"
              size="icon"
              className="md:hidden"
              aria-expanded={menuOpen}
              aria-controls="mobile-navigation"
              onClick={() => setMenuOpen(true)}
            >
              <Menu aria-hidden="true" />
              <span className="sr-only">Open navigation</span>
            </Button>
            <Button
              type="button"
              variant="outline"
              size="icon"
              className="hidden md:inline-flex"
              aria-pressed={collapsed}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={() => setCollapsed((current) => !current)}
            >
              <PanelLeft aria-hidden="true" />
            </Button>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-foreground">
                {pageTitle}
              </p>
              <p className="truncate text-xs text-muted-foreground">
                Extract. Validate. Reconcile.
              </p>
            </div>
            <Link
              to="/search"
              className="hidden items-center gap-2 rounded-md border border-border px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground sm:inline-flex"
            >
              <Search className="size-4" aria-hidden="true" />
              Search
            </Link>
            <ThemeToggle />
            <AccountMenu />
          </header>
          <main id="main-content" className="px-4 py-6 md:px-8 md:py-8">
            <Outlet />
          </main>
        </div>
      </div>
      {menuOpen ? (
        <div className="fixed inset-0 z-40 md:hidden">
          <button
            type="button"
            className="absolute inset-0 bg-foreground/40"
            aria-label="Close navigation"
            onClick={() => setMenuOpen(false)}
          />
          <div
            id="mobile-navigation"
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            className="relative flex h-full w-72 max-w-[80vw] flex-col bg-sidebar text-sidebar-foreground"
          >
            <div className="flex items-start justify-between gap-3 px-4 py-4">
              <BrandBlock titleId={titleId} />
              <Button
                ref={closeRef}
                type="button"
                variant="ghost"
                size="icon"
                className="text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-foreground"
                onClick={() => setMenuOpen(false)}
              >
                <X aria-hidden="true" />
                <span className="sr-only">Close navigation</span>
              </Button>
            </div>
            <div className="px-3">
              <SidebarNav onNavigate={() => setMenuOpen(false)} />
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}

function AccountMenu() {
  const auth = useAuth()
  if (auth.loading) {
    return null
  }
  if (!auth.user) {
    return (
      <Link className="text-sm font-medium text-foreground" to="/login">
        Sign in
      </Link>
    )
  }
  return (
    <div className="flex items-center gap-3">
      <span className="hidden max-w-40 truncate text-sm text-muted-foreground sm:inline">
        {auth.user.email}
      </span>
      <Button
        type="button"
        variant="outline"
        onClick={() => void auth.logout()}
      >
        Sign out
      </Button>
    </div>
  )
}

function BrandBlock({
  titleId,
  collapsed = false,
}: {
  titleId?: string
  collapsed?: boolean
}) {
  return (
    <div
      className={cn(
        "flex items-center gap-3 px-5 py-5",
        collapsed && "justify-center px-2"
      )}
    >
      <BrandMark className="size-8 shrink-0 text-sidebar-foreground" />
      <div className={collapsed ? "sr-only" : undefined}>
        <p id={titleId} className="text-base font-semibold tracking-tight">
          CareDocs
        </p>
        <p className="text-xs text-sidebar-foreground/70">
          Extract. Validate. Reconcile.
        </p>
      </div>
    </div>
  )
}
