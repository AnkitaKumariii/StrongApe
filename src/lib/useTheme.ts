import { useEffect, useState } from "react"

export type Theme = "light" | "dark"

const KEY = "theme"
const EVENT = "strongape:theme"

function readTheme(): Theme {
  return localStorage.getItem(KEY) === "dark" ? "dark" : "light"
}

/** Apply the saved theme as early as possible (called from main.tsx). */
export function applySavedTheme() {
  document.documentElement.classList.toggle("dark", readTheme() === "dark")
}

/** Light/dark theme shared by every toggle on the page (sidebar and mobile menu). */
export function useTheme() {
  const [theme, setThemeState] = useState<Theme>(readTheme)

  useEffect(() => {
    const sync = () => setThemeState(readTheme())
    window.addEventListener(EVENT, sync)
    window.addEventListener("storage", sync)
    return () => {
      window.removeEventListener(EVENT, sync)
      window.removeEventListener("storage", sync)
    }
  }, [])

  const setTheme = (next: Theme) => {
    localStorage.setItem(KEY, next)
    document.documentElement.classList.toggle("dark", next === "dark")
    window.dispatchEvent(new Event(EVENT))
  }

  return { theme, setTheme, toggleTheme: () => setTheme(theme === "dark" ? "light" : "dark") }
}
