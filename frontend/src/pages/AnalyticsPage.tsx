import { useQuery } from "@tanstack/react-query"

import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { ErrorState } from "@/components/states/ErrorState.tsx"
import { LoadingState } from "@/components/states/LoadingState.tsx"
import { ApiError } from "@/services/api.ts"
import { fetchDocumentStats } from "@/services/documents.ts"

export function AnalyticsPage() {
  const stats = useQuery({
    queryKey: ["document-stats"],
    queryFn: fetchDocumentStats,
  })
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        title="Analytics"
        description="Counts from stored documents. These are operational totals, not labeled extraction accuracy."
      />
      {stats.isPending ? <LoadingState /> : null}
      {stats.isError ? (
        <ErrorState
          title="Analytics unavailable"
          description={
            stats.error instanceof ApiError
              ? stats.error.message
              : "The counts could not be loaded."
          }
          onRetry={() => void stats.refetch()}
        />
      ) : null}
      {stats.data ? (
        <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Stat label="Uploaded" value={stats.data.total} />
          <Stat label="Queued" value={stats.data.queued} />
          <Stat label="Parsing" value={stats.data.processing} />
          <Stat label="Parsed" value={stats.data.parsed} />
          <Stat label="Needs review" value={stats.data.needs_review} />
          <Stat label="Quota deferred" value={stats.data.deferred ?? 0} />
          <Stat label="Failed" value={stats.data.failed} />
          <Stat label="With warnings" value={stats.data.with_warnings} />
        </dl>
      ) : null}
    </div>
  )
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-border bg-card px-4 py-3">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="metric mt-1 text-2xl font-semibold text-foreground">
        {value}
      </dd>
    </div>
  )
}
