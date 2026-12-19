const GOOGLE_GSI_SRC = "https://accounts.google.com/gsi/client"

// Minimal shape of the GIS global; callers use their own typing for the API surface.
type GoogleGlobal = { accounts?: { id?: unknown } }
type GoogleWindow = Window & {
  google?: GoogleGlobal
  requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number
}

let loadPromise: Promise<GoogleGlobal> | null = null

/**
 * Injects the Google Identity Services script once, on demand.
 * Resolves with `window.google` once it is available.
 */
export function loadGoogleScript(): Promise<GoogleGlobal> {
  const w = window as GoogleWindow
  if (w.google?.accounts?.id) return Promise.resolve(w.google)
  if (loadPromise) return loadPromise

  loadPromise = new Promise((resolve, reject) => {
    const onLoad = () => {
      if (w.google?.accounts?.id) {
        resolve(w.google)
      } else {
        loadPromise = null
        reject(new Error("Google Identity Services loaded but window.google is unavailable"))
      }
    }
    const onError = () => {
      loadPromise = null
      script?.remove()
      reject(new Error("Failed to load Google Identity Services script"))
    }

    let script = document.querySelector<HTMLScriptElement>(`script[src="${GOOGLE_GSI_SRC}"]`)
    if (!script) {
      script = document.createElement("script")
      script.src = GOOGLE_GSI_SRC
      script.async = true
      script.defer = true
      document.head.appendChild(script)
    }
    script.addEventListener("load", onLoad, { once: true })
    script.addEventListener("error", onError, { once: true })
  })

  return loadPromise
}

/** Resolves after the window load event and the browser is idle. */
export function whenIdle(): Promise<void> {
  return new Promise((resolve) => {
    const schedule = () => {
      const w = window as GoogleWindow
      if (w.requestIdleCallback) {
        w.requestIdleCallback(() => resolve(), { timeout: 2000 })
      } else {
        setTimeout(resolve, 200)
      }
    }
    if (document.readyState === "complete") schedule()
    else window.addEventListener("load", schedule, { once: true })
  })
}
