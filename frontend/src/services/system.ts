import { getJson } from "@/services/api.ts"
import type { Liveness, Readiness, SystemInfo } from "@/types/system.ts"

export function fetchLiveness(): Promise<Liveness> {
  return getJson<Liveness>("/api/v1/health/live").then((result) => result.data)
}

export function fetchReadiness(): Promise<Readiness> {
  return getJson<Readiness>("/api/v1/health/ready", [200, 503]).then(
    (result) => result.data
  )
}

export function fetchSystemInfo(): Promise<SystemInfo> {
  return getJson<SystemInfo>("/api/v1/system/info").then(
    (result) => result.data
  )
}
