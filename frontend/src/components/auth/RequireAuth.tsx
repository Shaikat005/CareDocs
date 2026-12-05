import { Navigate, Outlet, useLocation } from "react-router"

import { LoadingState } from "@/components/states/LoadingState.tsx"
import { useAuth } from "@/lib/auth.tsx"

export function RequireAuth() {
  const auth = useAuth()
  const location = useLocation()
  if (auth.loading) {
    return <LoadingState />
  }
  if (!auth.user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <Outlet />
}
