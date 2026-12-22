import { useState } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"

interface ConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  confirmLabel?: string
  /** Runs when confirmed; the dialog closes once it resolves, and shows the error if it throws. */
  onConfirm: () => void | Promise<void>
}

/** A small "Are you sure?" dialog for destructive actions such as deleting. */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel = "Delete",
  onConfirm,
}: ConfirmDialogProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  const handleOpenChange = (next: boolean) => {
    if (!next) setError("")
    onOpenChange(next)
  }

  const handleConfirm = async () => {
    setBusy(true)
    setError("")
    try {
      await onConfirm()
      handleOpenChange(false)
    } catch (err) {
      // Keep the dialog open and say why, instead of closing as if it worked.
      setError(err instanceof Error && err.message ? err.message : "That didn't work. Please try again.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="sm:rounded-2xl max-w-sm p-6">
        <DialogHeader>
          <DialogTitle className="text-lg font-black">{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        {error && (
          <p role="alert" className="text-sm font-semibold text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2 mt-4">
          <Button variant="outline" className="rounded-full" onClick={() => handleOpenChange(false)} disabled={busy}>
            Cancel
          </Button>
          <Button
            className="rounded-full bg-red-600 hover:bg-red-700 text-white font-bold"
            onClick={handleConfirm}
            disabled={busy}
          >
            {busy ? "Working…" : confirmLabel}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
