import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router"

import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { EmptyState } from "@/components/states/EmptyState.tsx"
import { ErrorState } from "@/components/states/ErrorState.tsx"
import { LoadingState } from "@/components/states/LoadingState.tsx"
import { Badge } from "@/components/ui/badge.tsx"
import { ApiError } from "@/services/api.ts"
import { fetchDocuments } from "@/services/documents.ts"

export function ReviewPage() {
  const documents = useQuery({
    queryKey: ["documents", "NEEDS_REVIEW"],
    queryFn: () => fetchDocuments("NEEDS_REVIEW"),
  })
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        title="Review"
        description="Documents with unresolved findings. Accepting a record does not clear a critical validation error."
      />
      {documents.isPending ? <LoadingState /> : null}
      {documents.isError ? (
        <ErrorState
          title="Review queue unavailable"
          description={
            documents.error instanceof ApiError
              ? documents.error.message
              : "The review queue could not be loaded."
          }
          onRetry={() => void documents.refetch()}
        />
      ) : null}
      {documents.data && documents.data.items.length === 0 ? (
        <EmptyState
          title="Nothing is waiting for review"
          description="Documents move here when validation reports an error."
        />
      ) : null}
      <ul className="divide-y divide-border rounded-xl border border-border bg-card">
        {documents.data?.items.map((item) => (
          <li
            key={item.id}
            className="flex items-center justify-between gap-3 px-4 py-3"
          >
            <div>
              <Link
                className="text-sm font-medium text-foreground underline"
                to={`/documents/${item.id}`}
              >
                {item.filename}
              </Link>
              <p className="text-xs text-muted-foreground">
                {item.error_detail ?? "Open the document to correct fields."}
              </p>
            </div>
            <Badge variant="outline">{item.status}</Badge>
          </li>
        ))}
      </ul>
    </div>
  )
}
