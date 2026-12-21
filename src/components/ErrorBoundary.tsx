import { Component } from "react"
import type { ErrorInfo, ReactNode } from "react"
import { isStaleChunkError, reloadForNewDeploy } from "@/lib/staleChunk"

interface Props {
  children: ReactNode
}

interface State {
  hasError: boolean
}

/**
 * Catches render errors so one broken component shows a recovery screen
 * instead of unmounting the whole app to a blank page.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false }

  static getDerivedStateFromError(): State {
    return { hasError: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // An old tab after a new deploy: reload to get the new files.
    if (isStaleChunkError(error) && reloadForNewDeploy()) return
    console.error("Unexpected error while rendering:", error, info.componentStack)
  }

  render() {
    if (!this.state.hasError) return this.props.children
    return (
      <div role="alert" className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950 p-6">
        <div className="max-w-sm text-center space-y-4">
          <h1 className="text-2xl font-black text-slate-900 dark:text-white">Something went wrong</h1>
          <p className="text-slate-500 dark:text-slate-400">
            This page hit an unexpected error. Reloading usually fixes it.
          </p>
          <div className="flex gap-3 justify-center">
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="px-5 py-2 rounded-full bg-primary text-white font-bold"
            >
              Reload
            </button>
            <button
              type="button"
              onClick={() => window.location.assign("/")}
              className="px-5 py-2 rounded-full border border-slate-300 dark:border-slate-700 font-bold text-slate-700 dark:text-slate-200"
            >
              Go home
            </button>
          </div>
        </div>
      </div>
    )
  }
}
