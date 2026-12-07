import { useEffect, useState } from "react"

import { BrandMark } from "@/components/brand/BrandMark.tsx"
import { Button } from "@/components/ui/button.tsx"

const STORAGE_KEY = "caredocs-welcome"

export function WelcomeScreen() {
  const [visible, setVisible] = useState(
    () => sessionStorage.getItem(STORAGE_KEY) !== "seen"
  )

  useEffect(() => {
    if (!visible) {
      return
    }
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches
    const timer = window.setTimeout(() => dismiss(), reduced ? 400 : 1600)
    return () => window.clearTimeout(timer)
  }, [visible])

  function dismiss() {
    sessionStorage.setItem(STORAGE_KEY, "seen")
    setVisible(false)
  }

  if (!visible) {
    return null
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#0b1220] px-6 text-white"
      role="dialog"
      aria-modal="true"
      aria-label="CareDocs welcome"
    >
      <div className="welcome-enter flex max-w-lg flex-col items-center text-center">
        <div className="relative mb-6">
          <BrandMark className="size-16 text-white" />
          <span
            aria-hidden="true"
            className="welcome-scan absolute inset-x-0 top-0 h-2 bg-[#2dd4bf]/50"
          />
        </div>
        <p className="text-2xl font-semibold tracking-tight">CareDocs</p>
        <p className="mt-2 text-sm text-white/80">
          AI-Powered Document Intelligence System
        </p>
        <p className="mt-4 text-sm font-medium text-[#2dd4bf]">
          Extract. Validate. Reconcile.
        </p>
        <p className="mt-2 text-sm text-white/70">
          From complex documents to trusted financial insights.
        </p>
        <Button
          type="button"
          variant="outline"
          className="mt-6 border-white/30 bg-transparent text-white hover:bg-white/10 hover:text-white"
          onClick={dismiss}
        >
          Skip introduction
        </Button>
      </div>
    </div>
  )
}
