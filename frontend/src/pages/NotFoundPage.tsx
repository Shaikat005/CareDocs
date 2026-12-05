import { EmptyState } from "@/components/states/EmptyState.tsx"

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-6xl">
      <EmptyState
        title="This page is not available"
        description="The foundation release only includes the system status overview."
      />
    </div>
  )
}
