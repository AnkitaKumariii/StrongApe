import { memo, useEffect, useRef, useState } from "react"
import type { RefObject } from "react"
import { createPortal } from "react-dom"
import { Link } from "react-router-dom"
import { AnimatePresence, motion } from "framer-motion"
import { Flame, Loader2, Maximize2, Send, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useAuth } from "@/context/AuthContext"
import { errorMessage } from "@/lib/api"
import {
  decideCoachAction,
  getCoachStatus,
  sendCoachMessage,
  type CoachAction,
  type CoachMessage,
  type CoachMood,
  type CoachStatus,
} from "@/lib/coach"
import { usePrefersReducedMotion } from "@/lib/motion"
import { useLoader } from "@/lib/useLoader"
import { cn, localDateISO } from "@/lib/utils"
import { CoachFace } from "./CoachFace"
import { ActionCard, RichText } from "./CoachActionCard"

const BUBBLE_HIDDEN_KEY = "strongape_coach_bubble_hidden"
const POSITION_KEY = "strongape_coach_position"
// Pixels the pointer must move before a press counts as a drag, not a tap.
const DRAG_THRESHOLD = 6
const EDGE = 8
const GUEST_LINE = "Hi! I'm Coach. Sign in and I'll cheer on your streak."
const WEEKDAY = ["S", "M", "T", "W", "T", "F", "S"]
// Moods that mean "you haven't trained yet", so a switch to a happy one is a win.
const LOW_MOODS = new Set(["welcome", "nudge", "worried", "sad"])
const WIN_MOODS = new Set(["happy", "celebrate", "sleepy"])

interface Position {
  left: number
  top: number
}

function clampPosition(p: Position, size: number): Position {
  const maxLeft = Math.max(EDGE, window.innerWidth - size - EDGE)
  const maxTop = Math.max(EDGE, window.innerHeight - size - EDGE)
  return { left: Math.min(Math.max(EDGE, p.left), maxLeft), top: Math.min(Math.max(EDGE, p.top), maxTop) }
}

function readPosition(): Position | null {
  try {
    const raw = JSON.parse(localStorage.getItem(POSITION_KEY) || "null")
    if (raw && Number.isFinite(raw.left) && Number.isFinite(raw.top)) return { left: raw.left, top: raw.top }
  } catch {
    /* ignore a broken saved value */
  }
  return null
}

interface Reaction {
  mood: CoachMood
  line?: string
  ms: number
}

/**
 * Coach on the homepage: a small ape face in the bottom left corner whose
 * expression follows your streak and check-ins. Tap it to talk. It is the same
 * coach as the Coach page (same chat history), and changes still need Confirm.
 * Drag the face to move it; the spot is remembered on this device.
 */
export function CoachBuddy() {
  const { user, token, setIsLoginOpen, refreshProfile } = useAuth()
  const isGuest = !user || user.id === 0
  const reducedMotion = usePrefersReducedMotion()

  const { data: status, reload: reloadStatus } = useLoader<CoachStatus | null>(
    !isGuest && token ? `coach-status:${token}:${user?.current_streak}:${user?.xp}` : null,
    getCoachStatus,
    null,
  )

  const [open, setOpen] = useState(false)
  const [bubbleHidden, setBubbleHidden] = useState(() => {
    try {
      return localStorage.getItem(BUBBLE_HIDDEN_KEY) === localDateISO()
    } catch {
      return false
    }
  })
  const [session, setSession] = useState<CoachMessage[]>([])
  const [decided, setDecided] = useState<Record<number, CoachMessage>>({})
  const [input, setInput] = useState("")
  const [sending, setSending] = useState(false)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reaction, setReaction] = useState<Reaction | null>(null)
  const tempIds = useRef(0)
  const rootRef = useRef<HTMLDivElement>(null)
  const faceRef = useRef<HTMLButtonElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  // null = the default bottom left corner.
  const [position, setPosition] = useState<Position | null>(readPosition)
  const [dragging, setDragging] = useState(false)
  const drag = useRef<{ x: number; y: number; left: number; top: number; moved: boolean } | null>(null)
  const suppressClick = useRef(false)

  // Keep a saved spot on screen when the window gets smaller.
  useEffect(() => {
    if (!position) return
    const onResize = () => {
      const size = faceRef.current?.offsetWidth ?? 64
      setPosition((p) => (p ? clampPosition(p, size) : p))
    }
    onResize()
    window.addEventListener("resize", onResize)
    return () => window.removeEventListener("resize", onResize)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [position === null])

  const cheer = (mood: CoachMood, ms: number, line?: string) => {
    setReaction({ mood, line, ms })
  }

  // Cheer when the mood goes from "not trained yet" to a win (e.g. after Log workout).
  const [seenMood, setSeenMood] = useState<string | null>(null)
  if (status && status.mood !== seenMood) {
    setSeenMood(status.mood)
    if (seenMood && LOW_MOODS.has(seenMood) && WIN_MOODS.has(status.mood)) {
      setReaction({ mood: "proud", line: status.line, ms: 3500 })
    }
  }

  useEffect(() => {
    if (!reaction) return
    const timer = setTimeout(() => setReaction((r) => (r === reaction ? null : r)), reaction.ms)
    return () => clearTimeout(timer)
  }, [reaction])

  // Close on Escape or a click outside; focus the input when opening.
  useEffect(() => {
    if (!open) return
    inputRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false)
        faceRef.current?.focus()
      }
    }
    const onDown = (e: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener("keydown", onKey)
    document.addEventListener("pointerdown", onDown)
    return () => {
      document.removeEventListener("keydown", onKey)
      document.removeEventListener("pointerdown", onDown)
    }
  }, [open])

  const mood: CoachMood = sending ? "thinking" : reaction?.mood ?? (isGuest ? "welcome" : status?.mood ?? "welcome")
  const line = reaction?.line ?? (isGuest ? GUEST_LINE : status?.line ?? "")

  // What the panel shows: this visit's last exchange, else a reply still waiting for Confirm.
  const lastUser = [...session].reverse().find((m) => m.role === "user")
  const lastCoach = [...session].reverse().find((m) => m.role === "coach")
  const shownCoach = lastCoach ?? status?.pending_message ?? null
  const withDecision = (m: CoachMessage) => decided[m.id] ?? m
  const hasPending = (shownCoach ? withDecision(shownCoach).actions ?? [] : []).some((a) => a.status === "pending")

  const onPointerDown = (e: React.PointerEvent<HTMLButtonElement>) => {
    if (e.button !== 0) return
    const box = e.currentTarget.getBoundingClientRect()
    drag.current = { x: e.clientX, y: e.clientY, left: box.left, top: box.top, moved: false }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  const onPointerMove = (e: React.PointerEvent<HTMLButtonElement>) => {
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x
    const dy = e.clientY - d.y
    if (!d.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD) return
    if (!d.moved) {
      d.moved = true
      setDragging(true)
    }
    setPosition(clampPosition({ left: d.left + dx, top: d.top + dy }, e.currentTarget.offsetWidth))
  }
  const onPointerUp = (e: React.PointerEvent<HTMLButtonElement>) => {
    const d = drag.current
    drag.current = null
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId)
    if (!d?.moved) return
    setDragging(false)
    suppressClick.current = true
    const saved = clampPosition({ left: d.left + e.clientX - d.x, top: d.top + e.clientY - d.y }, e.currentTarget.offsetWidth)
    setPosition(saved)
    try {
      localStorage.setItem(POSITION_KEY, JSON.stringify(saved))
    } catch {
      /* private mode: keep it for this visit */
    }
  }
  const resetPosition = () => {
    setPosition(null)
    try {
      localStorage.removeItem(POSITION_KEY)
    } catch {
      /* nothing saved */
    }
  }

  const onFaceClick = () => {
    // The click that ends a drag shouldn't open the chat.
    if (suppressClick.current) {
      suppressClick.current = false
      return
    }
    if (isGuest) {
      setIsLoginOpen(true)
      return
    }
    if (!open) cheer("boop", 600)
    setOpen((o) => !o)
  }

  const hideBubble = () => {
    setBubbleHidden(true)
    try {
      localStorage.setItem(BUBBLE_HIDDEN_KEY, localDateISO())
    } catch {
      /* private mode: hide for this visit only */
    }
  }

  const send = async (text: string) => {
    const message = text.trim()
    if (!message || sending) return
    setError(null)
    setSending(true)
    setInput("")
    tempIds.current -= 1
    const tempId = tempIds.current
    setSession((prev) => [...prev, { id: tempId, role: "user", content: message, created_at: "" }])
    try {
      const res = await sendCoachMessage(message)
      setSession((prev) => [...prev.filter((m) => m.id !== tempId), res.user_message, res.reply])
      if (res.reply.actions?.some((a) => a.status === "pending")) cheer("excited", 4000)
      else cheer("happy", 2500)
    } catch (err) {
      setSession((prev) => prev.filter((m) => m.id !== tempId))
      setInput(message)
      setError(errorMessage(err, "I couldn't answer just now. Please try again."))
      cheer("confused", 3000)
    } finally {
      setSending(false)
    }
  }

  const decide = async (msg: CoachMessage, index: number, action: CoachAction, decision: "confirm" | "dismiss") => {
    setBusyAction(`${msg.id}:${index}`)
    setError(null)
    try {
      const updated = await decideCoachAction(msg.id, index, decision)
      setDecided((d) => ({ ...d, [msg.id]: updated }))
      const result = updated.actions?.[index]
      if (decision === "dismiss") cheer("happy", 2500, "No problem. Ask me any time!")
      else if (result?.status === "done") cheer("proud", 3500, result.result || "Done!")
      else cheer("confused", 3000, result?.result || "That didn't work. Please try again.")
      if (decision === "confirm" && action.type === "log_workout") refreshProfile().catch(() => {})
      else reloadStatus()
    } catch (err) {
      setError(errorMessage(err))
      cheer("confused", 3000)
    } finally {
      setBusyAction(null)
    }
  }

  const showBubble = !open && !bubbleHidden && !dragging && !!line
  // Open the panel and bubble toward the roomier side of the screen.
  const onRight = position ? position.left > window.innerWidth / 2 : false
  const onTop = position ? position.top < window.innerHeight / 2 : false

  const widget = (
    <div
      ref={rootRef}
      className={cn("fixed z-40 w-14 h-14 md:w-16 md:h-16", !position && "left-4 bottom-20 md:left-[104px] md:bottom-6")}
      style={position ? { left: position.left, top: position.top } : undefined}
    >
      <AnimatePresence>
        {open && !isGuest && (
          <motion.div
            key="panel"
            role="dialog"
            aria-label="Talk to Coach"
            initial={{ opacity: 0, y: onTop ? -12 : 12, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: onTop ? -12 : 12, scale: 0.96 }}
            transition={{ duration: reducedMotion ? 0 : 0.18 }}
            style={{ transformOrigin: `${onTop ? "top" : "bottom"} ${onRight ? "right" : "left"}` }}
            className={cn(
              "absolute w-[min(340px,calc(100vw-2rem))] max-h-[min(70vh,540px)] flex flex-col rounded-3xl border border-slate-200 bg-white shadow-2xl overflow-hidden",
              onTop ? "top-full mt-3" : "bottom-full mb-3",
              onRight ? "right-0" : "left-0",
            )}
          >
            <div className="flex items-center gap-3 px-4 pt-4 pb-3 border-b border-slate-100">
              <CoachFace mood={mood} size={40} decorative />
              <div className="flex-1 min-w-0">
                <p className="font-extrabold text-slate-900 leading-tight">Coach</p>
                <p className="text-xs font-semibold text-slate-500 flex items-center gap-1">
                  <Flame className="w-3.5 h-3.5 text-orange-500" aria-hidden="true" />
                  {status ? `${status.streak}-day streak` : "Loading..."} · Level {user?.level ?? 1}
                </p>
              </div>
              <Link
                to="/coach"
                className="w-8 h-8 rounded-full flex items-center justify-center text-slate-500 hover:bg-slate-100 transition-colors"
                aria-label="Open the full coach chat"
                title="Open full chat"
              >
                <Maximize2 className="w-4 h-4" />
              </Link>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="w-8 h-8 rounded-full flex items-center justify-center text-slate-500 hover:bg-slate-100 transition-colors"
                aria-label="Close"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {status && (
              <div className="flex justify-between px-4 py-2 border-b border-slate-100" aria-label="Workouts in the last 7 days">
                {status.week.map((d, i) => {
                  const day = new Date(`${d.date}T12:00:00`)
                  const isToday = i === status.week.length - 1
                  return (
                    <div key={d.date} className="flex flex-col items-center gap-1">
                      <span className={cn("text-[10px] font-bold", isToday ? "text-primary" : "text-slate-400")}>
                        {WEEKDAY[day.getDay()]}
                      </span>
                      <span
                        className={cn(
                          "w-5 h-5 rounded-full flex items-center justify-center text-[10px]",
                          d.worked_out ? "bg-primary text-white" : "bg-slate-100",
                          isToday && !d.worked_out && "ring-2 ring-primary/40",
                        )}
                        title={`${d.date}: ${d.worked_out ? "worked out" : "no workout"}`}
                      >
                        {d.worked_out ? "✓" : ""}
                      </span>
                    </div>
                  )
                })}
              </div>
            )}

            <div className="flex-1 overflow-y-auto px-4 py-3 space-y-2 text-sm" aria-live="polite">
              {line && !lastUser && (
                <div className="rounded-2xl rounded-tl-md bg-slate-100 px-3 py-2 font-medium text-slate-800 w-fit max-w-full">
                  {line}
                </div>
              )}
              {lastUser && (
                <div className="flex justify-end">
                  <div className="rounded-2xl rounded-br-md bg-primary text-white px-3 py-2 font-medium max-w-[85%]">
                    <p className="whitespace-pre-wrap break-words">{lastUser.content}</p>
                  </div>
                </div>
              )}
              {sending && (
                <p className="flex items-center gap-2 text-slate-500 font-medium">
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> Checking your data...
                </p>
              )}
              {shownCoach && !sending && (lastUser ? lastCoach : true) && (
                <div>
                  <div className="rounded-2xl rounded-tl-md bg-slate-100 px-3 py-2 font-medium text-slate-800">
                    <RichText text={shownCoach.content} className="whitespace-pre-wrap break-words line-clamp-[10]" />
                  </div>
                  {withDecision(shownCoach).actions?.map((a, i) => (
                    <ActionCard
                      key={i}
                      compact
                      action={a}
                      busy={busyAction === `${shownCoach.id}:${i}`}
                      onDecide={(d) => decide(shownCoach, i, a, d)}
                    />
                  ))}
                </div>
              )}
              {error && (
                <p role="alert" className="text-xs font-medium text-red-600 bg-red-50 border border-red-100 rounded-xl p-2">
                  {error}
                </p>
              )}
            </div>

            {!sending && !hasPending && status && status.quick_replies.length > 0 && (
              <div className="flex flex-wrap gap-1.5 px-4 pb-2">
                {status.quick_replies.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => send(q)}
                    className="text-xs font-semibold rounded-full border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 px-3 py-1.5 transition-colors"
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}

            <form
              className="flex gap-2 items-end border-t border-slate-100 p-2"
              onSubmit={(e) => {
                e.preventDefault()
                send(input)
              }}
            >
              <label htmlFor="coach-buddy-input" className="sr-only">Message Coach</label>
              <textarea
                id="coach-buddy-input"
                ref={inputRef}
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
                placeholder="Ask Coach anything..."
                className="flex-1 resize-none bg-transparent px-2 py-2 text-sm font-medium text-slate-900 placeholder:text-slate-400 focus:outline-none max-h-24"
              />
              <Button type="submit" size="icon" className="rounded-xl shrink-0 w-9 h-9" disabled={sending || !input.trim()} aria-label="Send">
                {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              </Button>
            </form>
            <p className="text-[10px] text-slate-400 text-center pb-2 -mt-1">AI advice, not medical advice.</p>
          </motion.div>
        )}
      </AnimatePresence>

      <button
        ref={faceRef}
        type="button"
        data-auth-cta
        onClick={onFaceClick}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onDoubleClick={position ? resetPosition : undefined}
        title={position ? "Drag to move. Double-click to put me back." : "Drag to move me"}
        aria-expanded={isGuest ? undefined : open}
        aria-label={isGuest ? "Talk to Coach (sign in first)" : open ? "Close Coach" : "Talk to Coach"}
        className={cn(
          "relative w-full h-full rounded-full shadow-lg shadow-primary/30 flex items-center justify-center touch-none focus:outline-none focus-visible:ring-4 focus-visible:ring-primary/40",
          dragging ? "cursor-grabbing scale-110 shadow-2xl" : "cursor-grab hover:-translate-y-0.5 transition-transform",
        )}
      >
        <LookingFace mood={mood} faceRef={faceRef} follow={!reducedMotion && !open && !dragging} />
        {hasPending && !open && (
          <span className="absolute -top-0.5 -right-0.5 w-4 h-4 rounded-full border-2 border-white bg-orange-500 text-[9px] font-black text-white flex items-center justify-center">
            1
          </span>
        )}
      </button>

      <AnimatePresence>
        {showBubble && (
          <motion.div
            key={line}
            initial={{ opacity: 0, x: onRight ? 6 : -6, scale: 0.95 }}
            animate={{ opacity: 1, x: 0, scale: 1 }}
            exit={{ opacity: 0, scale: 0.95 }}
            transition={{ duration: reducedMotion ? 0 : 0.2 }}
            className={cn(
              "absolute w-max max-w-[min(220px,calc(100vw-7rem))] rounded-2xl border border-slate-200 bg-white shadow-md pl-3 pr-7 py-2",
              onTop ? "top-1" : "bottom-1",
              onRight ? "right-full mr-2" : "left-full ml-2",
              onTop ? (onRight ? "rounded-tr-md" : "rounded-tl-md") : onRight ? "rounded-br-md" : "rounded-bl-md",
            )}
          >
            <button type="button" data-auth-cta
        onClick={onFaceClick} className="text-left text-xs font-semibold text-slate-700 line-clamp-3">
              {line}
            </button>
            <button
              type="button"
              onClick={hideBubble}
              className="absolute top-1 right-1 w-5 h-5 rounded-full flex items-center justify-center text-slate-400 hover:bg-slate-100"
              aria-label="Hide Coach's message for today"
            >
              <X className="w-3 h-3" />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )

  return createPortal(widget, document.body)
}

/**
 * The face, with eyes that follow the pointer a little. It keeps the "look" state to
 * itself, so a mouse move redraws only this small SVG, not the whole Coach panel.
 * The face's box is measured once and again only after a resize or a drag.
 */
const LookingFace = memo(function LookingFace({
  mood,
  faceRef,
  follow,
}: {
  mood: CoachMood
  faceRef: RefObject<HTMLElement | null>
  follow: boolean
}) {
  const [look, setLook] = useState({ x: 0, y: 0 })

  useEffect(() => {
    if (!follow || !window.matchMedia?.("(pointer: fine)").matches) return
    let frame = 0
    let box: DOMRect | null = null
    const forget = () => {
      box = null
    }
    const onMove = (e: PointerEvent) => {
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        box ??= faceRef.current?.getBoundingClientRect() ?? null
        if (!box) return
        const clamp = (v: number) => Math.round(Math.max(-1, Math.min(1, v / 320)) * 20) / 20
        const x = clamp(e.clientX - (box.left + box.width / 2))
        const y = clamp(e.clientY - (box.top + box.height / 2))
        // Rounded to 0.05 steps, so tiny moves don't redraw anything.
        setLook((l) => (l.x === x && l.y === y ? l : { x, y }))
      })
    }
    window.addEventListener("pointermove", onMove)
    window.addEventListener("resize", forget)
    return () => {
      window.removeEventListener("pointermove", onMove)
      window.removeEventListener("resize", forget)
      if (frame) cancelAnimationFrame(frame)
    }
  }, [follow, faceRef])

  return <CoachFace mood={mood} size={64} look={follow ? look : undefined} decorative className="w-full h-full" />
})
