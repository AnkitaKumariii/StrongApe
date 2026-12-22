import { useEffect, useState } from "react"
import { Trash2, Send } from "lucide-react"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Input } from "@/components/ui/input"
import { api } from "@/lib/api"
import { timeAgo } from "@/lib/utils"

interface CommentAuthor {
  id: number
  username: string
  full_name: string
}

export interface PostComment {
  id: number
  post_id: number
  content: string
  created_at: string
  author: CommentAuthor
}

const MAX_COMMENT = 500

interface PostCommentsProps {
  postId: number
  currentUserId?: number
  /** Author of the post: they may remove any comment on it. */
  postAuthorId?: number
  onCountChange?: (update: (count: number) => number) => void
}

export function PostComments({ postId, currentUserId, postAuthorId, onCountChange }: PostCommentsProps) {
  const [comments, setComments] = useState<PostComment[] | null>(null)
  const [text, setText] = useState("")
  const [error, setError] = useState("")
  const [sending, setSending] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .get<PostComment[]>(`/api/posts/${postId}/comments`)
      .then((data) => {
        if (!cancelled) setComments(data)
      })
      .catch(() => {
        if (!cancelled) {
          setComments([])
          setError("Couldn't load comments.")
        }
      })
    return () => {
      cancelled = true
    }
  }, [postId])

  // Only up to 100 comments are loaded, so adjust the post's real count by the change
  // instead of replacing it with the length of the loaded list.
  const update = (next: PostComment[]) => {
    const delta = next.length - (comments?.length ?? 0)
    setComments(next)
    if (delta !== 0) onCountChange?.((count) => Math.max(0, count + delta))
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const content = text.trim()
    if (!content || !comments) return
    setSending(true)
    setError("")
    try {
      const created = await api.post<PostComment>(`/api/posts/${postId}/comments`, { content })
      update([...comments, created])
      setText("")
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : "Couldn't post your comment.")
    } finally {
      setSending(false)
    }
  }

  const remove = async (commentId: number) => {
    if (!comments) return
    try {
      await api.delete(`/api/posts/${postId}/comments/${commentId}`)
      update(comments.filter((c) => c.id !== commentId))
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : "Couldn't delete the comment.")
    }
  }

  return (
    // Stop pointer events here so typing or tapping doesn't drag the feed carousel.
    <div className="border-t border-slate-100 px-4 py-3 space-y-3 bg-white" onPointerDown={(e) => e.stopPropagation()}>
      {comments === null ? (
        <p className="text-xs text-slate-400 font-medium">Loading comments…</p>
      ) : comments.length === 0 ? (
        <p className="text-xs text-slate-400 font-medium">No comments yet. Be the first!</p>
      ) : (
        <ul className="space-y-3">
          {comments.map((c) => {
            const name = c.author.full_name || c.author.username
            const canDelete = currentUserId !== undefined && (c.author.id === currentUserId || postAuthorId === currentUserId)
            return (
              <li key={c.id} className="flex gap-2">
                <Avatar className="w-7 h-7 shrink-0">
                  <AvatarFallback className="bg-primary/10 text-primary text-[11px] font-bold">
                    {name.charAt(0).toUpperCase()}
                  </AvatarFallback>
                </Avatar>
                <div className="flex-1 min-w-0 rounded-xl bg-slate-50 px-3 py-2">
                  <div className="flex items-center gap-2 text-xs">
                    <span className="font-bold text-slate-900 truncate">{name}</span>
                    <span className="text-slate-400">{timeAgo(c.created_at)}</span>
                  </div>
                  <p className="text-sm text-slate-700 whitespace-pre-wrap break-words">{c.content}</p>
                </div>
                {canDelete && (
                  <button
                    type="button"
                    onClick={() => remove(c.id)}
                    className="self-center p-1 text-slate-400 hover:text-red-500 rounded-full"
                    aria-label="Delete comment"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {error && <p role="alert" className="text-xs font-bold text-red-500">{error}</p>}
      <form onSubmit={submit} className="flex gap-2">
        <Input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Write a comment…"
          aria-label="Write a comment"
          maxLength={MAX_COMMENT}
          className="rounded-full h-9 text-sm"
        />
        <button
          type="submit"
          disabled={sending || !text.trim()}
          aria-label="Post comment"
          className="shrink-0 w-9 h-9 rounded-full bg-primary text-white flex items-center justify-center disabled:opacity-40"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>
    </div>
  )
}
