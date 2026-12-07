import { AlertCircle } from "lucide-react"

import { Button } from "@/components/ui/button.tsx"

type ErrorStateProps = {
  title: string
  description: string
  onRetry?: () => void
}

export function ErrorState({ title, description, onRetry }: ErrorStateProps) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-4 rounded-xl border border-destructive/30 bg-card px-5 py-6"
    >
      <div className="flex items-start gap-3">
        <AlertCircle
          className="mt-0.5 size-5 text-destructive"
          aria-hidden="true"
        />
        <div>
          <h2 className="text-sm font-semibold text-foreground">{title}</h2>
          <p className="mt-1 text-sm leading-6 text-muted-foreground">
            {description}
          </p>
        </div>
      </div>
      {onRetry ? (
        <div>
          <Button type="button" variant="outline" onClick={onRetry}>
            Try again
          </Button>
        </div>
      ) : null}
    </div>
  )
}
