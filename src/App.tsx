import { lazy, Suspense } from "react"
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from "react-router-dom"
import { MotionConfig } from "framer-motion"
import { Dashboard } from "@/pages/Dashboard"
import { ErrorBoundary } from "@/components/ErrorBoundary"
import { useAuth } from "@/context/AuthContext"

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

function AppRoutes() {
  const location = useLocation()
  const { user } = useAuth()
  // Pages are keyed on the signed-in account: signing out, an expired token or a
  // different sign-in in the same tab starts every page fresh, so nobody sees the
  // previous person's chats, plans or lists, and open chat sockets close.
  const accountKey = user ? String(user.id) : "loading"
  return (
    // Keyed on the path so a crash on one page doesn't stick when you navigate away.
    <ErrorBoundary key={location.pathname}>
      <Suspense fallback={<PageFallback />}>
        <Routes key={accountKey}>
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
  )
}

function App() {
  return (
    // reducedMotion="user": framer-motion skips movement when the system asks for less motion.
    <MotionConfig reducedMotion="user">
      <Router>
        <AppRoutes />
      </Router>
    </MotionConfig>
  )
}

export default App
