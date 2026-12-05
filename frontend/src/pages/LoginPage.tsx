import { useState, type FormEvent } from "react"
import { Navigate, useLocation, useNavigate } from "react-router"

import { BrandMark } from "@/components/brand/BrandMark.tsx"
import { Button } from "@/components/ui/button.tsx"
import { useAuth } from "@/lib/auth.tsx"
import { ApiError } from "@/services/api.ts"

export function LoginPage() {
  const auth = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const from =
    (location.state as { from?: string } | null)?.from &&
    (location.state as { from?: string }).from !== "/login"
      ? (location.state as { from: string }).from
      : "/documents"

  if (auth.user) {
    return <Navigate to={from} replace />
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setPending(true)
    setError(null)
    try {
      await auth.login(email, password)
      await navigate(from)
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "CareDocs could not sign you in."
      )
    } finally {
      setPending(false)
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <form
        onSubmit={(event) => void onSubmit(event)}
        className="w-full max-w-md rounded-xl border border-border bg-white p-6 shadow-sm"
      >
        <div className="mb-6 flex items-center gap-3">
          <BrandMark className="size-9 text-navy" />
          <div>
            <h1 className="text-lg font-semibold text-navy">
              Sign in to CareDocs
            </h1>
            <p className="text-sm text-muted-foreground">
              Extract. Validate. Reconcile.
            </p>
          </div>
        </div>
        <label
          className="mb-3 block text-sm font-medium text-navy"
          htmlFor="email"
        >
          Email
          <input
            id="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border border-input bg-white px-3 text-sm"
          />
        </label>
        <label
          className="mb-4 block text-sm font-medium text-navy"
          htmlFor="password"
        >
          Password
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            minLength={8}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border border-input bg-white px-3 text-sm"
          />
        </label>
        {error ? (
          <p role="alert" className="mb-4 text-sm text-destructive">
            {error}
          </p>
        ) : null}
        <Button type="submit" className="w-full" disabled={pending}>
          {pending ? "Signing in" : "Sign in"}
        </Button>
      </form>
    </main>
  )
}
