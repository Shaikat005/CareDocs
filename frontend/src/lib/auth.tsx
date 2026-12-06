import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createContext, useContext, useMemo, type ReactNode } from "react"

import { ApiError, getJson, sendJson, setCsrfToken } from "@/services/api.ts"
import type { SessionUser } from "@/types/documents.ts"

type SessionPayload = {
  user: SessionUser
  csrf_token: string
}

type AuthState = {
  user: SessionUser | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const session = useQuery({
    queryKey: ["auth", "me"],
    queryFn: loadSession,
    retry: false,
  })

  const value = useMemo<AuthState>(
    () => ({
      user: session.data ?? null,
      loading: session.isPending,
      async login(email: string, password: string) {
        const response = await sendJson<SessionPayload>(
          "/api/v1/auth/login",
          "POST",
          {
            email,
            password,
          }
        )
        setCsrfToken(response.data.csrf_token)
        queryClient.setQueryData(["auth", "me"], response.data.user)
      },
      async register(email: string, password: string) {
        const response = await sendJson<SessionPayload>(
          "/api/v1/auth/register",
          "POST",
          { email, password },
          [201]
        )
        setCsrfToken(response.data.csrf_token)
        queryClient.setQueryData(["auth", "me"], response.data.user)
      },
      async logout() {
        await sendJson<null>(
          "/api/v1/auth/logout",
          "POST",
          undefined,
          [204, 200]
        )
        setCsrfToken(null)
        queryClient.setQueryData(["auth", "me"], null)
      },
    }),
    [queryClient, session.data, session.isPending]
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) {
    throw new Error("AuthProvider is missing")
  }
  return value
}

async function loadSession(): Promise<SessionUser | null> {
  try {
    const response = await getJson<SessionPayload>(
      "/api/v1/auth/me",
      [200, 401]
    )
    if (response.status === 401) {
      setCsrfToken(null)
      return null
    }
    setCsrfToken(response.data.csrf_token)
    return response.data.user
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      setCsrfToken(null)
      return null
    }
    throw error
  }
}
