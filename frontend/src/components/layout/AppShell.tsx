import { useEffect, useId, useRef, useState } from "react"
import { Menu, X } from "lucide-react"
import { Outlet } from "react-router"

import { Link } from "react-router"

import { BrandMark } from "@/components/brand/BrandMark.tsx"
import { SidebarNav } from "@/components/layout/SidebarNav.tsx"
import { Button } from "@/components/ui/button.tsx"
import { useAuth } from "@/lib/auth.tsx"

export function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false)
  const closeRef = useRef<HTMLButtonElement>(null)
  const titleId = useId()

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
    <div className="min-h-screen bg-slate-50 text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <div className="md:grid md:grid-cols-[240px_minmax(0,1fr)]">
        <aside className="hidden min-h-screen flex-col bg-navy text-white md:flex">
          <BrandBlock />
          <div className="px-3 py-4">
            <SidebarNav />
          </div>
          <p className="mt-auto px-5 py-4 text-xs text-white/60">
            Document parsing
          </p>
        </aside>
        <div className="min-w-0">
          <header className="flex items-center gap-3 border-b border-border bg-white px-4 py-3 md:px-8">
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
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-navy">
                CareDocs
              </p>
              <p className="truncate text-xs text-muted-foreground">
                Extract. Validate. Reconcile.
              </p>
            </div>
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
            className="absolute inset-0 bg-navy/40"
            aria-label="Close navigation"
            onClick={() => setMenuOpen(false)}
          />
          <div
            id="mobile-navigation"
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            className="relative flex h-full w-72 max-w-[80vw] flex-col bg-navy text-white"
          >
            <div className="flex items-start justify-between gap-3 px-4 py-4">
              <BrandBlock titleId={titleId} />
              <Button
                ref={closeRef}
                type="button"
                variant="ghost"
                size="icon"
                className="text-white hover:bg-white/10 hover:text-white"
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
      <Link className="text-sm font-medium text-navy" to="/login">
        Sign in
      </Link>
    )
  }
  return (
    <div className="flex items-center gap-3">
      <span className="hidden text-sm text-muted-foreground sm:inline">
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

function BrandBlock({ titleId }: { titleId?: string }) {
  return (
    <div className="flex items-center gap-3 px-5 py-5">
      <BrandMark className="size-8 shrink-0 text-white" />
      <div>
        <p id={titleId} className="text-base font-semibold tracking-tight">
          CareDocs
        </p>
        <p className="text-xs text-white/70">Extract. Validate. Reconcile.</p>
      </div>
    </div>
  )
}
