import { useEffect, useState } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"
import { ArrowLeft } from "lucide-react"
import { Layout } from "@/components/layout/Layout"
import { WorkoutPost } from "@/components/domain/WorkoutPost"
import { api, APIError } from "@/lib/api"
import { timeAgo } from "@/lib/utils"
import { useAuth } from "@/context/AuthContext"

interface Post {
  id: number
  content: string
  created_at: string
  media_url?: string
  likes_count: number
  has_liked: boolean
  comments_count: number
  author: { id: number; username: string; full_name: string }
}

/** One post on its own page: where shared links land. */
export function PostPage() {
  const { id } = useParams()
  const postId = Number(id)
  const navigate = useNavigate()
  const { user, token } = useAuth()
  const [post, setPost] = useState<Post | null>(null)
  const [error, setError] = useState("")
  // A link like /posts/abc can never load, so say so instead of "Loading" forever.
  const badId = !Number.isInteger(postId) || postId <= 0

  useEffect(() => {
    if (!token || !Number.isInteger(postId) || postId <= 0) return
    let cancelled = false
    api
      .get<Post>(`/api/posts/${postId}`)
      .then((data) => {
        if (!cancelled) setPost(data)
      })
      .catch((err) => {
        if (cancelled) return
        setError(err instanceof APIError && err.status === 404 ? "This post doesn't exist anymore." : "Couldn't load this post.")
      })
    return () => {
      cancelled = true
    }
  }, [postId, token])

  const toggleLike = async () => {
    if (!post) return
    try {
      const res = await api.post<{ liked: boolean; likes_count: number }>(`/api/posts/${post.id}/like`)
      setPost({ ...post, has_liked: res.liked, likes_count: res.likes_count })
    } catch (err) {
      console.error("Failed to toggle like:", err)
    }
  }

  const deletePost = async () => {
    if (!post) return
    await api.delete(`/api/posts/${post.id}`)
    navigate("/")
  }

  return (
    <Layout>
      <div className="max-w-xl mx-auto space-y-4">
        <Link to="/" className="inline-flex items-center gap-1 text-sm font-bold text-slate-500 hover:text-primary">
          <ArrowLeft className="w-4 h-4" /> Back to feed
        </Link>
        {!token ? (
          <p className="text-slate-500 font-medium">Sign in to see this post.</p>
        ) : badId || error ? (
          <p role="alert" className="text-slate-500 font-medium">{badId ? "This post doesn't exist." : error}</p>
        ) : !post ? (
          <p className="text-slate-400 font-medium">Loading post…</p>
        ) : (
          <WorkoutPost
            id={post.id}
            author={post.author.full_name || post.author.username}
            initials={(post.author.full_name || post.author.username).charAt(0).toUpperCase()}
            timeAgo={timeAgo(post.created_at)}
            content={post.content}
            mediaUrl={post.media_url}
            likes={post.likes_count}
            comments={post.comments_count}
            isLiked={post.has_liked}
            onLikeToggle={toggleLike}
            isAuthor={post.author.id === user?.id}
            onDelete={deletePost}
            authorId={post.author.id}
            currentUserId={user?.id}
            defaultShowComments
          />
        )}
      </div>
    </Layout>
  )
}
