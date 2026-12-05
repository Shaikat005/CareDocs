import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button.tsx"

type PdfPreviewProps = {
  file: Blob
  requestedPage: number | null
}

export function PdfPreview({ file, requestedPage }: PdfPreviewProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [page, setPage] = useState(1)
  const [pageCount, setPageCount] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [trackedFile, setTrackedFile] = useState(file)
  const [trackedRequest, setTrackedRequest] = useState(requestedPage)

  if (file !== trackedFile) {
    setTrackedFile(file)
    setPage(1)
    setPageCount(0)
    setError(null)
  }
  if (requestedPage !== trackedRequest) {
    setTrackedRequest(requestedPage)
    if (requestedPage !== null && requestedPage >= 1) {
      setPage(requestedPage)
    }
  }

  useEffect(() => {
    let cancelled = false
    const canvas = canvasRef.current

    async function render() {
      const pdfjs = await import("pdfjs-dist")
      pdfjs.GlobalWorkerOptions.workerSrc = new URL(
        "pdfjs-dist/build/pdf.worker.min.mjs",
        import.meta.url
      ).toString()
      const data = new Uint8Array(await file.arrayBuffer())
      const task = pdfjs.getDocument({ data })
      const pdf = await task.promise
      if (cancelled) {
        await task.destroy()
        return
      }
      setPageCount(pdf.numPages)
      const safePage = Math.min(Math.max(page, 1), pdf.numPages)
      const pdfPage = await pdf.getPage(safePage)
      if (cancelled || canvas === null) {
        await task.destroy()
        return
      }
      const viewport = pdfPage.getViewport({ scale: 1.25 })
      canvas.width = viewport.width
      canvas.height = viewport.height
      await pdfPage.render({ canvas, viewport }).promise
      await task.destroy()
    }

    void render().catch(() => {
      if (!cancelled) {
        setError("This PDF could not be drawn in the browser.")
      }
    })
    return () => {
      cancelled = true
    }
  }, [file, page])

  return (
    <div className="flex flex-col gap-3">
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      <canvas
        ref={canvasRef}
        aria-label="Document preview"
        className="max-h-[480px] w-full rounded-md border border-border object-contain"
      />
      <div className="flex items-center justify-between gap-2">
        <Button
          type="button"
          variant="outline"
          disabled={page <= 1}
          onClick={() => setPage((value) => Math.max(1, value - 1))}
        >
          Previous page
        </Button>
        <p className="text-xs text-muted-foreground">
          Page {page}
          {pageCount > 0 ? ` of ${pageCount}` : ""}
        </p>
        <Button
          type="button"
          variant="outline"
          disabled={pageCount === 0 || page >= pageCount}
          onClick={() => setPage((value) => value + 1)}
        >
          Next page
        </Button>
      </div>
    </div>
  )
}
