import { cn } from "@/lib/utils"
import type { CoachMood } from "@/lib/coach"

/**
 * Coach, StrongApe's ape trainer: a flat line icon (brand blue tile, white lines) whose
 * expression follows a mood.
 * Animations live in index.css (.coach-*) and switch off for reduced motion.
 */

type Eyes = "open" | "big" | "happy" | "closed" | "star" | "squeeze" | "confused"
type Mouth = "grin" | "smile" | "wavy" | "frown" | "o" | "cat" | "zigzag"
type Brows = "none" | "worried" | "determined" | "raised"
type Extra = "sparkles" | "zzz" | "sweat" | "tear" | "dots" | "none"

const FACES: Record<CoachMood, { eyes: Eyes; mouth: Mouth; brows: Brows; extra: Extra; motion: string; label: string }> = {
  welcome: { eyes: "open", mouth: "smile", brows: "none", extra: "none", motion: "coach-tilt", label: "friendly" },
  happy: { eyes: "happy", mouth: "grin", brows: "none", extra: "none", motion: "coach-bob", label: "happy" },
  celebrate: { eyes: "star", mouth: "grin", brows: "none", extra: "sparkles", motion: "coach-bounce", label: "celebrating" },
  proud: { eyes: "happy", mouth: "grin", brows: "none", extra: "sparkles", motion: "coach-bounce-once", label: "proud" },
  excited: { eyes: "big", mouth: "grin", brows: "none", extra: "sparkles", motion: "coach-bob-fast", label: "excited" },
  sleepy: { eyes: "closed", mouth: "o", brows: "none", extra: "zzz", motion: "coach-breathe", label: "sleepy" },
  nudge: { eyes: "open", mouth: "smile", brows: "determined", extra: "none", motion: "coach-bob", label: "pumped up" },
  worried: { eyes: "open", mouth: "wavy", brows: "worried", extra: "sweat", motion: "coach-wobble", label: "worried" },
  sad: { eyes: "open", mouth: "frown", brows: "worried", extra: "tear", motion: "coach-droop", label: "sad" },
  thinking: { eyes: "open", mouth: "o", brows: "raised", extra: "dots", motion: "coach-think", label: "thinking" },
  confused: { eyes: "confused", mouth: "zigzag", brows: "raised", extra: "none", motion: "coach-wobble", label: "confused" },
  boop: { eyes: "squeeze", mouth: "cat", brows: "none", extra: "none", motion: "coach-squish", label: "giggling" },
}

// Drawn like the app's own icons: the brand blue tile with white 2px-style lines.
const TILE = "hsl(var(--primary))"
const LINE = "#fff"
const SW = 5

const LEFT = { x: 49, y: 57 }
const RIGHT = { x: 71, y: 57 }

function star(cx: number, cy: number, r: number) {
  const pts: string[] = []
  for (let i = 0; i < 10; i++) {
    const a = (Math.PI / 5) * i - Math.PI / 2
    const rr = i % 2 === 0 ? r : r * 0.45
    pts.push(`${(cx + rr * Math.cos(a)).toFixed(2)},${(cy + rr * Math.sin(a)).toFixed(2)}`)
  }
  return pts.join(" ")
}

function sparkle(cx: number, cy: number, r: number) {
  return `M${cx} ${cy - r} Q${cx} ${cy} ${cx + r} ${cy} Q${cx} ${cy} ${cx} ${cy + r} Q${cx} ${cy} ${cx - r} ${cy} Q${cx} ${cy} ${cx} ${cy - r} Z`
}

const line = { stroke: LINE, strokeWidth: SW, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, fill: "none" }

function Eye({ kind, x, y, side, look }: { kind: Eyes; x: number; y: number; side: "l" | "r"; look: { x: number; y: number } }) {
  switch (kind) {
    case "happy":
      return <path d={`M${x - 4.5} ${y + 1.5} Q${x} ${y - 4.5} ${x + 4.5} ${y + 1.5}`} {...line} strokeWidth={4} />
    case "closed":
      return <path d={`M${x - 4.5} ${y} Q${x} ${y + 3.5} ${x + 4.5} ${y}`} {...line} strokeWidth={4} />
    case "star":
      return <polygon points={star(x, y, 5.5)} fill={LINE} />
    case "squeeze":
      return side === "l" ? (
        <path d={`M${x - 3.5} ${y - 4} L${x + 3} ${y} L${x - 3.5} ${y + 4}`} {...line} strokeWidth={4} />
      ) : (
        <path d={`M${x + 3.5} ${y - 4} L${x - 3} ${y} L${x + 3.5} ${y + 4}`} {...line} strokeWidth={4} />
      )
    default: {
      const r = kind === "big" ? 4.6 : kind === "confused" && side === "r" ? 2.4 : 3.5
      return (
        <g className="coach-blink">
          <circle cx={x + look.x} cy={y + look.y} r={r} fill={LINE} />
        </g>
      )
    }
  }
}

export function CoachFace({
  mood,
  size = 64,
  look = { x: 0, y: 0 },
  className,
  decorative = false,
}: {
  mood: CoachMood
  size?: number
  /** Where the pupils look, each -1..1 (follows the pointer on the homepage). */
  look?: { x: number; y: number }
  className?: string
  /** Hide from screen readers when a nearby label already says who this is. */
  decorative?: boolean
}) {
  const face = FACES[mood] ?? FACES.happy
  // Thinking looks up and to the side; otherwise follow the pointer a little.
  const offset = mood === "thinking" ? { x: 1.5, y: -1.8 } : { x: look.x * 1.5, y: look.y * 1.2 }
  const brow = { ...line, strokeWidth: 4 }

  return (
    <svg
      viewBox="0 0 120 120"
      width={size}
      height={size}
      className={cn("coach-face select-none rounded-full", className)}
      role={decorative ? undefined : "img"}
      aria-hidden={decorative || undefined}
      aria-label={decorative ? undefined : `Coach looks ${face.label}`}
    >
      <circle cx="60" cy="60" r="60" fill={TILE} />
      <g className={cn("coach-body", face.motion)}>
        {/* Ears, then the head on top so only their outer halves show */}
        <circle cx="29" cy="62" r="9" fill={TILE} {...{ stroke: LINE, strokeWidth: SW }} />
        <circle cx="91" cy="62" r="9" fill={TILE} {...{ stroke: LINE, strokeWidth: SW }} />
        <circle cx="60" cy="62" r="31" fill={TILE} stroke={LINE} strokeWidth={SW} />
        {/* Sweatband with its knot */}
        <path d="M35 44 L85 44" {...line} />
        <path d="M85 44 L94 39 M85 44 L94 48" {...line} strokeWidth={4} />
        {/* Muzzle */}
        <ellipse cx="60" cy="76" rx="16" ry="11" fill={TILE} stroke={LINE} strokeWidth={SW} />

        {face.brows === "worried" && (
          <>
            <path d="M44 51 L52 49" {...brow} />
            <path d="M68 49 L76 51" {...brow} />
          </>
        )}
        {face.brows === "determined" && (
          <>
            <path d="M44 49 L52 51.5" {...brow} />
            <path d="M68 51.5 L76 49" {...brow} />
          </>
        )}
        {face.brows === "raised" && <path d="M67 50.5 Q71.5 47 76 49.5" {...brow} />}

        <Eye kind={face.eyes} x={LEFT.x} y={LEFT.y} side="l" look={offset} />
        <Eye kind={face.eyes} x={RIGHT.x} y={RIGHT.y} side="r" look={offset} />

        {/* Nose */}
        <circle cx="56" cy="71" r="2" fill={LINE} />
        <circle cx="64" cy="71" r="2" fill={LINE} />

        {face.mouth === "grin" && <path d="M52.5 77.5 Q60 86.5 67.5 77.5 Z" fill={LINE} {...{ stroke: LINE, strokeWidth: 2.5, strokeLinejoin: "round" }} />}
        {face.mouth === "smile" && <path d="M53.5 78.5 Q60 83.5 66.5 78.5" {...line} strokeWidth={4} />}
        {face.mouth === "wavy" && <path d="M53 80 Q56.5 77.5 60 80 Q63.5 82.5 67 80" {...line} strokeWidth={4} />}
        {face.mouth === "frown" && <path d="M54 82 Q60 77 66 82" {...line} strokeWidth={4} />}
        {face.mouth === "o" && <circle cx="60" cy="80" r="2.8" fill={LINE} />}
        {face.mouth === "cat" && <path d="M53.5 78.5 Q56.75 82.5 60 78.5 Q63.25 82.5 66.5 78.5" {...line} strokeWidth={4} />}
        {face.mouth === "zigzag" && <path d="M53 80.5 L56.5 78.5 L60 80.5 L63.5 78.5 L67 80" {...line} strokeWidth={3.5} />}
      </g>

      {face.extra === "sparkles" && (
        <g fill={LINE}>
          <path className="coach-twinkle" d={sparkle(24, 30, 6)} />
          <path className="coach-twinkle coach-delay-1" d={sparkle(97, 27, 5)} />
          <path className="coach-twinkle coach-delay-2" d={sparkle(97, 90, 4)} />
        </g>
      )}
      {face.extra === "zzz" && (
        <g fill={LINE} fontWeight="800" fontFamily="inherit">
          <text className="coach-zzz" x="88" y="34" fontSize="12">z</text>
          <text className="coach-zzz coach-delay-1" x="96" y="25" fontSize="15">Z</text>
        </g>
      )}
      {face.extra === "sweat" && <path className="coach-drip" d="M101 34 Q106 41 101 44 Q96 41 101 34 Z" fill={LINE} />}
      {face.extra === "tear" && <path className="coach-drip" d="M44 61 Q48 67 44 69.5 Q40 67 44 61 Z" fill={LINE} />}
      {face.extra === "dots" && (
        <g fill={LINE}>
          <circle className="coach-dot" cx="86" cy="32" r="2.6" />
          <circle className="coach-dot coach-delay-1" cx="93" cy="26" r="2.6" />
          <circle className="coach-dot coach-delay-2" cx="100" cy="20" r="2.6" />
        </g>
      )}
    </svg>
  )
}
