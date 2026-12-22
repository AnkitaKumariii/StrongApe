import { useState, useEffect, useRef, lazy } from "react"
import { motion, AnimatePresence } from "framer-motion"
import { Layout } from "@/components/layout/Layout"
import { shrinkImage } from "@/lib/shrinkImage"
import { ShuffleHero } from "@/components/ui/shuffle-hero"
import { LazySection } from "@/components/ui/lazy-section"
import { XPProgress } from "@/components/domain/XPProgress"
import { PostCarousel } from "@/components/domain/PostCarousel"
import { CoachBuddy } from "@/components/domain/coach/CoachBuddy"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { Link, useNavigate } from "react-router-dom"
import { Activity, Flame, Image as ImageIcon, ListChecks, Sparkles, ArrowRight } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { api, errorMessage } from "@/lib/api"
import { useLoader } from "@/lib/useLoader"
import { localDateISO } from "@/lib/utils"

// The feature previews (and gsap, which they use) load only when scrolled near.
const ApeGallery = lazy(() => import("@/components/domain/ApeGallery").then((m) => ({ default: m.ApeGallery })))
const WorkoutGallery = lazy(() => import("@/components/domain/WorkoutGallery").then((m) => ({ default: m.WorkoutGallery })))

function PostSkeleton() {
  return (
    <div className="border border-slate-200 rounded-xl p-4 bg-white shadow-sm mb-6 animate-pulse">
      <div className="flex items-center gap-3 mb-4">
        <div className="w-10 h-10 bg-slate-200 rounded-full" />
        <div className="flex-1 space-y-2">
          <div className="h-3 bg-slate-200 rounded w-1/4" />
          <div className="h-2 bg-slate-100 rounded w-1/6" />
        </div>
      </div>
      <div className="space-y-2 mb-4">
        <div className="h-3 bg-slate-200 rounded w-full" />
        <div className="h-3 bg-slate-200 rounded w-5/6" />
        <div className="h-3 bg-slate-200 rounded w-4/6" />
      </div>
      <div className="h-48 bg-slate-100 rounded-xl w-full mb-4" />
      <div className="flex gap-4 border-t border-slate-100 pt-3">
        <div className="h-6 bg-slate-200 rounded w-12" />
        <div className="h-6 bg-slate-200 rounded w-12" />
      </div>
    </div>
  );
}

interface PostAuthor {
  id: number;
  username: string;
  full_name: string;
  avatar_url: string | null;
  level: number;
  current_streak: number;
  gym_name: string | null;
}

interface Post {
  id: number;
  content: string;
  post_type: string;
  created_at: string;
  author: PostAuthor;
  likes_count: number;
  has_liked: boolean;
  comments_count?: number;
  media_url?: string;
}

function formatTimeAgo(dateStr: string) {
  const now = new Date();
  const date = new Date(dateStr);
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  if (diffMins < 1) return "Just now";
  if (diffMins < 60) return `${diffMins}m ago`;
  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  return `${diffDays}d ago`;
}

function ProgressCard({ streak, level, currentXP, maxXP }: { streak: number; level: number; currentXP: number; maxXP: number }) {
  return (
    <section className="w-full bg-white border border-slate-200 rounded-3xl p-6 shadow-sm">
      <p className="flex items-center gap-1.5 text-sm font-semibold text-slate-500 mb-4">
        <Flame className="w-4 h-4 text-orange-500" />
        {streak > 0 ? `${streak}-day streak. Keep it going!` : "Log a workout today to start a streak."}
      </p>
      <XPProgress currentXP={currentXP} maxXP={maxXP} level={level} />
    </section>
  )
}

export function Dashboard() {
  const { user, token, refreshProfile, setIsLoginOpen } = useAuth();
  const isGuest = !user || user.id === 0;
  const navigate = useNavigate();

  // States
  // The feed needs a signed-in user: load it once signed in, and again after login.
  const { data: posts, setData: setPosts, loading: feedLoading, reload: fetchFeed } = useLoader<Post[]>(
    token ? `feed:${token}` : null,
    () => api.get<Post[]>("/api/posts?limit=20"),
    [],
  );
  const [isPostFocused, setIsPostFocused] = useState(false);

  const [postContent, setPostContent] = useState("");
  const [postSubmitting, setPostSubmitting] = useState(false);

  // File Upload States
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  // Free the preview's memory when it is replaced or the page closes.
  useEffect(() => {
    if (!previewUrl) return;
    return () => URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);
  const [fileError, setFileError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFileError(null);
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      const validTypes = ["image/jpeg", "image/png", "image/jpg"];
      const ext = file.name.split('.').pop()?.toLowerCase();
      if (!validTypes.includes(file.type) || !["jpg", "jpeg", "png"].includes(ext || "")) {
        setFileError("Only JPG and PNG files are allowed.");
        setSelectedFile(null);
        setPreviewUrl(null);
        return;
      }
      if (file.size > 5 * 1024 * 1024) {
        setFileError("Image must be 5 MB or smaller.");
        setSelectedFile(null);
        setPreviewUrl(null);
        return;
      }
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
    }
  };

  // Log Workout Modal States
  const [isLogWorkoutOpen, setIsLogWorkoutOpen] = useState(false);
  const [duration, setDuration] = useState("30");
  const [intensity, setIntensity] = useState("Medium");
  const [notes, setNotes] = useState("");
  const [logLoading, setLogLoading] = useState(false);
  const [logError, setLogError] = useState("");
  const [celebration, setCelebration] = useState("");

  const handleCreatePost = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!postContent.trim() && !selectedFile) return;

    setPostSubmitting(true);
    setFileError(null);
    try {
      let mediaUrl = undefined;

      if (selectedFile) {
        // Upload the file first
        const formData = new FormData();
        // Big phone photos are scaled down first, so posts upload and load faster.
        formData.append("file", await shrinkImage(selectedFile));
        const uploadRes = await api.post<{ image_url: string }>("/api/posts/attach-media", formData);
        mediaUrl = uploadRes.image_url;
      }

      const newPost = await api.post<Post>("/api/posts", {
        content: postContent,
        post_type: "regular",
        media_url: mediaUrl
      });
      // Prepend the new post locally to avoid full page refetch
      setPosts((prev) => [newPost, ...prev]);
      setPostContent("");
      setSelectedFile(null);
      setPreviewUrl(null);
    } catch (err) {
      console.error("Failed to create post:", err);
      setFileError(errorMessage(err, "Failed to create post."));
    } finally {
      setPostSubmitting(false);
    }
  };

  const handleLikeToggle = async (postId: number) => {
    try {
      const response = await api.post<{ liked: boolean; likes_count: number }>(`/api/posts/${postId}/like`);
      setPosts((prev) =>
        prev.map((post) =>
          post.id === postId
            ? { ...post, has_liked: response.liked, likes_count: response.likes_count }
            : post
        )
      );
    } catch (err) {
      console.error("Failed to toggle like:", err);
    }
  };

  const handleDeletePost = async (postId: number) => {
    try {
      await api.delete(`/api/posts/${postId}`);
      setPosts((prev) => prev.filter((post) => post.id !== postId));
    } catch (err) {
      console.error("Failed to delete post:", err);
      throw err;
    }
  };

  const handleLogWorkoutSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLogError("");
    setLogLoading(true);

    try {
      const durationVal = parseInt(duration);
      if (isNaN(durationVal) || durationVal <= 0) {
        throw new Error("Duration must be a positive integer.");
      }

      const result = await api.post<{ completed_challenges?: string[] }>("/api/checkin", {
        duration_minutes: durationVal,
        intensity: intensity,
        notes: notes || null,
        // Count the check-in on the user's own calendar day.
        local_date: localDateISO(),
      });
      const done = result?.completed_challenges ?? [];
      if (done.length > 0) {
        setCelebration(`Challenge complete: ${done.join(", ")}! 🏆`);
        setTimeout(() => setCelebration(""), 8000);
      }

      // Reset fields
      setNotes("");
      setIsLogWorkoutOpen(false);

      // Refresh data
      await refreshProfile();
      fetchFeed();
    } catch (err) {
      setLogError(errorMessage(err, "Failed to log check-in. Note: You can only check in once per day!"));
    } finally {
      setLogLoading(false);
    }
  };

  // XP progression details
  const level = user?.level || 1;
  const currentXP = user?.xp ? (user.xp % 1000) : 0;
  const maxXP = 1000;

  return (
    <Layout>
      {celebration && (
        <div
          role="status"
          className="fixed bottom-6 right-6 z-50 max-w-sm px-5 py-3 rounded-2xl bg-amber-50 border border-amber-200 shadow-lg text-amber-800 font-bold"
        >
          {celebration}{" "}
          <Link to="/challenges" className="underline">See challenges</Link>
        </div>
      )}


      <ShuffleHero
        username={user?.username}
        isGuest={isGuest}
        onLogWorkoutClick={() => {
          if (isGuest) {
            setIsLoginOpen(true);
            return;
          }
          setLogError("");
          setIsLogWorkoutOpen(true);
        }}
      />

      {/* Main column: the feed. Side column: progress and the AI tools. Stacks on phones. */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8 items-start mb-12">
        <div className="lg:col-span-2 min-w-0 space-y-6">

          {!isGuest && !user?.settings?.fitness_profile && (
            <Link
              to="/workout-routines"
              className="flex items-center gap-3 rounded-2xl border border-primary/20 bg-primary/5 px-5 py-4 text-sm font-semibold text-slate-700 hover:bg-primary/10 transition-colors"
            >
              <Sparkles className="w-5 h-5 text-primary shrink-0" />
              <span className="flex-1">Set up your fitness profile to get a personal AI workout plan.</span>
              <ArrowRight className="w-4 h-4 text-primary shrink-0" />
            </Link>
          )}

          {!isGuest && (
            <div className="w-full space-y-6">
              <motion.div
                animate={{
                  boxShadow: isPostFocused ? "0 10px 25px -5px rgba(0, 104, 249, 0.15)" : "0 1px 2px 0 rgba(0, 0, 0, 0.05)",
                }}
                className={`rounded-xl bg-white border transition-colors duration-200 ${isPostFocused ? "border-primary/30" : "border-slate-200"}`}
              >
                <CardContent className="p-4 flex gap-4">
                  <Avatar className="w-10 h-10 flex-shrink-0 border-2 border-transparent hover:border-primary transition-all cursor-pointer">
                    <AvatarFallback className="bg-primary/10 text-primary font-bold">
                      {user?.full_name ? user.full_name.charAt(0).toUpperCase() : "A"}
                    </AvatarFallback>
                  </Avatar>
                  <div className="flex-1">
                    <form onSubmit={handleCreatePost} className="space-y-4">
                      <div className="relative">
                        <Input
                          placeholder="Share your workout or ask the community..."
                          className="border-none shadow-none text-base focus-visible:ring-0 px-0 h-10 placeholder:text-slate-400 bg-transparent relative z-10"
                          value={postContent}
                          onChange={(e) => setPostContent(e.target.value)}
                          onFocus={() => setIsPostFocused(true)}
                          onBlur={() => setIsPostFocused(false)}
                        />
                        <motion.div
                          initial={false}
                          animate={{ width: isPostFocused || postContent ? "100%" : "0%" }}
                          className="absolute bottom-0 left-0 h-[2px] bg-primary/20 rounded-full origin-left"
                        />
                      </div>
                      <input
                        type="file"
                        ref={fileInputRef}
                        accept="image/png, image/jpeg, image/jpg"
                        style={{ display: "none" }}
                        onChange={handleFileChange}
                      />
                      <AnimatePresence>
                        {previewUrl && (
                          <motion.div
                            initial={{ opacity: 0, height: 0, marginTop: 0 }}
                            animate={{ opacity: 1, height: "auto", marginTop: 8 }}
                            exit={{ opacity: 0, height: 0, marginTop: 0 }}
                            className="relative rounded-xl overflow-hidden bg-slate-50 border border-slate-200 max-w-xs group"
                          >
                            <img src={previewUrl} alt="Preview" className="w-full h-auto object-cover max-h-48" />
                            <motion.button
                              whileHover={{ scale: 1.1 }}
                              whileTap={{ scale: 0.9 }}
                              type="button"
                              onClick={() => {
                                setSelectedFile(null);
                                setPreviewUrl(null);
                              }}
                              className="absolute top-2 right-2 bg-slate-900/60 hover:bg-slate-900/80 text-white rounded-full p-1.5 cursor-pointer backdrop-blur-sm transition-all"
                            >
                              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" />
                              </svg>
                            </motion.button>
                          </motion.div>
                        )}
                      </AnimatePresence>
                      <AnimatePresence>
                        {fileError && (
                          <motion.p
                            initial={{ opacity: 0, y: -5 }}
                            animate={{ opacity: 1, y: 0 }}
                            exit={{ opacity: 0, y: -5 }}
                            className="text-xs font-bold text-red-500 mt-1"
                          >
                            {fileError}
                          </motion.p>
                        )}
                      </AnimatePresence>

                      <motion.div
                        animate={{ paddingTop: (isPostFocused || postContent || previewUrl) ? 12 : 8 }}
                        className="flex justify-between items-center border-t border-slate-100 transition-all"
                      >
                        <div className="flex gap-2">
                          <motion.button
                            whileTap={{ scale: 0.95 }}
                            type="button"
                            className="flex items-center gap-2 px-3 py-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 rounded-full font-medium cursor-pointer transition-colors text-sm"
                            onClick={() => fileInputRef.current?.click()}
                          >
                            <ImageIcon className="w-4 h-4" />
                            Photo
                          </motion.button>
                          <motion.button
                            whileTap={{ scale: 0.95 }}
                            type="button"
                            className="flex items-center gap-2 px-3 py-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 rounded-full font-medium cursor-pointer transition-colors text-sm"
                            onClick={() => navigate("/workout-routines")}
                          >
                            <ListChecks className="w-4 h-4" />
                            Routine
                          </motion.button>
                        </div>
                        <motion.div
                          animate={{
                            scale: (postContent.trim() || selectedFile) ? 1 : 0.95,
                          }}
                        >
                          <Button
                            type="submit"
                            className={`rounded-full font-bold px-6 cursor-pointer transition-all duration-300 ${(postContent.trim() || selectedFile)
                              ? "bg-primary text-white shadow-md hover:shadow-lg hover:-translate-y-0.5"
                              : "bg-slate-100 text-slate-400"
                              }`}
                            disabled={postSubmitting || (!postContent.trim() && !selectedFile)}
                          >
                            {postSubmitting ? (
                              <div className="flex items-center gap-2">
                                <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                                Posting
                              </div>
                            ) : "Post"}
                          </Button>
                        </motion.div>
                      </motion.div>
                    </form>
                  </div>
                </CardContent>
              </motion.div>


              <div className="flex items-center justify-between pb-2">
                <h2 className="font-bold text-lg text-slate-900">Community Feed</h2>
                <button type="button" onClick={fetchFeed} className="text-sm font-semibold text-primary cursor-pointer hover:underline">Refresh</button>
              </div>

              <div>
                {feedLoading && posts.length === 0 ? (
                  <div className="space-y-4">
                    <PostSkeleton />
                    <PostSkeleton />
                    <PostSkeleton />
                  </div>
                ) : posts.length === 0 ? (
                  <Card className="border-slate-200 text-center py-12 bg-slate-50/50">
                    <div className="w-16 h-16 bg-slate-200 rounded-full flex items-center justify-center mx-auto mb-4 text-slate-400">
                      <Activity className="w-8 h-8" />
                    </div>
                    <h3 className="font-bold text-lg text-slate-900 mb-2">No feed posts yet</h3>
                    <p className="text-slate-500 font-medium mb-6">Create the very first post to start the conversation!</p>
                  </Card>
                ) : (
                  <PostCarousel
                    posts={posts.map(post => ({
                      id: post.id,
                      author: post.author.full_name || post.author.username,
                      authorId: post.author.id,
                      initials: post.author.full_name
                        ? post.author.full_name.charAt(0).toUpperCase()
                        : post.author.username.charAt(0).toUpperCase(),
                      timeAgo: formatTimeAgo(post.created_at),
                      content: post.content,
                      mediaUrl: post.media_url,
                      likes: post.likes_count,
                      comments: post.comments_count ?? 0,
                      isLiked: post.has_liked,
                    }))}
                    onLikeToggle={handleLikeToggle}
                    currentUserId={user?.id}
                    onDeletePost={handleDeletePost}
                    loop={false}
                  />
                )}
              </div>
            </div>
          )}
          {isGuest && (
            <div className="bg-white rounded-3xl border border-slate-200 p-8 text-center shadow-sm">
              <h2 className="font-bold text-lg text-slate-900 mb-2">See what other apes are lifting</h2>
              <p className="text-sm text-slate-500 font-medium mb-5">Sign in to read and post in the community feed.</p>
              <Button data-auth-cta onClick={() => setIsLoginOpen(true)} className="rounded-full font-bold px-6">Sign in</Button>
            </div>
          )}
        </div>

        <aside className="space-y-6 min-w-0">
          {!isGuest && (
            <ProgressCard streak={user?.current_streak || 0} level={level} currentXP={currentXP} maxXP={maxXP} />
          )}
          <LazySection minHeight={320}>
            <WorkoutGallery />
          </LazySection>
          <LazySection minHeight={320}>
            <ApeGallery />
          </LazySection>
        </aside>
      </div>

      {/* Coach: a small floating face in the bottom left corner. */}
      <CoachBuddy />

      {/* Log Workout Dialog */}
      <Dialog open={isLogWorkoutOpen} onOpenChange={setIsLogWorkoutOpen}>
        <DialogContent className="sm:rounded-3xl border-slate-200 max-w-md p-8 bg-white">
          <DialogHeader>
            <DialogTitle className="text-2xl font-black text-slate-900 tracking-tight">Log Today's Workout</DialogTitle>
            <DialogDescription className="text-slate-500 font-semibold mt-1">
              Check in daily to maintain your streak and earn +200 XP.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleLogWorkoutSubmit} className="space-y-4 mt-4">
            {logError && (
              <div className="p-3 text-sm font-bold text-red-600 bg-red-50 border border-red-100 rounded-xl">
                {logError}
              </div>
            )}
            <div className="space-y-2">
              <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Duration (Minutes)</label>
              <Input
                type="number"
                min="1"
                max="1439"
                value={duration}
                onChange={(e) => setDuration(e.target.value)}
                className="h-12 rounded-xl border-slate-200"
                required
              />
            </div>
            <div className="space-y-2">
              <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Intensity</label>
              <select
                value={intensity}
                onChange={(e) => setIntensity(e.target.value)}
                className="w-full h-12 rounded-xl border border-slate-200 px-3 bg-white text-sm font-semibold text-slate-700 focus:outline-none focus:ring-2 focus:ring-primary"
                required
              >
                <option value="Low">Low</option>
                <option value="Medium">Medium</option>
                <option value="High">High</option>
              </select>
            </div>
            <div className="space-y-2">
              <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Workout Notes (Optional)</label>
              <Input
                type="text"
                maxLength={140}
                placeholder="Leg day PR! Felt great."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="h-12 rounded-xl border-slate-200"
              />
            </div>
            <Button
              type="submit"
              className="w-full h-12 rounded-full font-bold shadow-lg shadow-primary/20 text-base cursor-pointer"
              disabled={logLoading}
            >
              {logLoading ? "Logging workout..." : "Log Workout & Earn XP"}
            </Button>
          </form>
        </DialogContent>
      </Dialog>
    </Layout>
  )
}
