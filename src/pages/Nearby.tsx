import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { Building2, Dumbbell, Flame, LocateFixed, MapPin, MessageSquare, Plus, Search, ShieldCheck, Users } from "lucide-react"
import { Layout } from "@/components/layout/Layout"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { useAuth } from "@/context/AuthContext"
import { api, errorMessage } from "@/lib/api"
import { useLoader } from "@/lib/useLoader"

interface Gym {
  id: number
  name: string
  area: string
  city: string
  address: string | null
  member_count: number
  distance_km: number | null
  is_mine: boolean
}

interface GymMember {
  id: number
  username: string
  full_name: string
  avatar_url: string | null
  level: number
  xp: number
  current_streak: number
  gym_name: string | null
  is_me: boolean
  /** Example athlete from the demo data. Can't be messaged. */
  is_demo: boolean
}

interface GymDetail extends Gym {
  members: GymMember[]
  members_hidden?: boolean
}

interface Position {
  lat: number
  lon: number
}

const initial = (m: { full_name: string; username: string }) =>
  (m.full_name || m.username).charAt(0).toUpperCase()

const gymPlace = (g: Gym) => [g.area, g.city].filter(Boolean).join(", ")

export function Nearby() {
  const { user, token, refreshProfile, setIsLoginOpen } = useAuth()
  const navigate = useNavigate()
  const signedIn = !!token && !!user && user.id !== 0

  const [search, setSearch] = useState("")
  const [query, setQuery] = useState("")
  const [city, setCity] = useState("")
  const [position, setPosition] = useState<Position | null>(null)
  const [locating, setLocating] = useState(false)
  const [notice, setNotice] = useState("")

  const [openGymId, setOpenGymId] = useState<number | null>(null)
  const [profile, setProfile] = useState<GymMember | null>(null)
  const [savingGym, setSavingGym] = useState<number | "leave" | null>(null)

  const [addOpen, setAddOpen] = useState(false)
  const [newName, setNewName] = useState("")
  const [newArea, setNewArea] = useState("")
  const [newCity, setNewCity] = useState("")
  const [addError, setAddError] = useState("")
  const [adding, setAdding] = useState(false)

  const params = new URLSearchParams()
  if (query) params.set("q", query)
  if (city) params.set("city", city)
  if (position) {
    params.set("lat", String(position.lat))
    params.set("lon", String(position.lon))
  }
  const gymsPath = `/api/gyms?${params.toString()}`

  const { data: cities } = useLoader<string[]>(
    signedIn ? `gym-cities:${token}` : null,
    () => api.get<string[]>("/api/gyms/cities"),
    [],
  )
  const { data: gyms, loading: gymsLoading, reload: reloadGyms } = useLoader<Gym[]>(
    signedIn ? `gyms:${gymsPath}:${user?.gym_id ?? "none"}:${token}` : null,
    () => api.get<Gym[]>(gymsPath),
    [],
  )
  const { data: loadedOpenGym, loading: openGymLoading } = useLoader<GymDetail | null>(
    signedIn && openGymId !== null ? `gym:${openGymId}:${user?.gym_id ?? "none"}:${token}` : null,
    () => api.get<GymDetail>(`/api/gyms/${openGymId}`),
    null,
  )
  const { data: loadedMyGym } = useLoader<GymDetail | null>(
    signedIn && user?.gym_id ? `my-gym:${user.gym_id}:${token}` : null,
    () => api.get<GymDetail>(`/api/gyms/${user?.gym_id}`),
    null,
  )
  // The loader keeps the last result while the next one loads (or if it fails), so only
  // trust it when it is for the gym we asked for. Otherwise the dialog or "Your gym" card
  // would show the previous gym, and "This is my gym" would join the wrong one.
  const openGym = loadedOpenGym && loadedOpenGym.id === openGymId ? loadedOpenGym : null
  const myGym = loadedMyGym && loadedMyGym.id === user?.gym_id ? loadedMyGym : null

  const sortByDistance = () => {
    setNotice("")
    if (!("geolocation" in navigator)) {
      setNotice("Your browser can't share a position. Pick a city instead.")
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        // Rounded to about 1 km and only used to sort this list. Never saved.
        setPosition({
          lat: Math.round(pos.coords.latitude * 100) / 100,
          lon: Math.round(pos.coords.longitude * 100) / 100,
        })
        setCity("")
        setLocating(false)
      },
      () => {
        setNotice("Couldn't get your position. Pick a city instead.")
        setLocating(false)
      },
      { enableHighAccuracy: false, maximumAge: 10 * 60 * 1000, timeout: 10000 },
    )
  }

  const chooseGym = async (gymId: number | null) => {
    setNotice("")
    setSavingGym(gymId ?? "leave")
    try {
      await api.put("/api/users/me/gym", { gym_id: gymId })
      await refreshProfile()
    } catch (err) {
      setNotice(errorMessage(err, "Couldn't save your gym."))
    } finally {
      setSavingGym(null)
    }
  }

  const addGym = async (e: React.FormEvent) => {
    e.preventDefault()
    setAddError("")
    setAdding(true)
    try {
      const gym = await api.post<Gym>("/api/gyms", { name: newName, area: newArea, city: newCity })
      await api.put("/api/users/me/gym", { gym_id: gym.id })
      await refreshProfile()
      reloadGyms()
      setAddOpen(false)
      setNewName("")
      setNewArea("")
      setNewCity("")
    } catch (err) {
      setAddError(errorMessage(err, "Couldn't add the gym."))
    } finally {
      setAdding(false)
    }
  }

  const message = (m: GymMember) => navigate(`/messages?with=${m.id}`)

  if (!signedIn) {
    return (
      <Layout>
        <Header />
        <Card className="border-slate-200 text-center py-12 max-w-xl mx-auto p-6 rounded-3xl">
          <Building2 className="w-10 h-10 text-primary mx-auto mb-4" aria-hidden="true" />
          <h2 className="font-bold text-lg text-slate-900 mb-2">Sign in to find apes at your gym</h2>
          <p className="text-slate-500 font-medium mb-6">Pick the gym you train at and see who else from StrongApe goes there.</p>
          <Button data-auth-cta className="rounded-full font-bold px-8" onClick={() => setIsLoginOpen(true)}>Sign in</Button>
        </Card>
      </Layout>
    )
  }

  const mates = (myGym?.members ?? []).filter((m) => !m.is_me)

  return (
    <Layout>
      <Header />

      {/* Your gym */}
      <Card className="border-slate-200 p-6 rounded-3xl mb-8">
        {user?.gym_id ? (
          <div className="flex flex-col gap-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="flex items-center gap-4 min-w-0">
                <div className="w-12 h-12 rounded-2xl bg-primary/10 text-primary flex items-center justify-center shrink-0">
                  <Dumbbell className="w-6 h-6" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-bold uppercase tracking-wider text-slate-500">Your gym</div>
                  <div className="text-lg font-black text-slate-900 truncate">{myGym?.name ?? user.gym_name}</div>
                  {myGym && <div className="text-sm text-slate-500 font-medium">{gymPlace(myGym)}</div>}
                </div>
              </div>
              <div className="flex gap-2">
                <Button variant="outline" className="rounded-full font-bold" onClick={() => setOpenGymId(user.gym_id)}>
                  <Users className="w-4 h-4 mr-2" aria-hidden="true" /> All members
                </Button>
                <Button
                  variant="ghost"
                  className="rounded-full font-bold text-slate-500"
                  disabled={savingGym !== null}
                  onClick={() => chooseGym(null)}
                >
                  {savingGym === "leave" ? "Leaving..." : "Leave"}
                </Button>
              </div>
            </div>
            {mates.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {mates.slice(0, 6).map((m) => (
                  <MemberRow key={m.id} member={m} onOpen={() => setProfile(m)} onMessage={m.is_demo ? undefined : () => message(m)} />
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-500 font-medium">
                {myGym ? "Nobody else from StrongApe has picked this gym yet. Invite your gym friends!" : "Loading members..."}
              </p>
            )}
          </div>
        ) : (
          <div className="flex items-start gap-4">
            <div className="w-12 h-12 rounded-2xl bg-primary/10 text-primary flex items-center justify-center shrink-0">
              <MapPin className="w-6 h-6" aria-hidden="true" />
            </div>
            <div>
              <div className="text-lg font-black text-slate-900">Pick the gym you train at</div>
              <p className="text-sm text-slate-500 font-medium">
                Find it below and tap "This is my gym". People at the same gym can then find and message you.
              </p>
            </div>
          </div>
        )}
      </Card>

      {/* Gym finder */}
      <div className="flex flex-col gap-3 mb-6">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-xl font-extrabold text-slate-900">Gyms</h2>
          <Button variant="outline" size="sm" className="rounded-full font-bold gap-1" onClick={() => setAddOpen(true)}>
            <Plus className="w-4 h-4" aria-hidden="true" /> Add a gym
          </Button>
        </div>
        <form
          className="flex flex-col sm:flex-row gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            setQuery(search.trim())
          }}
        >
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <Input
              aria-label="Search gyms"
              placeholder="Search by gym name or area"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onBlur={() => setQuery(search.trim())}
              className="h-11 rounded-full pl-9 border-slate-200"
            />
          </div>
          <select
            aria-label="City"
            value={city}
            onChange={(e) => {
              setCity(e.target.value)
              setPosition(null)
            }}
            className="h-11 rounded-full border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-700"
          >
            <option value="">All cities</option>
            {cities.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <Button
            type="button"
            variant={position ? "default" : "outline"}
            className="h-11 rounded-full font-bold gap-2"
            onClick={position ? () => setPosition(null) : sortByDistance}
            disabled={locating}
          >
            <LocateFixed className="w-4 h-4" aria-hidden="true" />
            {locating ? "Locating..." : position ? "Sorted by distance" : "Closest first"}
          </Button>
        </form>
        <p className="text-xs text-slate-500 font-medium flex items-center gap-1">
          <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />
          "Closest first" uses your position once to sort this list. It is never saved or shown to anyone.
        </p>
        {notice && <p role="alert" className="text-sm font-bold text-red-600">{notice}</p>}
      </div>

      {gymsLoading ? (
        <div className="text-center py-12 text-slate-400 font-medium">Loading gyms...</div>
      ) : gyms.length === 0 ? (
        <Card className="border-slate-200 text-center py-10 max-w-xl mx-auto p-6 rounded-3xl">
          <h3 className="font-bold text-lg text-slate-900 mb-2">No gyms found</h3>
          <p className="text-slate-500 font-medium mb-6">Can't see yours? Add it and be the first ape there.</p>
          <Button className="rounded-full font-bold px-8" onClick={() => setAddOpen(true)}>Add your gym</Button>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {gyms.map((g) => (
            <Card key={g.id} className="border-slate-200 p-5 rounded-2xl flex flex-col gap-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="font-bold text-slate-900 truncate">{g.name}</div>
                  <div className="text-sm text-slate-500 font-medium truncate">{gymPlace(g)}</div>
                </div>
                {g.distance_km !== null && (
                  <span className="text-xs font-bold text-slate-500 shrink-0">{g.distance_km} km</span>
                )}
              </div>
              <div className="text-sm font-semibold text-slate-600 flex items-center gap-1.5">
                <Users className="w-4 h-4" aria-hidden="true" />
                {g.member_count === 1 ? "1 ape trains here" : `${g.member_count} apes train here`}
              </div>
              <div className="flex gap-2 mt-auto">
                <Button variant="outline" size="sm" className="rounded-full font-bold flex-1" onClick={() => setOpenGymId(g.id)}>
                  See apes
                </Button>
                {g.is_mine ? (
                  <span className="flex-1 h-8 rounded-full bg-primary/10 text-primary text-xs font-bold inline-flex items-center justify-center">
                    Your gym
                  </span>
                ) : (
                  <Button size="sm" className="rounded-full font-bold flex-1" disabled={savingGym !== null} onClick={() => chooseGym(g.id)}>
                    {savingGym === g.id ? "Saving..." : "This is my gym"}
                  </Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Members of one gym */}
      <Dialog open={openGymId !== null} onOpenChange={(open) => !open && setOpenGymId(null)}>
        <DialogContent className="sm:rounded-3xl max-w-lg p-6 max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="text-xl font-black">{openGym?.name ?? "Gym"}</DialogTitle>
            <DialogDescription>
              {openGym ? `${gymPlace(openGym)} · ${openGym.member_count} on StrongApe` : "Loading..."}
            </DialogDescription>
          </DialogHeader>
          {openGymLoading || !openGym ? (
            <div className="py-8 text-center text-slate-400 font-medium">Loading members...</div>
          ) : openGym?.members_hidden ? (
            <div className="py-6 text-center text-slate-500 font-medium">
              {openGym.member_count > 0
                ? "Pick this as your gym to see who trains here."
                : "Nobody from StrongApe has picked this gym yet."}
            </div>
          ) : openGym && openGym.members.length > 0 ? (
            <div className="flex flex-col gap-2">
              {openGym.members.map((m) => (
                <MemberRow key={m.id} member={m} onOpen={() => setProfile(m)} onMessage={m.is_me || m.is_demo ? undefined : () => message(m)} />
              ))}
            </div>
          ) : (
            <div className="py-6 text-center text-slate-500 font-medium">Nobody from StrongApe has picked this gym yet.</div>
          )}
          {openGym && !openGym.is_mine && (
            <Button className="w-full rounded-full font-bold mt-2" disabled={savingGym !== null} onClick={() => chooseGym(openGym.id)}>
              {savingGym === openGym.id ? "Saving..." : "This is my gym"}
            </Button>
          )}
        </DialogContent>
      </Dialog>

      {/* One person's profile */}
      <Dialog open={profile !== null} onOpenChange={(open) => !open && setProfile(null)}>
        <DialogContent className="sm:rounded-3xl max-w-sm p-6">
          {profile && (
            <>
              <DialogHeader className="items-center text-center">
                <Avatar className="w-20 h-20 mb-2">
                  {profile.avatar_url && <AvatarImage src={profile.avatar_url} alt="" />}
                  <AvatarFallback className="bg-primary text-white text-2xl font-black">{initial(profile)}</AvatarFallback>
                </Avatar>
                <DialogTitle className="text-xl font-black">{profile.full_name || profile.username}</DialogTitle>
                <DialogDescription>@{profile.username}</DialogDescription>
              </DialogHeader>
              <div className="grid grid-cols-3 gap-2 text-center my-2">
                <Stat label="Level" value={profile.level} />
                <Stat label="XP" value={profile.xp.toLocaleString()} />
                <Stat label="Streak" value={`${profile.current_streak}d`} />
              </div>
              {profile.gym_name && (
                <div className="text-sm text-slate-600 font-semibold flex items-center justify-center gap-1.5">
                  <Dumbbell className="w-4 h-4" aria-hidden="true" /> {profile.gym_name}
                </div>
              )}
              {profile.is_demo && (
                <p className="text-xs text-slate-500 font-medium text-center">
                  This is an example profile to show how StrongApe looks. It can't receive messages.
                </p>
              )}
              {!profile.is_me && !profile.is_demo && (
                <Button className="w-full rounded-full font-bold mt-2 gap-2" onClick={() => message(profile)}>
                  <MessageSquare className="w-4 h-4" aria-hidden="true" /> Message {(profile.full_name || profile.username).split(" ")[0]}
                </Button>
              )}
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* Add a gym */}
      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent className="sm:rounded-3xl max-w-md p-6">
          <DialogHeader>
            <DialogTitle className="text-xl font-black">Add your gym</DialogTitle>
            <DialogDescription>It's added to the list and set as your gym.</DialogDescription>
          </DialogHeader>
          <form onSubmit={addGym} className="flex flex-col gap-3 mt-2">
            {addError && <p role="alert" className="text-sm font-bold text-red-600">{addError}</p>}
            <label className="flex flex-col gap-1">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">Gym name</span>
              <Input required minLength={2} maxLength={80} value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Iron Paradise" className="h-11 rounded-xl border-slate-200" />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">Area</span>
              <Input maxLength={80} value={newArea} onChange={(e) => setNewArea(e.target.value)} placeholder="Koramangala" className="h-11 rounded-xl border-slate-200" />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">City</span>
              <Input required minLength={2} maxLength={60} value={newCity} onChange={(e) => setNewCity(e.target.value)} placeholder="Bengaluru" list="gym-cities" className="h-11 rounded-xl border-slate-200" />
              <datalist id="gym-cities">
                {cities.map((c) => <option key={c} value={c} />)}
              </datalist>
            </label>
            <Button type="submit" className="w-full h-11 rounded-full font-bold mt-1" disabled={adding}>
              {adding ? "Adding..." : "Add and set as my gym"}
            </Button>
          </form>
        </DialogContent>
      </Dialog>
    </Layout>
  )
}

function Header() {
  return (
    <div className="mb-8">
      <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">Nearby Apes</h1>
      <p className="text-slate-500 font-medium">Find people who train at your gym. We never ask where you live.</p>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-xl bg-slate-50 border border-slate-100 py-2">
      <div className="text-lg font-black text-slate-900">{value}</div>
      <div className="text-[10px] font-bold uppercase text-slate-500">{label}</div>
    </div>
  )
}

function MemberRow({ member, onOpen, onMessage }: { member: GymMember; onOpen: () => void; onMessage?: () => void }) {
  return (
    <div className="flex items-center gap-3 rounded-2xl border border-slate-200 p-3">
      <button type="button" onClick={onOpen} className="flex items-center gap-3 flex-1 min-w-0 text-left cursor-pointer">
        <Avatar className="w-10 h-10">
          {member.avatar_url && <AvatarImage src={member.avatar_url} alt="" />}
          <AvatarFallback className="bg-primary text-white font-bold">{initial(member)}</AvatarFallback>
        </Avatar>
        <span className="min-w-0">
          <span className="block font-bold text-slate-900 truncate">
            {member.full_name || member.username}{member.is_me && " (you)"}
            {member.is_demo && (
              <span className="ml-2 align-middle rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-500">Example</span>
            )}
          </span>
          <span className="flex items-center gap-1.5 text-xs text-slate-500 font-medium">
            Level {member.level}
            {member.current_streak > 0 && (
              <>
                <span aria-hidden="true">·</span>
                <Flame className="w-3 h-3 text-orange-500" aria-hidden="true" /> {member.current_streak}d
              </>
            )}
          </span>
        </span>
      </button>
      {onMessage && (
        <Button size="icon" variant="ghost" className="rounded-full shrink-0" onClick={onMessage} aria-label={`Message ${member.full_name || member.username}`}>
          <MessageSquare className="w-4 h-4 text-primary" aria-hidden="true" />
        </Button>
      )}
    </div>
  )
}
