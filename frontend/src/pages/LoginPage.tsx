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
  const [mode, setMode] = useState<"sign-in" | "register">("sign-in")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const from =
    (location.state as { from?: string } | null)?.from &&
    (location.state as { from?: string }).from !== "/login"
      ? (location.state as { from: string }).from
      : "/documents"
  const registering = mode === "register"

  if (auth.user) {
    return <Navigate to={from} replace />
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    if (registering && password !== confirmPassword) {
      setError("The passwords do not match.")
      return
    }
    setPending(true)
    try {
      if (registering) {
        await auth.register(email, password)
      } else {
        await auth.login(email, password)
      }
      await navigate(from)
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : registering
            ? "CareDocs could not create the account."
            : "CareDocs could not sign you in."
      )
    } finally {
      setPending(false)
    }
  }

  function switchMode() {
    setMode(registering ? "sign-in" : "register")
    setError(null)
    setConfirmPassword("")
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4">
      <form
        onSubmit={(event) => void onSubmit(event)}
        className="w-full max-w-md rounded-xl border border-border bg-card p-6 shadow-sm"
      >
        <div className="mb-6 flex items-center gap-3">
          <BrandMark className="size-9 text-foreground" />
          <div>
            <h1 className="text-lg font-semibold text-foreground">
              {registering
                ? "Create a CareDocs account"
                : "Sign in to CareDocs"}
            </h1>
            <p className="text-sm text-muted-foreground">
              Extract. Validate. Reconcile.
            </p>
          </div>
        </div>
        <label
          className="mb-3 block text-sm font-medium text-foreground"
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
            className="mt-1 h-10 w-full rounded-md border border-input bg-card px-3 text-sm"
          />
        </label>
        <label
          className="mb-4 block text-sm font-medium text-foreground"
          htmlFor="password"
        >
          Password
          <input
            id="password"
            type="password"
            autoComplete={registering ? "new-password" : "current-password"}
            required
            minLength={8}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="mt-1 h-10 w-full rounded-md border border-input bg-card px-3 text-sm"
          />
        </label>
        {registering ? (
          <label
            className="mb-4 block text-sm font-medium text-foreground"
            htmlFor="confirm-password"
          >
            Confirm password
            <input
              id="confirm-password"
              type="password"
              autoComplete="new-password"
              required
              minLength={8}
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
              className="mt-1 h-10 w-full rounded-md border border-input bg-card px-3 text-sm"
            />
          </label>
        ) : null}
        {error ? (
          <p role="alert" className="mb-4 text-sm text-destructive">
            {error}
          </p>
        ) : null}
        <Button type="submit" className="w-full" disabled={pending}>
          {pending
            ? registering
              ? "Creating account"
              : "Signing in"
            : registering
              ? "Create account"
              : "Sign in"}
        </Button>
        <Button
          type="button"
          variant="link"
          className="mt-3 w-full"
          onClick={switchMode}
        >
          {registering
            ? "Already have an account? Sign in"
            : "Create an account"}
        </Button>
      </form>
    </main>
  )
}
