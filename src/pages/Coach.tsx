import { useEffect, useRef, useState } from "react"
import { Link } from "react-router-dom"
import { Bot, Send, Loader2, Dumbbell, Target, CheckCircle2, XCircle, RotateCcw, Flame } from "lucide-react"
import { Layout } from "@/components/layout/Layout"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { ConfirmDialog } from "@/components/ui/confirm-dialog"
import { api, errorMessage } from "@/lib/api"
import { localDateISO, cn } from "@/lib/utils"
import { useAuth } from "@/context/AuthContext"

type ActionType = "plan_change" | "join_challenge" | "log_workout"

interface CoachAction {
  type: ActionType
  summary: string
  status: "pending" | "applying" | "done" | "dismissed" | "failed"
  result?: string | null
}

interface CoachMessage {
  id: number
  role: "user" | "coach"
  content: string
  actions?: CoachAction[] | null
  created_at: string
}

interface ChatResponse {
  user_message: CoachMessage
  reply: CoachMessage
}

const STARTERS = [
  "I missed 3 days, what now?",
  "Did I eat enough protein today?",
  "My knee hurts, can you adjust my plan?",
  "Find me a challenge that suits me",
]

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
function RichText({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return (
    <p className="whitespace-pre-wrap break-words">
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

function ActionCard({
  action,
  busy,
  onDecide,
}: {
  action: CoachAction
  busy: boolean
  onDecide: (decision: "confirm" | "dismiss") => void
}) {
  const Icon = ACTION_ICONS[action.type] ?? Dumbbell
  const link = ACTION_LINKS[action.type]
  const working = busy || action.status === "applying"
  return (
    <div className="mt-2 rounded-2xl border border-primary/20 bg-primary/5 p-3">
      <div className="flex items-start gap-3">
        <div className="w-8 h-8 rounded-xl bg-primary/10 flex items-center justify-center shrink-0">
          <Icon className="w-4 h-4 text-primary" aria-hidden="true" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-slate-900">{action.summary}</p>
          {action.status === "pending" || action.status === "applying" ? (
            <div className="flex gap-2 mt-2">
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

export function Coach() {
  const { user, token, setIsLoginOpen, refreshProfile } = useAuth()
  const isGuest = !user || user.id === 0
  const [messages, setMessages] = useState<CoachMessage[]>([])
  // The token the chat history was last loaded for; history is loading until it matches.
  const historyKey = isGuest ? null : token
  const [loadedKey, setLoadedKey] = useState<string | null>(null)
  const loadingHistory = historyKey !== null && loadedKey !== historyKey
  const tempIds = useRef(0)
  const [input, setInput] = useState("")
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [clearOpen, setClearOpen] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (historyKey === null) return
    let cancelled = false
    api
      .get<CoachMessage[]>("/api/coach/messages")
      .then((rows) => {
        if (!cancelled) setMessages(rows)
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err))
      })
      .finally(() => {
        if (!cancelled) setLoadedKey(historyKey)
      })
    return () => {
      cancelled = true
    }
  }, [historyKey])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" })
  }, [messages.length, sending])

  const send = async (text: string) => {
    const message = text.trim()
    if (!message || sending) return
    setError(null)
    setSending(true)
    setInput("")
    // Show the user's message right away; the saved copy replaces it.
    tempIds.current -= 1
    const tempId = tempIds.current
    setMessages((prev) => [...prev, { id: tempId, role: "user", content: message, created_at: "" }])
    try {
      const res = await api.post<ChatResponse>("/api/coach/chat", { message, local_date: localDateISO() })
      setMessages((prev) => [...prev.filter((m) => m.id !== tempId), res.user_message, res.reply])
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempId))
      setInput(message)
      setError(errorMessage(err, "The coach couldn't answer. Please try again."))
    } finally {
      setSending(false)
    }
  }

  const decide = async (messageId: number, index: number, action: CoachAction, decision: "confirm" | "dismiss") => {
    const key = `${messageId}:${index}`
    setBusyAction(key)
    setError(null)
    try {
      const updated = await api.post<CoachMessage>(`/api/coach/messages/${messageId}/actions/${index}`, {
        decision,
        local_date: localDateISO(),
      })
      setMessages((prev) => prev.map((m) => (m.id === messageId ? updated : m)))
      // Logging a workout changes streak and XP shown around the app.
      if (decision === "confirm" && action.type === "log_workout") refreshProfile().catch(() => {})
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusyAction(null)
    }
  }

  const clearChat = async () => {
    await api.delete("/api/coach/messages")
    setMessages([])
  }

  return (
    <Layout>
      <div className="max-w-3xl mx-auto flex flex-col min-h-[calc(100vh-8rem)]">
        <div className="flex items-center justify-between gap-4 mb-6">
          <div>
            <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
              <Bot className="w-8 h-8 text-primary" aria-hidden="true" />
              AI Coach
            </h1>
            <p className="text-slate-500 font-medium">
              Knows your workouts, meals, plan and challenges, and can change them when you confirm.
            </p>
          </div>
          {!isGuest && messages.length > 0 && (
            <Button variant="outline" size="sm" className="rounded-full font-bold gap-1 shrink-0" onClick={() => setClearOpen(true)}>
              <RotateCcw className="w-4 h-4" aria-hidden="true" /> New chat
            </Button>
          )}
        </div>

        {isGuest ? (
          <Card className="border-slate-200 shadow-sm">
            <CardContent className="p-8 text-center">
              <h2 className="text-xl font-bold text-slate-900">Sign in to talk to your coach</h2>
              <p className="text-slate-500 text-sm font-medium mt-1">The coach reads your own progress, so it needs your account.</p>
              <Button className="mt-6 rounded-full font-bold px-8" onClick={() => setIsLoginOpen(true)}>Sign in</Button>
            </CardContent>
          </Card>
        ) : (
          <>
            <div className="flex-1 space-y-4 pb-4" aria-live="polite">
              {loadingHistory ? (
                <div className="text-center py-12 text-slate-400 font-medium">Loading your chat...</div>
              ) : messages.length === 0 ? (
                <Card className="border-slate-200 shadow-sm">
                  <CardContent className="p-6">
                    <p className="font-bold text-slate-900">Hi {user?.full_name?.split(" ")[0] || "Ape"}! What can I help with?</p>
                    <p className="text-sm text-slate-500 font-medium mt-1">Try one of these:</p>
                    <div className="flex flex-wrap gap-2 mt-4">
                      {STARTERS.map((s) => (
                        <button
                          key={s}
                          type="button"
                          onClick={() => send(s)}
                          disabled={sending}
                          className="text-sm font-semibold rounded-full border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 px-4 py-2 transition-colors"
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              ) : (
                messages.map((m) => (
                  <div key={m.id} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                    <div className={cn("max-w-[85%]", m.role === "coach" && "flex gap-2")}>
                      {m.role === "coach" && (
                        <div className="w-8 h-8 rounded-full bg-primary flex items-center justify-center shrink-0 mt-1">
                          <Bot className="w-4 h-4 text-white" aria-hidden="true" />
                        </div>
                      )}
                      <div className="min-w-0">
                        <div
                          className={cn(
                            "rounded-2xl px-4 py-3 text-sm font-medium",
                            m.role === "user"
                              ? "bg-primary text-white rounded-br-md"
                              : "bg-white border border-slate-200 text-slate-800 rounded-bl-md"
                          )}
                        >
                          <RichText text={m.content} />
                        </div>
                        {m.actions?.map((a, i) => (
                          <ActionCard
                            key={i}
                            action={a}
                            busy={busyAction === `${m.id}:${i}`}
                            onDecide={(d) => decide(m.id, i, a, d)}
                          />
                        ))}
                      </div>
                    </div>
                  </div>
                ))
              )}
              {sending && (
                <div className="flex gap-2 items-center text-slate-500 text-sm font-medium">
                  <div className="w-8 h-8 rounded-full bg-primary flex items-center justify-center">
                    <Bot className="w-4 h-4 text-white" aria-hidden="true" />
                  </div>
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> Checking your data...
                </div>
              )}
              <div ref={bottomRef} className="scroll-mb-48" />
            </div>

            {error && (
              <p role="alert" className="text-sm font-medium text-red-600 bg-red-50 border border-red-100 rounded-xl p-3 mb-3">
                {error}
              </p>
            )}

            {/* Sticky composer; its backdrop hides messages scrolling underneath. */}
            <div className="sticky bottom-16 md:bottom-0 bg-slate-50 dark:bg-slate-950 pt-2 pb-3 md:pb-4">
            <form
              className="flex gap-2 items-end bg-white border border-slate-200 rounded-2xl p-2 shadow-lg"
              onSubmit={(e) => {
                e.preventDefault()
                send(input)
              }}
            >
              <label htmlFor="coach-input" className="sr-only">Message the coach</label>
              <textarea
                id="coach-input"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault()
                    send(input)
                  }
                }}
                maxLength={1000}
                rows={1}
                placeholder="Ask your coach anything..."
                className="flex-1 resize-none bg-transparent px-3 py-2 text-sm font-medium text-slate-900 placeholder:text-slate-400 focus:outline-none max-h-32"
              />
              <Button type="submit" size="icon" className="rounded-xl shrink-0" disabled={sending || !input.trim()} aria-label="Send">
                {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              </Button>
            </form>
            <p className="text-[11px] text-slate-400 text-center mt-2">
              AI advice, not medical advice. See a doctor for sharp or lasting pain.
            </p>
            </div>
          </>
        )}
      </div>

      <ConfirmDialog
        open={clearOpen}
        onOpenChange={setClearOpen}
        title="Start a new chat?"
        description="This deletes your chat with the coach. Your plan, workouts and meals stay."
        confirmLabel="Delete chat"
        onConfirm={clearChat}
      />
    </Layout>
  )
}
