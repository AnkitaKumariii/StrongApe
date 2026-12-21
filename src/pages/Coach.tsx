import { useEffect, useRef, useState } from "react"
import { Send, Loader2, RotateCcw } from "lucide-react"
import { Layout } from "@/components/layout/Layout"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { ConfirmDialog } from "@/components/ui/confirm-dialog"
import { api, errorMessage } from "@/lib/api"
import { cn } from "@/lib/utils"
import { useAuth } from "@/context/AuthContext"
import { decideCoachAction, sendCoachMessage, type CoachAction, type CoachMessage } from "@/lib/coach"
import { CoachFace } from "@/components/domain/coach/CoachFace"
import { ActionCard, RichText } from "@/components/domain/coach/CoachActionCard"

const STARTERS = [
  "I missed 3 days, what now?",
  "Did I eat enough protein today?",
  "My knee hurts, can you adjust my plan?",
  "Find me a challenge that suits me",
]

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
      const res = await sendCoachMessage(message)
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
      const updated = await decideCoachAction(messageId, index, decision)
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
              <CoachFace mood={sending ? "thinking" : "happy"} size={44} decorative />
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
                        <div className="w-9 h-9 rounded-full bg-white border border-slate-200 flex items-center justify-center shrink-0 mt-1">
                          <CoachFace mood="happy" size={30} decorative />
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
                  <div className="w-9 h-9 rounded-full bg-white border border-slate-200 flex items-center justify-center">
                    <CoachFace mood="thinking" size={30} decorative />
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
