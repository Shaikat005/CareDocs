import { Skeleton } from "@/components/ui/skeleton.tsx"

export function LoadingState() {
  return (
    <div role="status" aria-live="polite" className="grid gap-4 lg:grid-cols-3">
      <span className="sr-only">Loading system status</span>
      {Array.from({ length: 3 }, (_, index) => (
        <Skeleton key={index} className="h-36 w-full" />
      ))}
    </div>
  )
}
