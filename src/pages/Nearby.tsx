import { useState } from "react"
import { Layout } from "@/components/layout/Layout"
import { Button } from "@/components/ui/button"
import { UserCard } from "@/components/domain/UserCard"
import { Map, List, SlidersHorizontal, MapPin } from "lucide-react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@/context/AuthContext"
import { api } from "@/lib/api"
import { useLoader } from "@/lib/useLoader"
import { useNearbyLocation } from "@/lib/nearbyLocation"

interface NearbyUser {
  id: number;
  username: string;
  full_name: string;
  avatar_url: string | null;
  level: number;
  current_streak: number;
  gym_name: string | null;
  /** Upper bound of the distance range, for sorting only. */
  distance_km: number;
  /** What to show, e.g. "1-5 km". Exact distances are never sent. */
  distance_label: string;
}

const MAX_RADIUS_KM = 50;
const DEFAULT_RADIUS_KM = 10;

export function Nearby() {
  const { token, user } = useAuth();
  const nearby = useNearbyLocation();
  const [maxDistance, setMaxDistance] = useState(DEFAULT_RADIUS_KM);
  // What the slider shows while dragging; only committed (and fetched) on release,
  // so one drag is one request instead of ~20 against the hourly limit.
  const [draftDistance, setDraftDistance] = useState(DEFAULT_RADIUS_KM);
  const navigate = useNavigate();
  const hasLocation = nearby.hasLocation;
  const commitDistance = () => {
    if (draftDistance !== maxDistance) setMaxDistance(draftDistance);
  };
  const [showFilters, setShowFilters] = useState(false);

  // Needs a signed-in user with a saved location; loads again after login or a new distance.
  const { data: nearbyUsers, loading } = useLoader<NearbyUser[]>(
    token && hasLocation ? `nearby:${maxDistance}:${token}:${user?.location_lat}:${user?.location_lon}` : null,
    () => api.get<NearbyUser[]>(`/api/users/nearby?max_distance_km=${maxDistance}`),
    [],
  );

  return (
    <Layout>
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-8">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">Nearby Apes</h1>
          <p className="text-slate-500 font-medium">Find gym partners in your area.</p>
        </div>
        <div className="flex items-center gap-2 bg-slate-100 p-1 rounded-full">
          <span className="rounded-full bg-white shadow-sm h-8 px-4 text-xs font-medium inline-flex items-center" aria-current="true">
            <List className="w-4 h-4 mr-2" aria-hidden="true" />
            List
          </span>
          <span className="rounded-full h-8 px-4 text-xs text-slate-400 inline-flex items-center" title="Map view is coming soon">
            <Map className="w-4 h-4 mr-2" aria-hidden="true" />
            Map (soon)
          </span>
        </div>
      </div>

      <div className="flex flex-col gap-4 mb-6">
        <div className="flex items-center justify-between">
          <div className="text-sm font-bold text-slate-900">
            {loading ? "Searching..." : `${nearbyUsers.length} active partners near you`}
          </div>
          <div className="flex items-center gap-2">
          {hasLocation && (
            <Button
              variant="ghost"
              size="sm"
              onClick={nearby.stop}
              disabled={nearby.busy}
              className="rounded-full text-slate-500"
              title="Deletes your saved location and hides you from Nearby"
            >
              Stop sharing location
            </Button>
          )}
          <Button 
            variant="outline" 
            size="sm" 
            onClick={() => setShowFilters(!showFilters)}
            className="rounded-full gap-2 border-slate-200 cursor-pointer"
          >
            <SlidersHorizontal className="w-4 h-4" />
            Range: {maxDistance} km
          </Button>
          </div>
        </div>

        {showFilters && (
          <Card className="border-slate-200 p-4 bg-white rounded-2xl">
            <div className="flex flex-col gap-2">
              <label htmlFor="nearby-radius" className="text-xs font-bold uppercase tracking-wider text-slate-500">Search Radius (km)</label>
              <div className="flex items-center gap-4">
                <input 
                  id="nearby-radius"
                  type="range" 
                  min="5" 
                  max={MAX_RADIUS_KM}
                  step="5"
                  value={draftDistance} 
                  onChange={(e) => setDraftDistance(parseInt(e.target.value))}
                  onPointerUp={commitDistance}
                  onKeyUp={commitDistance}
                  onBlur={commitDistance}
                  className="w-full h-2 bg-slate-100 rounded-lg appearance-none cursor-pointer accent-primary"
                />
                <span className="text-sm font-black text-slate-900 w-12 text-right">{draftDistance} km</span>
              </div>
            </div>
          </Card>
        )}
      </div>

      {loading ? (
        <div className="text-center py-12 text-slate-400 font-medium">Searching for nearby apes...</div>
      ) : !hasLocation ? (
        <Card className="border-slate-200 text-center py-12 bg-slate-50/50 max-w-xl mx-auto p-6 rounded-3xl">
          <div className="w-16 h-16 bg-primary/10 rounded-full flex items-center justify-center mx-auto mb-4 text-primary">
            <MapPin className="w-8 h-8" />
          </div>
          <h3 className="font-bold text-lg text-slate-900 mb-2">
            {nearby.visible ? "Update your location" : "Turn on Nearby"}
          </h3>
          <p className="text-slate-500 font-medium mb-6">
            {token
              ? "Share your location to find gym partners near you. Only an area of about 1 km is saved, others see a distance range like \"1-5 km\", and only people who also turned Nearby on can find you. You can turn it off any time."
              : "Sign in to find gym partners near you."}
          </p>
          {nearby.error && (
            <p role="alert" className="text-sm font-bold text-red-600 mb-4">{nearby.error}</p>
          )}
          {token && (
            <Button
              onClick={nearby.share}
              disabled={nearby.busy}
              className="rounded-full font-bold px-8 shadow-lg shadow-primary/20"
            >
              {nearby.busy ? "Getting your location..." : "Share my location"}
            </Button>
          )}
        </Card>
      ) : nearbyUsers.length === 0 ? (
        <Card className="border-slate-200 text-center py-12 bg-slate-50/50 max-w-xl mx-auto p-6 rounded-3xl">
          <div className="w-16 h-16 bg-slate-200 rounded-full flex items-center justify-center mx-auto mb-4 text-slate-400">
            <MapPin className="w-8 h-8" />
          </div>
          <h3 className="font-bold text-lg text-slate-900 mb-2">No partners found</h3>
          <p className="text-slate-500 font-medium mb-6">
            Nobody who turned on Nearby is within {maxDistance} km of you yet. Try a larger range, or check back later.
          </p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {nearbyUsers.map((u) => (
            <UserCard 
              key={u.id}
              name={u.full_name || u.username} 
              initials={u.full_name ? u.full_name.charAt(0).toUpperCase() : u.username.charAt(0).toUpperCase()} 
              level={u.level} 
              distance={u.distance_label} 
              tags={[u.gym_name || "Gym Athlete"]} 
              active={u.current_streak > 0} 
              onMessage={() => navigate(`/messages?with=${u.id}`)}
            />
          ))}
        </div>
      )}
    </Layout>
  )
}

// Inline card container to prevent import failures
function Card({ children, className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={`bg-white border rounded-xl shadow-sm ${className}`} {...props}>
      {children}
    </div>
  )
}
