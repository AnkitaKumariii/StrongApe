import { lazy, Suspense } from "react"
import { BrowserRouter as Router, Routes, Route, Navigate } from "react-router-dom"
import { MotionConfig } from "framer-motion"
import { Dashboard } from "@/pages/Dashboard"
import { ErrorBoundary } from "@/components/ErrorBoundary"

// Only the homepage (Dashboard) is in the main bundle; other pages load on demand.
const Communities = lazy(() => import("@/pages/Communities").then((m) => ({ default: m.Communities })))
const Nearby = lazy(() => import("@/pages/Nearby").then((m) => ({ default: m.Nearby })))
const Profile = lazy(() => import("@/pages/Profile").then((m) => ({ default: m.Profile })))
const Messages = lazy(() => import("@/pages/Messages").then((m) => ({ default: m.Messages })))
const Challenges = lazy(() => import("@/pages/Challenges").then((m) => ({ default: m.Challenges })))
const PostPage = lazy(() => import("@/pages/PostPage").then((m) => ({ default: m.PostPage })))
const Leaderboard = lazy(() => import("@/pages/Leaderboard").then((m) => ({ default: m.Leaderboard })))
const FoodScanner = lazy(() => import("@/pages/FoodScanner").then((m) => ({ default: m.FoodScanner })))
const Coach = lazy(() => import("@/pages/Coach").then((m) => ({ default: m.Coach })))
const WorkoutRoutines = lazy(() =>
  import("@/pages/WorkoutRoutines").then((m) => ({ default: m.WorkoutRoutines }))
)

function PageFallback() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950">
      <div className="w-10 h-10 border-4 border-primary border-t-transparent rounded-full animate-spin" />
    </div>
  )
}

function App() {
  return (
    // reducedMotion="user": framer-motion skips movement when the system asks for less motion.
    <MotionConfig reducedMotion="user">
    <Router>
      <ErrorBoundary>
      <Suspense fallback={<PageFallback />}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/communities" element={<Communities />} />
          <Route path="/nearby" element={<Nearby />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/messages" element={<Messages />} />
          <Route path="/leaderboard" element={<Leaderboard />} />
          <Route path="/challenges" element={<Challenges />} />
          <Route path="/posts/:id" element={<PostPage />} />
          <Route path="/food-scanner" element={<FoodScanner />} />
          <Route path="/workout-routines" element={<WorkoutRoutines />} />
          <Route path="/coach" element={<Coach />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
      </ErrorBoundary>
    </Router>
    </MotionConfig>
  )
}

export default App
