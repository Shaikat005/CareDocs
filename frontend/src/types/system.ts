export type Liveness = {
  status: "live"
  service: string
}

export type DependencyCheck = {
  status: "up" | "down"
  latency_ms: number
  detail?: string
}

export type Readiness = {
  status: "ready" | "not_ready"
  checks: Record<string, DependencyCheck>
}

export type SystemInfo = {
  name: string
  version: string
  environment: "development" | "test" | "production"
  title: string
  tagline: string
}
