import { useEffect, useRef, useState } from "react"
import { Heart, MessageCircle, Share2, MoreHorizontal, Trash2, Link2 } from "lucide-react"
import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import { motion, AnimatePresence } from "framer-motion"

import { BASE_URL } from "@/lib/api"
import { postLink } from "@/lib/utils"
import { PostComments } from "@/components/domain/PostComments"
import { ConfirmDialog } from "@/components/ui/confirm-dialog"

/** Share a post with the system share sheet, or copy its link. Returns what happened. */
async function sharePost(postId: number, text: string): Promise<"shared" | "copied" | "failed"> {
  const url = postLink(postId)
  if (navigator.share) {
    try {
      await navigator.share({ title: "StrongApe", text: text.slice(0, 100), url })
      return "shared"
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return "failed"
    }
  }
  try {
    await navigator.clipboard.writeText(url)
    return "copied"
  } catch {
    return "failed"
  }
}

interface WorkoutPostProps {
  id: number
  author: string
  initials: string
  timeAgo: string
  content: string
  mediaUrl?: string
  likes: number
  comments: number
  isLiked?: boolean
  onLikeToggle?: (postId: number) => void
  index?: number
  isAuthor?: boolean
  onDelete?: (postId: number) => void | Promise<void>
  authorId?: number
  currentUserId?: number
  /** Open the comments when the post first shows (used on the single-post page). */
  defaultShowComments?: boolean
}

export function WorkoutPost({
  id,
  author,
  initials,
  timeAgo,
  content,
  mediaUrl,
  likes,
  comments,
  isLiked,
  onLikeToggle,
  isAuthor = false,
  onDelete,
  authorId,
  currentUserId,
  defaultShowComments = false,
}: WorkoutPostProps) {
  const [showComments, setShowComments] = useState(defaultShowComments)
  const [commentCount, setCommentCount] = useState(comments)
  const [menuOpen, setMenuOpen] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [notice, setNotice] = useState("")
  const menuRef = useRef<HTMLDivElement>(null)

  // Close the menu on an outside click or Escape.
  useEffect(() => {
    if (!menuOpen) return
    const onDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false)
    }
    document.addEventListener("mousedown", onDown)
    document.addEventListener("keydown", onKey)
    return () => {
      document.removeEventListener("mousedown", onDown)
      document.removeEventListener("keydown", onKey)
    }
  }, [menuOpen])

  const flash = (message: string) => {
    setNotice(message)
    setTimeout(() => setNotice(""), 2500)
  }

  const handleShare = async () => {
    const result = await sharePost(id, content)
    if (result === "copied") flash("Link copied")
  }

  const copyLink = async () => {
    setMenuOpen(false)
    try {
      await navigator.clipboard.writeText(postLink(id))
      flash("Link copied")
    } catch {
      flash("Couldn't copy the link")
    }
  }

  const fullMediaUrl = mediaUrl
    ? (mediaUrl.startsWith("http") ? mediaUrl : `${BASE_URL}${mediaUrl}`)
    : undefined;

  return (
    <motion.div
      whileHover={{ y: -2 }}
      transition={{ type: "spring", stiffness: 400, damping: 30 }}
    >
      <Card className="border-slate-200 shadow-sm hover:shadow-md transition-all duration-300 hover:border-primary/20 overflow-hidden group">
      <CardHeader className="p-4 pb-2 flex flex-row items-center gap-3 relative">
        <motion.div whileHover={{ scale: 1.05 }}>
          <Avatar className="w-10 h-10 border-2 border-transparent group-hover:border-primary/20 transition-all cursor-pointer">
            <AvatarFallback className="bg-primary/10 text-primary font-bold">{initials}</AvatarFallback>
          </Avatar>
        </motion.div>
        <div className="flex-1 min-w-0 cursor-pointer">
          <div className="font-bold text-slate-900 text-sm truncate group-hover:text-primary transition-colors">{author}</div>
          <div className="text-xs text-slate-500 font-medium">{timeAgo}</div>
        </div>
        <div className="relative" ref={menuRef}>
          <Button
            variant="ghost"
            size="icon"
            className="text-slate-400 h-8 w-8 rounded-full"
            aria-label="Post options"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((o) => !o)}
          >
            <MoreHorizontal className="w-4 h-4" />
          </Button>
          {menuOpen && (
            <div
              role="menu"
              className="absolute right-0 top-9 z-20 w-44 rounded-xl border border-slate-200 bg-white shadow-lg py-1 text-sm"
            >
              <button
                type="button"
                role="menuitem"
                onClick={copyLink}
                className="w-full flex items-center gap-2 px-3 py-2 text-slate-700 hover:bg-slate-50"
              >
                <Link2 className="w-4 h-4" /> Copy link
              </button>
              {isAuthor && onDelete && (
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    setConfirmDelete(true)
                  }}
                  className="w-full flex items-center gap-2 px-3 py-2 text-red-600 hover:bg-red-50"
                >
                  <Trash2 className="w-4 h-4" /> Delete post
                </button>
              )}
            </div>
          )}
        </div>
      </CardHeader>

      <CardContent className="p-4 pt-2">
        <p className="text-slate-700 text-sm leading-relaxed mb-3">{content}</p>
        
        {fullMediaUrl && (
          <div className="rounded-xl overflow-hidden bg-slate-50 border border-slate-200 mb-2 max-h-96 flex items-center justify-center cursor-pointer group">
            <motion.img 
              src={fullMediaUrl} 
              alt="Post media" 
              loading="lazy"
              decoding="async"
              className="w-full h-auto object-cover max-h-96 aspect-[4/3]"
              whileHover={{ scale: 1.03 }}
              transition={{ type: "spring", stiffness: 400, damping: 25 }}
            />
          </div>
        )}
      </CardContent>

      <CardFooter className="p-2 px-4 border-t border-slate-100 flex gap-1 bg-slate-50/50">
        <motion.button 
          whileHover={{ backgroundColor: "rgba(239, 246, 255, 1)" }}
          whileTap={{ scale: 0.95 }}
          onClick={() => onLikeToggle && onLikeToggle(id)}
          className={`flex-1 flex items-center justify-center rounded-full h-9 gap-2 text-xs font-semibold overflow-hidden relative cursor-pointer transition-colors ${isLiked ? 'text-primary bg-primary/10' : 'text-slate-500 hover:text-primary'}`}
        >
          <AnimatePresence mode="popLayout" initial={false}>
            <motion.div
              key={isLiked ? "liked" : "unliked"}
              initial={{ scale: 0.2, opacity: 0, rotate: -45 }}
              animate={{ scale: 1, opacity: 1, rotate: 0 }}
              exit={{ scale: 0.2, opacity: 0, rotate: 45 }}
              transition={{ type: "spring", stiffness: 500, damping: 25 }}
              className="flex items-center"
            >
              <Heart className={`w-4 h-4 ${isLiked ? 'fill-primary text-primary' : 'group-hover:fill-primary/20'}`} />
            </motion.div>
          </AnimatePresence>
          <motion.span
            key={likes}
            initial={{ y: -20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{ type: "spring", stiffness: 500, damping: 30 }}
          >
            {likes}
          </motion.span>
        </motion.button>

        <motion.button 
          type="button"
          whileHover={{ backgroundColor: "rgba(241, 245, 249, 1)" }}
          whileTap={{ scale: 0.95 }}
          onClick={() => setShowComments((v) => !v)}
          aria-expanded={showComments}
          aria-label={`Comments (${commentCount})`}
          className={`flex-1 flex items-center justify-center rounded-full h-9 gap-2 text-xs font-semibold transition-colors cursor-pointer ${showComments ? "text-slate-900 bg-slate-100" : "text-slate-500 hover:text-slate-900"}`}
        >
          <MessageCircle className="w-4 h-4" />
          {commentCount}
        </motion.button>

        <motion.button 
          type="button"
          whileHover={{ backgroundColor: "rgba(241, 245, 249, 1)" }}
          whileTap={{ scale: 0.95 }}
          onClick={handleShare}
          className="flex-1 flex items-center justify-center rounded-full h-9 gap-2 text-xs font-semibold text-slate-500 hover:text-slate-900 transition-colors cursor-pointer"
        >
          <Share2 className="w-4 h-4" />
          {notice || "Share"}
        </motion.button>
      </CardFooter>

      {showComments && (
        <PostComments
          postId={id}
          currentUserId={currentUserId}
          postAuthorId={authorId}
          onCountChange={setCommentCount}
        />
      )}

      {isAuthor && onDelete && (
        <ConfirmDialog
          open={confirmDelete}
          onOpenChange={setConfirmDelete}
          title="Delete this post?"
          description="It will be removed for everyone, along with its likes and comments."
          confirmLabel="Delete post"
          onConfirm={() => onDelete(id)}
        />
      )}
    </Card>
    </motion.div>
  )
}

