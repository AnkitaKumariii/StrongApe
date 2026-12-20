import { useCallback, useEffect, useEffectEvent, useState, type SetStateAction } from "react"

interface LoaderState<T> {
  /** Which request (key + reload count) these results belong to. */
  loadedFor: string | null
  data: T
}

/**
 * Loads data for `key` and loads again whenever the key changes or `reload()` is called.
 * Pass `null` as the key to skip loading (for example, for a signed-out visitor).
 *
 * `loading` is derived from whether the data belongs to the current key, so the
 * effect never has to flip a loading flag itself. `setData` edits the loaded list
 * in place (after a like, delete and so on).
 */
export function useLoader<T>(key: string | null, load: () => Promise<T>, initial: T) {
  const [state, setState] = useState<LoaderState<T>>({ loadedFor: null, data: initial })
  const [reloads, setReloads] = useState(0)
  const requestId = key === null ? null : `${key}#${reloads}`

  const run = useEffectEvent(load)
  useEffect(() => {
    if (requestId === null) return
    let cancelled = false
    run()
      .then((data) => {
        if (!cancelled) setState({ loadedFor: requestId, data })
      })
      .catch((err) => {
        console.error("Failed to load data:", err)
        // Keep what was shown before, but stop the spinner.
        if (!cancelled) setState((s) => ({ ...s, loadedFor: requestId }))
      })
    return () => {
      cancelled = true
    }
  }, [requestId])

  const setData = useCallback((value: SetStateAction<T>) => {
    setState((s) => ({
      ...s,
      data: typeof value === "function" ? (value as (prev: T) => T)(s.data) : value,
    }))
  }, [])
  const reload = useCallback(() => setReloads((n) => n + 1), [])

  return {
    data: key === null ? initial : state.data,
    loading: requestId !== null && state.loadedFor !== requestId,
    setData,
    reload,
  }
}
