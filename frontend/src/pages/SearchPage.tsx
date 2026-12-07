import { useState, type FormEvent } from "react"

import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { Button } from "@/components/ui/button.tsx"
import { ApiError, sendJson } from "@/services/api.ts"

type Hit = {
  document_id: string
  filename: string
  snippet: string
  mode: string
  kind: string
}

export function SearchPage() {
  const [query, setQuery] = useState("")
  const [mode, setMode] = useState("keyword")
  const [hits, setHits] = useState<Hit[]>([])
  const [message, setMessage] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setPending(true)
    setMessage(null)
    try {
      const response = await sendJson<{ hits: Hit[] }>(
        "/api/v1/search",
        "POST",
        {
          query,
          mode,
        }
      )
      setHits(response.data.hits)
      if (response.data.hits.length === 0) {
        setMessage("No matching documents.")
      }
    } catch (error) {
      setHits([])
      setMessage(error instanceof ApiError ? error.message : "Search failed.")
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        title="Search"
        description="Keyword search uses PostgreSQL. Semantic and hybrid search use the local embedding model after extraction indexes the document. A failed index can be retried from the document page."
      />
      <form
        className="flex flex-col gap-3 sm:flex-row"
        onSubmit={(event) => void submit(event)}
      >
        <label className="flex flex-1 flex-col gap-1 text-xs text-muted-foreground">
          Query
          <input
            className="rounded-md border border-border px-3 py-2 text-sm text-foreground"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          Mode
          <select
            className="rounded-md border border-border bg-card px-3 py-2 text-sm text-foreground"
            value={mode}
            onChange={(event) => setMode(event.target.value)}
          >
            <option value="keyword">Keyword</option>
            <option value="semantic">Semantic</option>
            <option value="hybrid">Hybrid</option>
          </select>
        </label>
        <Button type="submit" disabled={pending || query.trim() === ""}>
          Search
        </Button>
      </form>
      {message ? (
        <p className="text-sm text-muted-foreground">{message}</p>
      ) : null}
      <ul className="divide-y divide-border rounded-xl border border-border bg-card">
        {hits.map((hit) => (
          <li key={`${hit.document_id}-${hit.kind}`} className="px-4 py-3">
            <a
              className="text-sm font-medium text-foreground underline"
              href={`/documents/${hit.document_id}`}
            >
              {hit.filename}
            </a>
            <p className="text-xs text-muted-foreground">{hit.mode}</p>
            <p className="mt-1 text-sm text-foreground">{hit.snippet}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}
