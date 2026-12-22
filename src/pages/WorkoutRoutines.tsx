import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { Layout } from "@/components/layout/Layout"
import { Button } from "@/components/ui/button"
import TextType from "@/components/ui/TextType"
import { Card, CardContent } from "@/components/ui/card"
import { CanvasText } from "@/components/ui/canvas-text"
import { api } from "@/lib/api"
import { useAuth } from "@/context/AuthContext"
import { FitnessProfileSetup } from "@/components/domain/FitnessProfileSetup"
import {
  Dumbbell,
  Loader2,
  AlertCircle,
  Sparkles,
  ChevronDown,
  ChevronUp,
} from "lucide-react"

interface Exercise {
  name: string
  sets: number
  reps: string
  rest: string
}

interface WorkoutSegment {
  motto: string
  exercises: Exercise[]
  duration: string
}

interface DailyWorkout {
  day: string
  focus: string
  warm_up: WorkoutSegment
  main_routine: WorkoutSegment
  cool_down: WorkoutSegment
}

interface SavedWorkoutPlan {
  workout_plan: DailyWorkout[]
  source: "generated" | "coach"
  note: string | null
}

interface WorkoutRoutinesResponse {
  success: boolean
  workout_plan: DailyWorkout[]
  error?: string
}

function ExerciseList({ exercises, showSets }: { exercises: Exercise[]; showSets?: boolean }) {
  return (
    <ul className="space-y-3">
      {exercises.map((exercise, index) => (
        <li
          key={`${exercise.name}-${index}`}
          className="bg-slate-50 border border-slate-100 rounded-xl p-4"
        >
          <p className="font-bold text-slate-900">{exercise.name}</p>
          {showSets && (
            <p className="text-xs font-semibold text-primary mt-1">
              {exercise.sets} sets × {exercise.reps} reps · Rest {exercise.rest}
            </p>
          )}
        </li>
      ))}
    </ul>
  )
}

function WorkoutDayCard({ workout }: { workout: DailyWorkout }) {
  const [expanded, setExpanded] = useState(true)

  return (
    <Card className="border-slate-200 shadow-sm overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="w-full flex items-center justify-between p-6 text-left hover:bg-slate-50/50 transition-colors cursor-pointer"
      >
        <div className="flex items-center gap-4">
          <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20">
            <Dumbbell className="w-5 h-5 text-primary" />
          </div>
          <div>
            <h3 className="text-lg font-bold text-slate-900">{workout.day}</h3>
            <p className="text-sm text-slate-500 font-medium">{workout.focus}</p>
          </div>
        </div>
        {expanded ? (
          <ChevronUp className="w-5 h-5 text-slate-400" />
        ) : (
          <ChevronDown className="w-5 h-5 text-slate-400" />
        )}
      </button>

      {expanded && (
        <CardContent className="px-6 pb-6 pt-0 space-y-6">
          {[
            { title: "Warm-up", segment: workout.warm_up, showSets: false },
            { title: "Main Routine", segment: workout.main_routine, showSets: true },
            { title: "Cool-down", segment: workout.cool_down, showSets: false },
          ].map(({ title, segment, showSets }) => (
            <div key={title}>
              <div className="flex items-center justify-between mb-3">
                <h4 className="text-sm font-bold uppercase tracking-wider text-slate-500">{title}</h4>
                <span className="text-xs font-semibold text-slate-400">{segment.duration}</span>
              </div>
              <p className="text-sm text-primary font-medium italic mb-3">{segment.motto}</p>
              <ExerciseList exercises={segment.exercises} showSets={showSets} />
            </div>
          ))}
        </CardContent>
      )}
    </Card>
  )
}

export function WorkoutRoutines() {
  const { user, setIsLoginOpen } = useAuth()
  const isGuest = !user || user.id === 0
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [workoutPlan, setWorkoutPlan] = useState<DailyWorkout[] | null>(null)
  // Why the AI coach last changed the plan, if it did.
  const [coachNote, setCoachNote] = useState<string | null>(null)

  // Show the saved plan (generated here, or changed by the AI coach).
  useEffect(() => {
    if (isGuest) return
    let cancelled = false
    api
      .get<SavedWorkoutPlan | null>("/api/workout-routines/latest")
      .then((saved) => {
        if (cancelled || !saved?.workout_plan?.length) return
        setWorkoutPlan((current) => current ?? saved.workout_plan)
        setCoachNote(saved.source === "coach" ? saved.note : null)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [isGuest, user?.id])

  const fitnessProfile = user?.settings?.fitness_profile
  const hasProfile =
    fitnessProfile?.primaryGoal &&
    fitnessProfile?.weight &&
    fitnessProfile?.height &&
    fitnessProfile?.eatingStyle &&
    fitnessProfile?.caffeine &&
    fitnessProfile?.sugar

  const handleGenerate = async () => {
    setError(null)
    setLoading(true)

    try {
      const result = await api.post<WorkoutRoutinesResponse>("/api/workout-routines/generate")

      if (!result.success || !result.workout_plan?.length) {
        setError(result.error || "Failed to generate workout plan.")
        return
      }

      setWorkoutPlan(result.workout_plan)
      setCoachNote(null)
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Failed to generate workout plan."
      setError(message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <Layout>
      <div className="max-w-3xl mx-auto px-4 py-8">
        <div className="text-center mb-10">
          <h1 className="group relative text-4xl md:text-5xl font-extrabold tracking-tight mb-4 text-slate-900">
            AI{" "}
            <CanvasText
              text="Workout Routines"
              backgroundClassName="bg-slate-900"
              colors={[
                "rgba(0, 104, 249, 1)",
                "rgba(0, 104, 249, 0.9)",
                "rgba(0, 104, 249, 0.8)",
                "rgba(0, 104, 249, 0.7)",
                "rgba(0, 104, 249, 0.6)",
                "rgba(0, 104, 249, 0.5)",
                "rgba(0, 104, 249, 0.4)",
                "rgba(0, 104, 249, 0.3)",
                "rgba(0, 104, 249, 0.2)",
                "rgba(0, 104, 249, 0.1)",
              ]}
              lineGap={4}
              animationDuration={20}
            />
          </h1>
          <TextType
            as="p"
            className="text-slate-500 text-base md:text-lg font-medium leading-relaxed justify-center"
            text="Get a personalized 3-day workout plan built from your fitness profile and goals."
            typingSpeed={30}
            loop={false}
            showCursor={false}
          />
        </div>

        {/* The fitness profile form lives here (it used to sit on the homepage). */}
        {isGuest ? (
          // Saving a profile needs an account, so guests get a sign-in prompt
          // instead of a form that fails with "Not authenticated" at the end.
          <Card className="border-slate-200 shadow-sm mb-6">
            <CardContent className="p-6 md:p-8 text-center">
              <h2 className="text-xl font-bold text-slate-900">Sign in to get your plan</h2>
              <p className="text-slate-500 text-sm font-medium mt-1">
                Your workout plan is built from your fitness profile, which is saved to your account.
              </p>
              <Button data-auth-cta className="mt-6 rounded-full font-bold px-8" onClick={() => setIsLoginOpen(true)}>
                Sign in
              </Button>
            </CardContent>
          </Card>
        ) : (
          <FitnessProfileSetup />
        )}

        {!isGuest && hasProfile && (
          <>
            <Card className="border-slate-200 shadow-sm mb-6">
              <CardContent className="p-6 md:p-8">
                <h2 className="text-xl font-bold text-slate-900">Your AI workout plan</h2>
                <p className="text-slate-500 text-sm font-medium mt-1">
                  Built from the fitness profile above. Edit the profile any time to change it.
                </p>
                <Button
                  onClick={handleGenerate}
                  disabled={loading}
                  className="w-full mt-6 rounded-full font-bold shadow-lg shadow-primary/20 h-12 gap-2"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      Generating your plan...
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-4 h-4" />
                      Generate Workout Plan
                    </>
                  )}
                </Button>
              </CardContent>
            </Card>

            {loading && (
              <div className="flex flex-col items-center justify-center py-12 gap-3">
                <Loader2 className="w-8 h-8 text-primary animate-spin" />
                <p className="text-slate-500 font-medium text-sm">
                  Building your personalized 3-day routine with StrongApe...
                </p>
              </div>
            )}

            {error && (
              <div className="p-4 rounded-xl bg-red-50 border border-red-100 flex items-start gap-3">
                <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
                <p className="text-sm font-medium text-red-600">{error}</p>
              </div>
            )}

          </>
        )}

        {!isGuest && workoutPlan && !loading && (
              <div className="space-y-4 mt-6">
                <h2 className="text-lg font-bold text-slate-900">Your {workoutPlan.length}-Day Plan</h2>
                {coachNote && (
                  <p className="text-sm font-medium text-slate-600 bg-primary/5 border border-primary/20 rounded-xl p-3">
                    Updated by your <Link to="/coach" className="text-primary font-bold underline">AI Coach</Link>: {coachNote}
                  </p>
                )}
                {workoutPlan.map((day) => (
                  <WorkoutDayCard key={day.day} workout={day} />
                ))}
                {hasProfile && (
                  <div className="flex justify-center pt-4">
                    <Button
                      variant="outline"
                      onClick={handleGenerate}
                      disabled={loading}
                      className="rounded-full font-bold"
                    >
                      Regenerate Plan
                    </Button>
                  </div>
                )}
              </div>
        )}
      </div>
    </Layout>
  )
}
