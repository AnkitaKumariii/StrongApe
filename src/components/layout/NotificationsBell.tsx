import { useCallback, useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { Bell, Heart, MessageCircle, Trophy } from "lucide-react"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { api } from "@/lib/api"
import { cn, timeAgo } from "@/lib/utils"
import { useAuth } from "@/context/AuthContext"

interface NotificationItem {
  id: number
  type: "like" | "comment" | "challenge_completed" | string
  text: string | null
  post_id: number | null
  is_read: boolean
  created_at: string
  actor: { id: number; username: string; full_name: string } | null
}

const POLL_MS = 60_000

function describe(n: NotificationItem): string {
  const who = n.actor ? n.actor.full_name || n.actor.username : "Someone"
  switch (n.type) {
    case "like":
      return `${who} liked your post`
    case "comment":
      return n.text ? `${who} commented: “${n.text}”` : `${who} commented on your post`
    default:
      return n.text || "Something happened"
  }
}

function Icon({ type }: { type: string }) {
  if (type === "like") return <Heart className="w-4 h-4 text-rose-500" aria-hidden="true" />
  if (type === "comment") return <MessageCircle className="w-4 h-4 text-primary" aria-hidden="true" />
  return <Trophy className="w-4 h-4 text-amber-500" aria-hidden="true" />
}

export function NotificationsBell({ className }: { className?: string }) {
  const { token, user } = useAuth()
  const navigate = useNavigate()
  const [unread, setUnread] = useState(0)
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<NotificationItem[] | null>(null)

  // Respect the "notifications" profile setting: muted users get no badge.
  const muted = user?.settings?.notifications === false

  const refreshCount = useCallback(() => {
    if (!localStorage.getItem("token") || document.hidden) return
    api
      // A background poll: if the server is asleep, the next poll tries again.
      .get<{ unread: number }>("/api/notifications/unread-count", { retry: false })
      .then((r) => setUnread(r.unread))
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    if (!token) return
    refreshCount()
    const id = setInterval(refreshCount, POLL_MS)
    document.addEventListener("visibilitychange", refreshCount)
    return () => {
      clearInterval(id)
      document.removeEventListener("visibilitychange", refreshCount)
    }
  }, [token, refreshCount])

  const openPanel = async () => {
    if (!token) return
    setOpen(true)
    try {
      const list = await api.get<NotificationItem[]>("/api/notifications")
      setItems(list)
      if (list.some((n) => !n.is_read)) {
        await api.post("/api/notifications/read-all")
        setUnread(0)
      }
    } catch {
      setItems([])
    }
  }

  const go = (n: NotificationItem) => {
    setOpen(false)
    if (n.post_id) navigate(`/posts/${n.post_id}`)
    else if (n.type === "challenge_completed") navigate("/challenges")
  }

  const showDot = !!token && unread > 0 && !muted

  return (
    <>
      <button
        type="button"
        onClick={openPanel}
        className={cn("relative", className)}
        title="Notifications"
        aria-label={showDot ? `Notifications, ${unread} unread` : "Notifications"}
      >
        <Bell className="w-5 h-5" />
        {showDot && (
          <span className="absolute top-2 right-2 w-2 h-2 bg-destructive rounded-full border-2 border-white dark:border-slate-900" />
        )}
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:rounded-2xl max-w-md p-6 max-h-[80dvh] flex flex-col">
          <DialogHeader>
            <DialogTitle className="text-xl font-black">Notifications</DialogTitle>
            <DialogDescription>Likes and comments on your posts, and challenges you finish.</DialogDescription>
          </DialogHeader>
          <div className="mt-2 overflow-y-auto -mx-2">
            {items === null ? (
              <p className="px-2 py-6 text-center text-sm text-slate-400">Loading…</p>
            ) : items.length === 0 ? (
              <p className="px-2 py-6 text-center text-sm text-slate-400">You're all caught up.</p>
            ) : (
              <ul>
                {items.map((n) => (
                  <li key={n.id}>
                    <button
                      type="button"
                      onClick={() => go(n)}
                      className={cn(
                        "w-full flex items-start gap-3 px-3 py-2.5 rounded-xl text-left hover:bg-slate-50",
                        !n.is_read && "bg-primary/5"
                      )}
                    >
                      <span className="mt-0.5"><Icon type={n.type} /></span>
                      <span className="flex-1 min-w-0">
                        <span className="block text-sm text-slate-800 break-words">{describe(n)}</span>
                        <span className="block text-xs text-slate-400">{timeAgo(n.created_at)}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </>
  )
}
