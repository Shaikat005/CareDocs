import { useQuery, useQueryClient } from "@tanstack/react-query"
import { FileText, RefreshCw } from "lucide-react"

import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { EmptyState } from "@/components/states/EmptyState.tsx"
import { ErrorState } from "@/components/states/ErrorState.tsx"
import { LoadingState } from "@/components/states/LoadingState.tsx"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert.tsx"
import { Badge } from "@/components/ui/badge.tsx"
import { Button } from "@/components/ui/button.tsx"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card.tsx"
import { useAuth } from "@/lib/auth.tsx"
import { ApiError } from "@/services/api.ts"
import { fetchDocumentStats } from "@/services/documents.ts"
import {
  fetchLiveness,
  fetchReadiness,
  fetchSystemInfo,
} from "@/services/system.ts"
import type { DocumentStats } from "@/types/documents.ts"

const planned = [
  ["Recorded walkthrough", "A narrated demonstration is not included"],
]

export function OverviewPage() {
  const { user } = useAuth()
  const liveness = useQuery({
    queryKey: ["health", "live"],
    queryFn: fetchLiveness,
  })
  const readiness = useQuery({
    queryKey: ["health", "ready"],
    queryFn: fetchReadiness,
  })
  const system = useQuery({
    queryKey: ["system", "info"],
    queryFn: fetchSystemInfo,
  })
  const stats = useQuery({
    queryKey: ["documents", "stats"],
    queryFn: fetchDocumentStats,
    enabled: user !== null,
  })

  const pending = liveness.isPending || readiness.isPending || system.isPending
  const networkFailure = [liveness.error, readiness.error, system.error].find(
    (error) => error instanceof ApiError && error.code === "network_error"
  )
  const timedOut = [liveness.error, readiness.error, system.error].find(
    (error) => error instanceof ApiError && error.code === "timeout"
  )

  const queryClient = useQueryClient()

  function refresh() {
    void queryClient.invalidateQueries()
  }

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-8">
      <PageHeader
        title="System status"
        description="Live application health. Document counts come from your account after you sign in. Parsed is not the same as completed invoice extraction."
        actions={
          <Button type="button" variant="outline" onClick={refresh}>
            <RefreshCw aria-hidden="true" />
            Refresh
          </Button>
        }
      />

      {pending ? <LoadingState /> : null}

      {!pending && (networkFailure || timedOut) ? (
        <ErrorState
          title="The API is unavailable"
          description={
            networkFailure
              ? "CareDocs API is unreachable."
              : "The request timed out before the API responded."
          }
          onRetry={refresh}
        />
      ) : null}

      {!pending && !networkFailure && !timedOut ? (
        <section
          className="grid gap-4 lg:grid-cols-3"
          aria-label="Service health"
        >
          <Card>
            <CardHeader>
              <CardDescription>Application</CardDescription>
              <CardTitle>{system.data?.name ?? "CareDocs"}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">
                {system.data?.tagline ?? "Extract. Validate. Reconcile."}
              </p>
              <div className="flex flex-wrap gap-2">
                <Badge variant="secondary">
                  Version {system.data?.version ?? "unknown"}
                </Badge>
                <Badge variant="outline">
                  {system.data?.environment ?? "unknown"}
                </Badge>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardDescription>Process</CardDescription>
              <CardTitle>
                {liveness.data?.status === "live" ? "Live" : "No response"}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm leading-6 text-muted-foreground">
                {liveness.data
                  ? `${liveness.data.service} accepted a liveness check.`
                  : messageFrom(liveness.error)}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardDescription>Dependencies</CardDescription>
              <CardTitle>
                {readiness.data?.status === "ready" ? "Ready" : "Not ready"}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {readiness.data ? (
                <DependencyList checks={readiness.data.checks} />
              ) : (
                <p className="text-sm text-muted-foreground">
                  {messageFrom(readiness.error)}
                </p>
              )}
            </CardContent>
          </Card>
        </section>
      ) : null}

      {readiness.data?.status === "not_ready" ? (
        <Alert role="status">
          <AlertTitle>A required service is unavailable</AlertTitle>
          <AlertDescription>
            Readiness stays unavailable until PostgreSQL and Redis both respond.
            Parsing waits until PostgreSQL and Redis both respond.
          </AlertDescription>
        </Alert>
      ) : null}

      <section
        className="flex flex-col gap-3"
        aria-labelledby="documents-heading"
      >
        <h2
          id="documents-heading"
          className="text-sm font-semibold text-foreground"
        >
          Documents
        </h2>
        {user === null ? (
          <EmptyState
            title="Sign in to see your documents"
            description="Document counts come from your account. Parsed means the file was read. It does not mean invoice extraction is finished."
            icon={<FileText className="size-5" aria-hidden="true" />}
          />
        ) : null}
        {user !== null && stats.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading document statistics
          </p>
        ) : null}
        {user !== null && stats.isError ? (
          <ErrorState
            title="Document statistics are unavailable"
            description={messageFrom(stats.error)}
            onRetry={() => {
              void stats.refetch()
            }}
          />
        ) : null}
        {stats.data ? <DocumentStatistics stats={stats.data} /> : null}
      </section>

      <section
        className="flex flex-col gap-3"
        aria-labelledby="planned-heading"
      >
        <h2
          id="planned-heading"
          className="text-sm font-semibold text-foreground"
        >
          Planned for later releases
        </h2>
        <ul className="divide-y divide-border rounded-xl border border-border bg-card">
          {planned.map(([name, detail]) => (
            <li
              key={name}
              className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
            >
              <div>
                <p className="text-sm font-medium text-foreground">{name}</p>
                <p className="text-sm text-muted-foreground">{detail}</p>
              </div>
              <Badge variant="outline">Unavailable</Badge>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

function DocumentStatistics({ stats }: { stats: DocumentStats }) {
  const counts = [
    ["Total", stats.total],
    ["Queued", stats.queued],
    ["Processing", stats.processing],
    ["Parsed", stats.parsed],
    ["Warnings", stats.with_warnings],
    ["Failed", stats.failed],
  ] as const
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {counts.map(([label, value]) => (
          <Card key={label}>
            <CardHeader>
              <CardDescription>{label}</CardDescription>
              <CardTitle className="metric text-2xl">{value}</CardTitle>
            </CardHeader>
          </Card>
        ))}
      </div>
      {stats.recent.length === 0 ? (
        <EmptyState
          title="No documents yet"
          description="Upload a PDF, image, spreadsheet, or CSV. Parsed means the file was read. Extraction and validation continue after that."
          icon={<FileText className="size-5" aria-hidden="true" />}
        />
      ) : (
        <ul className="divide-y divide-border rounded-xl border border-border bg-card">
          {stats.recent.map((document) => (
            <li
              key={document.id}
              className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
            >
              <div>
                <p className="text-sm font-medium text-foreground">
                  {document.filename}
                </p>
                <p className="text-sm text-muted-foreground">
                  {document.file_format} · {document.status}
                </p>
              </div>
              <Badge variant="outline">{document.progress}%</Badge>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function DependencyList({
  checks,
}: {
  checks: Record<
    string,
    { status: "up" | "down"; latency_ms: number; detail?: string }
  >
}) {
  return (
    <ul className="flex flex-col gap-2">
      {Object.entries(checks).map(([name, check]) => (
        <li
          key={name}
          className="flex items-center justify-between gap-3 text-sm"
        >
          <span className="text-foreground">{dependencyLabel(name)}</span>
          <span className="text-muted-foreground">
            {check.status === "up" ? "Up" : "Down"}
            <span className="sr-only">,</span> {check.latency_ms.toFixed(0)} ms
          </span>
        </li>
      ))}
    </ul>
  )
}

function dependencyLabel(name: string): string {
  if (name === "postgresql") {
    return "PostgreSQL"
  }
  if (name === "redis") {
    return "Redis"
  }
  return name
}

function messageFrom(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message
  }
  return "The status check did not return a result."
}
