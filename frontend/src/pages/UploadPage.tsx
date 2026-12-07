import { FileUp } from "lucide-react"
import { useState, type DragEvent, type FormEvent } from "react"
import { Link } from "react-router"

import { PageHeader } from "@/components/layout/PageHeader.tsx"
import { ErrorState } from "@/components/states/ErrorState.tsx"
import { Button } from "@/components/ui/button.tsx"
import { ApiError } from "@/services/api.ts"
import { uploadFiles } from "@/services/documents.ts"
import type { UploadFileResult } from "@/types/documents.ts"

const ACCEPT = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv"

export function UploadPage() {
  const [files, setFiles] = useState<File[]>([])
  const [results, setResults] = useState<UploadFileResult[]>([])
  const [progress, setProgress] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)

  function addFiles(list: FileList | null) {
    if (!list) {
      return
    }
    setFiles((current) => [...current, ...Array.from(list)])
  }

  function onDrop(event: DragEvent) {
    event.preventDefault()
    addFiles(event.dataTransfer.files)
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (files.length === 0) {
      return
    }
    setError(null)
    setProgress(0)
    try {
      const uploaded = await uploadFiles(files, setProgress)
      setResults(uploaded)
      setFiles([])
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "The upload failed."
      )
    } finally {
      setProgress(null)
    }
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <PageHeader
        title="Upload"
        description="PDF, JPG, PNG, TIFF, XLSX, XLS, and CSV. Files are parsed in the background. This step does not extract invoice fields."
      />
      <form
        onSubmit={(event) => void onSubmit(event)}
        onDragOver={(event) => {
          event.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          setDragging(false)
          onDrop(event)
        }}
        className={`rounded-xl border border-dashed bg-card p-6 ${dragging ? "border-accent bg-accent/5" : "border-border"}`}
      >
        <p className="text-sm text-foreground">
          Drop files here or choose them from this computer.
        </p>
        <p className="mt-1 text-sm text-muted-foreground">
          Supported formats: PDF, JPG, PNG, TIFF, XLSX, XLS, CSV.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <input
            id="document-files"
            aria-label="Choose documents"
            className="peer sr-only"
            type="file"
            accept={ACCEPT}
            multiple
            onChange={(event) => {
              addFiles(event.target.files)
              event.target.value = ""
            }}
          />
          <Button
            asChild
            className="h-9 cursor-pointer px-4 peer-focus-visible:ring-3 peer-focus-visible:ring-ring/50"
          >
            <label htmlFor="document-files">
              <FileUp aria-hidden="true" />
              Choose files
            </label>
          </Button>
          <p className="text-sm font-medium text-foreground">
            {files.length === 0
              ? "No file chosen"
              : `${files.length} ${files.length === 1 ? "file" : "files"} selected`}
          </p>
        </div>
        {files.length > 0 ? (
          <ul className="mt-4 divide-y divide-border text-sm">
            {files.map((file) => (
              <li
                key={`${file.name}-${file.size}-${file.lastModified}`}
                className="flex justify-between py-2"
              >
                <span className="min-w-0 truncate">{file.name}</span>
                <span className="flex items-center gap-3">
                  <span className="text-muted-foreground">
                    {formatBytes(file.size)}
                  </span>
                  <button
                    type="button"
                    className="text-sm text-foreground underline"
                    onClick={() =>
                      setFiles((current) =>
                        current.filter((item) => item !== file)
                      )
                    }
                  >
                    Remove
                  </button>
                </span>
              </li>
            ))}
          </ul>
        ) : null}
        {progress !== null ? (
          <p className="mt-4 text-sm text-foreground" role="status">
            Uploading {Math.round(progress * 100)}%
          </p>
        ) : null}
        <Button
          type="submit"
          className="mt-4"
          disabled={files.length === 0 || progress !== null}
        >
          Upload
        </Button>
      </form>
      {error ? (
        <ErrorState
          title="Upload failed"
          description={error}
          onRetry={() => setError(null)}
        />
      ) : null}
      {results.length > 0 ? (
        <ul className="divide-y divide-border rounded-xl border border-border bg-card">
          {results.map((result) => (
            <li
              key={`${result.filename}-${result.document_id ?? result.code}`}
              className="px-4 py-3 text-sm"
            >
              <p className="font-medium text-foreground">{result.filename}</p>
              <p className={result.accepted ? "text-teal" : "text-destructive"}>
                {result.message}
              </p>
              {result.document_id ? (
                <Link
                  className="text-foreground underline"
                  to={`/documents/${result.document_id}`}
                >
                  Open document
                </Link>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

function formatBytes(size: number) {
  if (size < 1024) {
    return `${size} B`
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(0)} KB`
  }
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}
