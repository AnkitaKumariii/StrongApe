import { Suspense, useRef, type ReactNode } from "react"
import { useHasBeenVisible } from "@/lib/motion"

/** Renders (and downloads) its children only when scrolled near the screen. */
export function LazySection({ children, minHeight = 400 }: { children: ReactNode; minHeight?: number }) {
  const ref = useRef<HTMLDivElement>(null)
  const seen = useHasBeenVisible(ref)
  const placeholder = <div style={{ minHeight }} aria-hidden="true" />
  return (
    <div ref={ref}>
      {seen ? <Suspense fallback={placeholder}>{children}</Suspense> : placeholder}
    </div>
  )
}
