import { useEffect, useState, type RefObject } from "react"

const REDUCED_QUERY = "(prefers-reduced-motion: reduce)"
// Without IntersectionObserver (very old browsers) treat everything as visible.
const NO_OBSERVER = typeof IntersectionObserver === "undefined"

/** True when the user asked the system for less motion. */
export function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () => typeof window !== "undefined" && window.matchMedia?.(REDUCED_QUERY).matches,
  )
  useEffect(() => {
    const mq = window.matchMedia?.(REDUCED_QUERY)
    if (!mq) return
    const onChange = () => setReduced(mq.matches)
    mq.addEventListener("change", onChange)
    return () => mq.removeEventListener("change", onChange)
  }, [])
  return reduced
}

/** True while the element is on screen and the tab is visible. */
export function useIsVisible(ref: RefObject<Element | null>, rootMargin = "100px"): boolean {
  const [onScreen, setOnScreen] = useState(NO_OBSERVER)
  const [tabVisible, setTabVisible] = useState(
    () => typeof document === "undefined" || document.visibilityState === "visible",
  )

  useEffect(() => {
    const el = ref.current
    if (!el || NO_OBSERVER) return
    const io = new IntersectionObserver(([entry]) => setOnScreen(entry.isIntersecting), { rootMargin })
    io.observe(el)
    return () => io.disconnect()
  }, [ref, rootMargin])

  useEffect(() => {
    const onChange = () => setTabVisible(document.visibilityState === "visible")
    document.addEventListener("visibilitychange", onChange)
    return () => document.removeEventListener("visibilitychange", onChange)
  }, [])

  return onScreen && tabVisible
}

/** Becomes true the first time the element comes near the screen, then stays true. */
export function useHasBeenVisible(ref: RefObject<Element | null>, rootMargin = "400px"): boolean {
  const [seen, setSeen] = useState(NO_OBSERVER)
  useEffect(() => {
    const el = ref.current
    if (seen || !el) return
    const io = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setSeen(true)
        io.disconnect()
      }
    }, { rootMargin })
    io.observe(el)
    return () => io.disconnect()
  }, [ref, rootMargin, seen])
  return seen
}
