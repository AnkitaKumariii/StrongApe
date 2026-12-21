import { useEffect, useState } from "react"
import { Layout } from "@/components/layout/Layout"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { Trophy, Users, Plus, CheckCircle2, Target, Sparkles } from "lucide-react"
import { api } from "@/lib/api"
import { ConfirmDialog } from "@/components/ui/confirm-dialog"
import { useAuth } from "@/context/AuthContext"

interface Challenge {
  id: number
  title: string
  description: string
  total_days: number
  xp_reward: number
  is_global: boolean
  /** Who made it; null for the built-in challenges. */
  creator_id: number | null
  created_at: string
  participant_count: number
}

interface UserChallenge {
  user_id: number
  challenge_id: number
  progress_days: number
  is_completed: boolean
  joined_at: string
  challenge: Challenge
}

// Same limits as the server (backend/app/schemas/challenge.py).
const MAX_ACTIVE = 5
const MIN_DAYS = 7
const MAX_DAYS = 365
const MAX_XP = 1000
const MAX_XP_PER_DAY = 20

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

function Participants({ count }: { count: number }) {
  return (
    <span className="flex items-center gap-1">
      <Users className="w-3.5 h-3.5" aria-hidden="true" />
      {count} {count === 1 ? "ape" : "apes"}
    </span>
  )
}

function ProgressBar({ value, max }: { value: number; max: number }) {
  const pct = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0
  return (
    <div
      className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuenow={value}
      aria-label={`${value} of ${max} days`}
    >
      <div className="h-full rounded-full bg-primary transition-all duration-500" style={{ width: `${pct}%` }} />
    </div>
  )
}

export function Challenges() {
  const { token, user, refreshProfile } = useAuth()
  const [active, setActive] = useState<UserChallenge[]>([])
  const [browse, setBrowse] = useState<Challenge[]>([])
  const [completed, setCompleted] = useState<UserChallenge[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState("")
  const [actionError, setActionError] = useState("")
  const [joiningId, setJoiningId] = useState<number | null>(null)
  const [pendingDelete, setPendingDelete] = useState<Challenge | null>(null)

  const [isCreateOpen, setIsCreateOpen] = useState(false)
  const [title, setTitle] = useState("")
  const [description, setDescription] = useState("")
  const [days, setDays] = useState("14")
  const [xp, setXp] = useState("200")
  const [createError, setCreateError] = useState("")
  const [creating, setCreating] = useState(false)

  const load = async () => {
    try {
      const [a, b, c] = await Promise.all([
        api.get<UserChallenge[]>("/api/challenges/active"),
        api.get<Challenge[]>("/api/challenges/browse"),
        api.get<UserChallenge[]>("/api/challenges/completed"),
      ])
      setActive(a)
      setBrowse(b)
      setCompleted(c)
      setLoadError("")
    } catch (err) {
      setLoadError(errorMessage(err, "Couldn't load challenges. Please try again."))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    // State is only set after the requests resolve, not synchronously.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (token) load()
  }, [token])

  const handleJoin = async (id: number) => {
    setActionError("")
    setJoiningId(id)
    try {
      await api.post(`/api/challenges/${id}/join`)
      await load()
    } catch (err) {
      setActionError(errorMessage(err, "Couldn't join this challenge."))
    } finally {
      setJoiningId(null)
    }
  }

  // Creators can delete their own challenge until someone else joins it.
  const canDelete = (ch: Challenge) =>
    !ch.is_global && user != null && ch.creator_id === user.id && ch.participant_count <= 1

  const handleDelete = async (id: number) => {
    setActionError("")
    try {
      await api.delete(`/api/challenges/${id}`)
      await load()
    } catch (err) {
      setActionError(errorMessage(err, "Couldn't delete this challenge."))
    }
  }

  const daysNum = parseInt(days, 10)
  const xpNum = parseInt(xp, 10)
  const maxXpForDays = Number.isFinite(daysNum) ? Math.min(MAX_XP, daysNum * MAX_XP_PER_DAY) : MAX_XP

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setCreateError("")
    if (title.trim().length < 3) return setCreateError("Title needs at least 3 characters.")
    if (description.trim().length < 10) return setCreateError("Description needs at least 10 characters.")
    if (!Number.isFinite(daysNum) || daysNum < MIN_DAYS || daysNum > MAX_DAYS)
      return setCreateError(`Length must be between ${MIN_DAYS} and ${MAX_DAYS} days.`)
    if (!Number.isFinite(xpNum) || xpNum < 0 || xpNum > maxXpForDays)
      return setCreateError(`XP reward can be 0 to ${maxXpForDays} for a ${daysNum}-day challenge.`)

    setCreating(true)
    try {
      const created = await api.post<Challenge>("/api/challenges", {
        title: title.trim(),
        description: description.trim(),
        total_days: daysNum,
        xp_reward: xpNum,
      })
      // Creating a challenge also joins it, which is what people expect.
      await api.post(`/api/challenges/${created.id}/join`).catch(() => undefined)
      setIsCreateOpen(false)
      setTitle("")
      setDescription("")
      await load()
      await refreshProfile()
    } catch (err) {
      setCreateError(errorMessage(err, "Couldn't create the challenge."))
    } finally {
      setCreating(false)
    }
  }

  const atLimit = active.length >= MAX_ACTIVE

  return (
    <Layout>
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-8">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
            <Target className="w-8 h-8 text-primary" aria-hidden="true" />
            Challenges
          </h1>
          <p className="text-slate-500 font-medium">
            Join a challenge, then log a workout each day. Every check-in counts toward your active challenges.
          </p>
        </div>
        <Button className="rounded-full font-bold gap-2 text-white" onClick={() => setIsCreateOpen(true)}>
          <Plus className="w-4 h-4" aria-hidden="true" /> Create challenge
        </Button>
      </div>

      {loadError && (
        <div role="alert" className="mb-6 p-3 rounded-xl bg-red-50 border border-red-100 text-red-600 text-sm font-bold flex items-center justify-between gap-3">
          {loadError}
          <Button size="sm" variant="outline" onClick={load}>Retry</Button>
        </div>
      )}
      {actionError && (
        <div role="alert" className="mb-6 p-3 rounded-xl bg-red-50 border border-red-100 text-red-600 text-sm font-bold">
          {actionError}
        </div>
      )}

      {loading && token ? (
        <div className="text-center py-12 text-slate-400 font-medium">Loading challenges...</div>
      ) : (
        <div className="space-y-10">
          {/* Active */}
          <section aria-labelledby="active-heading">
            <h2 id="active-heading" className="text-lg font-black text-slate-900 mb-4">
              Your active challenges <span className="text-slate-400 font-bold">({active.length}/{MAX_ACTIVE})</span>
            </h2>
            {active.length === 0 ? (
              <Card className="border-slate-200 bg-slate-50/50">
                <CardContent className="p-6 text-center text-slate-500 font-medium">
                  You haven't joined a challenge yet. Pick one below to get started.
                </CardContent>
              </Card>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {active.map((uc) => (
                  <Card key={uc.challenge_id} className="border-slate-200">
                    <CardContent className="p-5 space-y-3">
                      <div className="flex items-start justify-between gap-3">
                        <h3 className="font-bold text-slate-900">{uc.challenge.title}</h3>
                        <span className="shrink-0 text-xs font-black text-primary bg-primary/10 px-2 py-1 rounded-full">
                          +{uc.challenge.xp_reward} XP
                        </span>
                      </div>
                      <p className="text-sm text-slate-500">{uc.challenge.description}</p>
                      <ProgressBar value={uc.progress_days} max={uc.challenge.total_days} />
                      <div className="flex justify-between text-xs font-semibold text-slate-500">
                        <span>
                          {uc.progress_days} / {uc.challenge.total_days} days
                        </span>
                        <Participants count={uc.challenge.participant_count} />
                      </div>
                      {canDelete(uc.challenge) && (
                        <div className="flex justify-end">
                          <Button
                            size="sm"
                            variant="ghost"
                            className="rounded-full text-red-600 hover:text-red-700 hover:bg-red-50"
                            onClick={() => setPendingDelete(uc.challenge)}
                          >
                            Delete challenge
                          </Button>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                ))}
              </div>
            )}
          </section>

          {/* Browse */}
          <section aria-labelledby="browse-heading">
            <h2 id="browse-heading" className="text-lg font-black text-slate-900 mb-4">Find a challenge</h2>
            {atLimit && (
              <p className="mb-3 text-sm font-semibold text-amber-600">
                You're in {MAX_ACTIVE} challenges, the most at once. Finish one to join another.
              </p>
            )}
            {browse.length === 0 ? (
              <Card className="border-slate-200 bg-slate-50/50">
                <CardContent className="p-6 text-center text-slate-500 font-medium">
                  You've joined every challenge. Create a new one for others to join!
                </CardContent>
              </Card>
            ) : (
              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                {browse.map((ch) => (
                  <Card key={ch.id} className="border-slate-200 flex flex-col">
                    <CardContent className="p-5 flex flex-col gap-3 flex-1">
                      <div className="flex items-start justify-between gap-3">
                        <h3 className="font-bold text-slate-900">{ch.title}</h3>
                        {ch.is_global && (
                          <span className="shrink-0 flex items-center gap-1 text-[10px] font-black uppercase tracking-wider text-amber-600 bg-amber-50 px-2 py-1 rounded-full">
                            <Sparkles className="w-3 h-3" aria-hidden="true" /> Official
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-slate-500 flex-1">{ch.description}</p>
                      <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs font-semibold text-slate-500">
                        <span>{ch.total_days} days</span>
                        <span className="text-primary font-black">+{ch.xp_reward} XP</span>
                        <Participants count={ch.participant_count} />
                      </div>
                      <Button
                        className="rounded-full font-bold w-full text-white"
                        disabled={atLimit || joiningId === ch.id}
                        onClick={() => handleJoin(ch.id)}
                      >
                        {joiningId === ch.id ? "Joining…" : "Join challenge"}
                      </Button>
                    </CardContent>
                  </Card>
                ))}
              </div>
            )}
          </section>

          {/* Completed */}
          {completed.length > 0 && (
            <section aria-labelledby="completed-heading">
              <h2 id="completed-heading" className="text-lg font-black text-slate-900 mb-4 flex items-center gap-2">
                <Trophy className="w-5 h-5 text-amber-500" aria-hidden="true" /> Completed
              </h2>
              <div className="flex flex-wrap gap-3">
                {completed.map((uc) => (
                  <div
                    key={uc.challenge_id}
                    className="flex items-center gap-2 px-4 py-2 rounded-full bg-amber-50 border border-amber-200 text-sm font-bold text-amber-800"
                  >
                    <CheckCircle2 className="w-4 h-4" aria-hidden="true" />
                    {uc.challenge.title}
                    <span className="text-amber-600">+{uc.challenge.xp_reward} XP</span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}

      <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
        <DialogContent className="sm:rounded-3xl max-w-md p-8 max-h-[90dvh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="text-2xl font-black">Create a challenge</DialogTitle>
            <DialogDescription>
              Others can join it too. Progress counts days with a logged workout after joining.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreate} className="space-y-4 mt-2" noValidate>
            {createError && (
              <div role="alert" className="p-3 text-sm font-bold text-red-600 bg-red-50 border border-red-100 rounded-xl">
                {createError}
              </div>
            )}
            <div>
              <label htmlFor="ch-title" className="block text-xs font-bold text-slate-600 mb-1">Title</label>
              <Input id="ch-title" value={title} maxLength={150} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div>
              <label htmlFor="ch-desc" className="block text-xs font-bold text-slate-600 mb-1">Description</label>
              <textarea
                id="ch-desc"
                value={description}
                maxLength={1000}
                rows={3}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="ch-days" className="block text-xs font-bold text-slate-600 mb-1">Days ({MIN_DAYS}–{MAX_DAYS})</label>
                <Input id="ch-days" type="number" min={MIN_DAYS} max={MAX_DAYS} value={days} onChange={(e) => setDays(e.target.value)} />
              </div>
              <div>
                <label htmlFor="ch-xp" className="block text-xs font-bold text-slate-600 mb-1">XP reward (max {maxXpForDays})</label>
                <Input id="ch-xp" type="number" min={0} max={maxXpForDays} value={xp} onChange={(e) => setXp(e.target.value)} />
              </div>
            </div>
            <Button type="submit" className="w-full rounded-full font-bold text-white" disabled={creating}>
              {creating ? "Creating…" : "Create and join"}
            </Button>
          </form>
        </DialogContent>
      </Dialog>
      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open) setPendingDelete(null)
        }}
        title="Delete this challenge?"
        description={pendingDelete ? `"${pendingDelete.title}" and your progress in it will be removed.` : undefined}
        onConfirm={async () => {
          if (pendingDelete) await handleDelete(pendingDelete.id)
        }}
      />
    </Layout>
  )
}
