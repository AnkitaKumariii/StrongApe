/**
 * After a new deploy, a tab that was opened earlier still asks for the old
 * page files (for example Leaderboard-abc123.js), which no longer exist.
 * Loading the page again picks up the new files, so do that once instead of
 * showing the error screen.
 */
const RELOAD_KEY = "strongape_chunk_reload_at"
const RELOAD_COOLDOWN_MS = 30_000

const STALE_CHUNK_PATTERN =
  /Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS/i

export function isStaleChunkError(error: unknown): boolean {
  const message = error instanceof Error ? error.message : String(error ?? "")
  return STALE_CHUNK_PATTERN.test(message)
}

/** Reloads the page unless it already did so in the last 30 seconds. Returns true if it reloads. */
export function reloadForNewDeploy(): boolean {
  try {
    const last = Number(sessionStorage.getItem(RELOAD_KEY) || 0)
    if (Date.now() - last < RELOAD_COOLDOWN_MS) return false
    sessionStorage.setItem(RELOAD_KEY, String(Date.now()))
  } catch {
    // sessionStorage can be blocked; reloading once is still the right call.
  }
  window.location.reload()
  return true
}
