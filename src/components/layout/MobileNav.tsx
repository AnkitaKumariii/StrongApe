import { useState } from "react"
import { Link, useLocation, useNavigate } from "react-router-dom"
import {
  Home, Users, LayoutGrid, MessageSquare, User, MapPin, Award, Target, ScanLine, Dumbbell,
  Sun, Moon, LogOut, LogIn,
} from "lucide-react"
import { cn } from "@/lib/utils"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { useAuth } from "@/context/AuthContext"
import { useTheme } from "@/lib/useTheme"
import { NotificationsBell } from "./NotificationsBell"

const navItems = [
  { icon: Home, label: "Home", href: "/" },
  { icon: Users, label: "Groups", href: "/communities" },
  { icon: MessageSquare, label: "Messages", href: "/messages" },
  { icon: User, label: "Profile", href: "/profile" },
]

const moreItems = [
  { icon: MapPin, label: "Nearby", href: "/nearby" },
  { icon: Award, label: "Leaderboard", href: "/leaderboard" },
  { icon: Target, label: "Challenges", href: "/challenges" },
  { icon: ScanLine, label: "Food Scanner", href: "/food-scanner" },
  { icon: Dumbbell, label: "Workout Plans", href: "/workout-routines" },
]

/** Bottom navigation for phones; the sidebar is hidden below the md breakpoint. */
export function MobileNav() {
  const location = useLocation()
  const navigate = useNavigate()
  const { user, logout, setIsLoginOpen } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const [moreOpen, setMoreOpen] = useState(false)
  const signedIn = !!user && user.id !== 0
  const moreActive = moreItems.some((i) => i.href === location.pathname)

  const go = (href: string) => {
    setMoreOpen(false)
    navigate(href)
  }

  const renderLink = (item: (typeof navItems)[number]) => {
    const isActive = location.pathname === item.href
    return (
      <Link
        key={item.href}
        to={item.href}
        aria-current={isActive ? "page" : undefined}
        className={cn(
          "flex flex-col items-center justify-center flex-1 h-full gap-1 transition-colors",
          isActive ? "text-primary" : "text-slate-400 hover:text-slate-600"
        )}
      >
        <item.icon className="w-6 h-6" aria-hidden="true" />
        <span className="text-[10px] font-medium">{item.label}</span>
      </Link>
    )
  }

  return (
    <>
      <nav
        aria-label="Main"
        className="md:hidden fixed bottom-0 left-0 right-0 h-16 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md border-t border-slate-200 flex items-center justify-around z-50 px-2 pb-[env(safe-area-inset-bottom)]"
      >
        {navItems.slice(0, 2).map(renderLink)}
        <button
          type="button"
          onClick={() => setMoreOpen(true)}
          aria-label="More"
          aria-expanded={moreOpen}
          className="relative -top-4 flex-1 flex justify-center"
        >
          <span
            className={cn(
              "w-14 h-14 rounded-full flex items-center justify-center shadow-lg shadow-primary/30 text-white",
              moreActive ? "bg-primary ring-4 ring-primary/20" : "bg-primary"
            )}
          >
            <LayoutGrid className="w-6 h-6" aria-hidden="true" />
          </span>
        </button>
        {navItems.slice(2).map(renderLink)}
      </nav>

      <Dialog open={moreOpen} onOpenChange={setMoreOpen}>
        <DialogContent className="max-w-sm rounded-3xl p-6">
          <DialogHeader>
            <DialogTitle className="text-xl font-black">More</DialogTitle>
            <DialogDescription className="sr-only">Other pages and settings</DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-3 gap-3 mt-2">
            {moreItems.map((item) => (
              <button
                key={item.href}
                type="button"
                onClick={() => go(item.href)}
                className={cn(
                  "flex flex-col items-center gap-2 rounded-2xl p-3 text-xs font-bold",
                  location.pathname === item.href ? "bg-primary/10 text-primary" : "bg-slate-50 text-slate-700"
                )}
              >
                <item.icon className="w-6 h-6" aria-hidden="true" />
                {item.label}
              </button>
            ))}
          </div>
          <div className="flex items-center justify-between gap-2 mt-4 border-t border-slate-100 pt-4">
            <NotificationsBell className="w-11 h-11 rounded-xl bg-slate-50 text-slate-600 flex items-center justify-center" />
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
              className="w-11 h-11 rounded-xl bg-slate-50 text-slate-600 flex items-center justify-center"
            >
              {theme === "light" ? <Moon className="w-5 h-5" /> : <Sun className="w-5 h-5" />}
            </button>
            {signedIn ? (
              <button
                type="button"
                onClick={() => {
                  setMoreOpen(false)
                  logout()
                }}
                className="flex-1 h-11 rounded-xl bg-red-50 text-red-600 font-bold text-sm flex items-center justify-center gap-2"
              >
                <LogOut className="w-4 h-4" /> Log out
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setMoreOpen(false)
                  setIsLoginOpen(true)
                }}
                className="flex-1 h-11 rounded-xl bg-primary text-white font-bold text-sm flex items-center justify-center gap-2"
              >
                <LogIn className="w-4 h-4" /> Sign in
              </button>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </>
  )
}
