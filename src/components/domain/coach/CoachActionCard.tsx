import { Link } from "react-router-dom"
import { Dumbbell, Target, CheckCircle2, XCircle, Loader2, Flame } from "lucide-react"
import { Button } from "@/components/ui/button"
import type { ActionType, CoachAction } from "@/lib/coach"

const ACTION_ICONS: Record<ActionType, typeof Dumbbell> = {
  plan_change: Dumbbell,
  join_challenge: Target,
  log_workout: Flame,
}

const ACTION_LINKS: Record<ActionType, { to: string; label: string }> = {
  plan_change: { to: "/workout-routines", label: "View plan" },
  join_challenge: { to: "/challenges", label: "View challenges" },
  log_workout: { to: "/", label: "View feed" },
}

/** Coach replies may use **bold**; show that, and keep everything else as plain text. */
export function RichText({ text, className }: { text: string; className?: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return (
    <p className={className ?? "whitespace-pre-wrap break-words"}>
      {parts.map((part, i) =>
        part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
          <strong key={i}>{part.slice(2, -2)}</strong>
        ) : (
          <span key={i}>{part.replace(/^\s*[*-] /gm, "• ")}</span>
        )
      )}
    </p>
  )
}

/** A change the coach suggested, with Confirm and Not now. Nothing changes until Confirm. */
export function ActionCard({
  action,
  busy,
  onDecide,
  compact = false,
}: {
  action: CoachAction
  busy: boolean
  onDecide: (decision: "confirm" | "dismiss") => void
  compact?: boolean
}) {
  const Icon = ACTION_ICONS[action.type] ?? Dumbbell
  const link = ACTION_LINKS[action.type]
  const working = busy || action.status === "applying"
  return (
    <div className={compact ? "mt-2 rounded-2xl border border-primary/20 bg-primary/5 p-2.5" : "mt-2 rounded-2xl border border-primary/20 bg-primary/5 p-3"}>
      <div className="flex items-start gap-3">
        <div className="w-8 h-8 rounded-xl bg-primary/10 flex items-center justify-center shrink-0">
          <Icon className="w-4 h-4 text-primary" aria-hidden="true" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-slate-900">{action.summary}</p>
          {action.status === "pending" || action.status === "applying" ? (
            <div className="flex flex-wrap gap-2 mt-2">
              <Button size="sm" className="rounded-full font-bold" disabled={working} onClick={() => onDecide("confirm")}>
                {working ? <Loader2 className="w-4 h-4 animate-spin" /> : "Confirm"}
              </Button>
              <Button size="sm" variant="outline" className="rounded-full font-bold" disabled={working} onClick={() => onDecide("dismiss")}>
                Not now
              </Button>
            </div>
          ) : action.status === "done" ? (
            <p className="text-xs font-semibold text-green-600 mt-1 flex flex-wrap items-center gap-x-1">
              <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
              {action.result || "Done"}{" "}
              <Link to={link.to} className="underline text-primary ml-1">{link.label}</Link>
            </p>
          ) : action.status === "failed" ? (
            <p className="text-xs font-semibold text-red-600 mt-1 flex items-center gap-1">
              <XCircle className="w-3.5 h-3.5" aria-hidden="true" />
              {action.result || "Couldn't apply this."}
            </p>
          ) : (
            <p className="text-xs font-medium text-slate-400 mt-1">Skipped</p>
          )}
        </div>
      </div>
    </div>
  )
}
