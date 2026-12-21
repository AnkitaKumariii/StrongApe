import { useState } from "react"
import { useAuth } from "@/context/AuthContext"
import { errorMessage } from "@/lib/api"

function currentPosition(): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    if (!("geolocation" in navigator)) {
      reject(new Error("This browser can't share your location."))
      return
    }
    navigator.geolocation.getCurrentPosition(resolve, (err) => {
      reject(
        new Error(
          err.code === err.PERMISSION_DENIED
            ? "Location permission was denied. Allow it in your browser to use Nearby."
            : "Couldn't get your location. Please try again.",
        ),
      )
    }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 10 * 60 * 1000 })
  })
}

/**
 * Turn Nearby on or off for the signed-in user.
 *
 * Sharing reads the browser's location once and saves it together with the
 * opt-in; the server keeps only a ~1 km grid cell. Stopping deletes it.
 */
export function useNearbyLocation() {
  const { user, updateProfile } = useAuth()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const visible = user?.settings?.nearby_visible === true
  const hasLocation = visible && user?.location_lat != null && user?.location_lon != null

  const share = async () => {
    setError("")
    setBusy(true)
    try {
      const pos = await currentPosition()
      await updateProfile({
        location_lat: pos.coords.latitude,
        location_lon: pos.coords.longitude,
        settings: { nearby_visible: true },
      })
    } catch (err) {
      setError(errorMessage(err, "Couldn't save your location."))
    } finally {
      setBusy(false)
    }
  }

  const stop = async () => {
    setError("")
    setBusy(true)
    try {
      await updateProfile({ settings: { nearby_visible: false } })
    } catch (err) {
      setError(errorMessage(err, "Couldn't turn Nearby off."))
    } finally {
      setBusy(false)
    }
  }

  return { visible, hasLocation, share, stop, busy, error }
}
