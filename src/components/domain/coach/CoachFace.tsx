import { useId } from "react"
import { cn } from "@/lib/utils"
import type { CoachMood } from "@/lib/coach"

/**
 * Coach, StrongApe's ape trainer: a small SVG face whose expression follows a mood.
 * Animations live in index.css (.coach-*) and switch off for reduced motion.
 */

type Eyes = "open" | "big" | "happy" | "closed" | "star" | "squeeze" | "confused"
type Mouth = "grin" | "smile" | "wavy" | "frown" | "o" | "cat" | "zigzag"
type Brows = "none" | "worried" | "determined" | "raised"
type Extra = "sparkles" | "zzz" | "sweat" | "tear" | "dots" | "none"

const FACES: Record<CoachMood, { eyes: Eyes; mouth: Mouth; brows: Brows; extra: Extra; blush: boolean; motion: string; label: string }> = {
  welcome: { eyes: "open", mouth: "smile", brows: "none", extra: "none", blush: true, motion: "coach-tilt", label: "friendly" },
  happy: { eyes: "happy", mouth: "grin", brows: "none", extra: "none", blush: true, motion: "coach-bob", label: "happy" },
  celebrate: { eyes: "star", mouth: "grin", brows: "none", extra: "sparkles", blush: true, motion: "coach-bounce", label: "celebrating" },
  proud: { eyes: "happy", mouth: "grin", brows: "none", extra: "sparkles", blush: true, motion: "coach-bounce-once", label: "proud" },
  excited: { eyes: "big", mouth: "grin", brows: "none", extra: "sparkles", blush: true, motion: "coach-bob-fast", label: "excited" },
  sleepy: { eyes: "closed", mouth: "o", brows: "none", extra: "zzz", blush: false, motion: "coach-breathe", label: "sleepy" },
  nudge: { eyes: "open", mouth: "smile", brows: "determined", extra: "none", blush: false, motion: "coach-bob", label: "pumped up" },
  worried: { eyes: "open", mouth: "wavy", brows: "worried", extra: "sweat", blush: false, motion: "coach-wobble", label: "worried" },
  sad: { eyes: "open", mouth: "frown", brows: "worried", extra: "tear", blush: false, motion: "coach-droop", label: "sad" },
  thinking: { eyes: "open", mouth: "o", brows: "raised", extra: "dots", blush: false, motion: "coach-think", label: "thinking" },
  confused: { eyes: "confused", mouth: "zigzag", brows: "raised", extra: "none", blush: false, motion: "coach-wobble", label: "confused" },
  boop: { eyes: "squeeze", mouth: "cat", brows: "none", extra: "none", blush: true, motion: "coach-squish", label: "giggling" },
}

const FUR = "#7A4B2E"
const FUR_DARK = "#4E2D18"
const SKIN = "#F4CFA5"
const EAR = "#E7A982"
const INK = "#2A1A10"
const MOUTH = "#5A2416"
const TONGUE = "#FF7A8A"
const BAND = "hsl(var(--primary))"
const DROP = "#7DD3FC"
const SPARK = "#FBBF24"

const LEFT = { x: 47, y: 58 }
const RIGHT = { x: 73, y: 58 }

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

function Eye({ kind, x, y, side, look }: { kind: Eyes; x: number; y: number; side: "l" | "r"; look: { x: number; y: number } }) {
  const stroke = { stroke: INK, strokeWidth: 3, strokeLinecap: "round" as const, fill: "none" }
  switch (kind) {
    case "happy":
      return <path d={`M${x - 6} ${y + 2} Q${x} ${y - 6} ${x + 6} ${y + 2}`} {...stroke} />
    case "closed":
      return <path d={`M${x - 6} ${y} Q${x} ${y + 4} ${x + 6} ${y}`} {...stroke} />
    case "star":
      return <polygon points={star(x, y, 7)} fill={INK} />
    case "squeeze":
      return side === "l" ? (
        <path d={`M${x - 5} ${y - 5} L${x + 4} ${y} L${x - 5} ${y + 5}`} {...stroke} strokeLinejoin="round" />
      ) : (
        <path d={`M${x + 5} ${y - 5} L${x - 4} ${y} L${x + 5} ${y + 5}`} {...stroke} strokeLinejoin="round" />
      )
    default: {
      const big = kind === "big"
      const small = kind === "confused" && side === "r"
      const rx = big ? 6.2 : small ? 3.6 : 5
      const ry = big ? 7.2 : small ? 4.2 : 6
      const cx = x + look.x
      const cy = y + look.y
      return (
        <g className="coach-blink">
          <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill={INK} />
          <circle cx={cx + rx * 0.35} cy={cy - ry * 0.38} r={big ? 2.1 : 1.6} fill="#fff" />
          {big && <circle cx={cx - rx * 0.35} cy={cy + ry * 0.35} r={1} fill="#fff" />}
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
  const clipId = useId()
  // Thinking looks up and to the side; otherwise follow the pointer a little.
  const offset = mood === "thinking" ? { x: 2, y: -2.2 } : { x: look.x * 1.8, y: look.y * 1.5 }
  const browStroke = { stroke: FUR_DARK, strokeWidth: 3, strokeLinecap: "round" as const, fill: "none" }

  return (
    <svg
      viewBox="0 0 120 120"
      width={size}
      height={size}
      className={cn("coach-face overflow-visible select-none", className)}
      role={decorative ? undefined : "img"}
      aria-hidden={decorative || undefined}
      aria-label={decorative ? undefined : `Coach looks ${face.label}`}
    >
      <defs>
        <clipPath id={clipId}>
          <circle cx="60" cy="60" r="42" />
        </clipPath>
      </defs>
      <g className={cn("coach-body", face.motion)}>
        {/* Ears */}
        <circle cx="19" cy="63" r="13" fill={FUR} />
        <circle cx="19" cy="63" r="7" fill={EAR} />
        <circle cx="101" cy="63" r="13" fill={FUR} />
        <circle cx="101" cy="63" r="7" fill={EAR} />
        {/* Head and tuft */}
        <circle cx="60" cy="60" r="42" fill={FUR} />
        <path d="M50 22 Q55 8 61 20 Q66 9 71 22 Z" fill={FUR} />
        {/* Face */}
        <path
          d="M60 43 C50 31 27 35 29 56 C30 67 34 73 36 80 C40 96 52 101 60 101 C68 101 80 96 84 80 C86 73 90 67 91 56 C93 35 70 31 60 43 Z"
          fill={SKIN}
        />
        {/* Sweatband */}
        <g clipPath={`url(#${clipId})`}>
          <rect x="10" y="25" width="100" height="10" fill={BAND} />
          <rect x="10" y="28.5" width="100" height="2" fill="#fff" opacity="0.55" />
        </g>
        <path d="M98 27 L111 21 L108 31 Z" fill={BAND} />
        <path d="M98 32 L112 35 L105 41 Z" fill={BAND} />

        {/* Brows */}
        {face.brows === "worried" && (
          <>
            <path d="M40 48 L52 44" {...browStroke} />
            <path d="M68 44 L80 48" {...browStroke} />
          </>
        )}
        {face.brows === "determined" && (
          <>
            <path d="M40 44 L52 48.5" {...browStroke} />
            <path d="M68 48.5 L80 44" {...browStroke} />
          </>
        )}
        {face.brows === "raised" && (
          <>
            <path d="M41 47 L52 47" {...browStroke} />
            <path d="M68 45 Q74 40 80 44" {...browStroke} />
          </>
        )}

        {/* Eyes */}
        <Eye kind={face.eyes} x={LEFT.x} y={LEFT.y} side="l" look={offset} />
        <Eye kind={face.eyes} x={RIGHT.x} y={RIGHT.y} side="r" look={offset} />

        {/* Blush */}
        {face.blush && (
          <>
            <ellipse cx="37" cy="75" rx="6" ry="3.5" fill="#FF8FA3" opacity="0.55" />
            <ellipse cx="83" cy="75" rx="6" ry="3.5" fill="#FF8FA3" opacity="0.55" />
          </>
        )}

        {/* Nose */}
        <ellipse cx="55.5" cy="74" rx="2.2" ry="1.6" fill="#8A5A3A" />
        <ellipse cx="64.5" cy="74" rx="2.2" ry="1.6" fill="#8A5A3A" />

        {/* Mouth */}
        {face.mouth === "grin" && (
          <g className="coach-mouth">
            <path d="M48 83 Q60 99 72 83 Z" fill={MOUTH} />
            <path d="M54 90 Q60 96 66 90 Q60 87.5 54 90 Z" fill={TONGUE} />
          </g>
        )}
        {face.mouth === "smile" && <path d="M50 85 Q60 93 70 85" stroke={MOUTH} strokeWidth="3" strokeLinecap="round" fill="none" />}
        {face.mouth === "wavy" && (
          <path d="M50 88 Q55 85 60 88 Q65 91 70 88" stroke={MOUTH} strokeWidth="3" strokeLinecap="round" fill="none" />
        )}
        {face.mouth === "frown" && <path d="M51 91 Q60 84 69 91" stroke={MOUTH} strokeWidth="3" strokeLinecap="round" fill="none" />}
        {face.mouth === "o" && <ellipse cx="60" cy="88" rx="3.5" ry="4" fill={MOUTH} />}
        {face.mouth === "cat" && (
          <path d="M51 86 Q55.5 91 60 86 Q64.5 91 69 86" stroke={MOUTH} strokeWidth="3" strokeLinecap="round" fill="none" />
        )}
        {face.mouth === "zigzag" && (
          <path d="M50 89 L55 86 L60 89 L65 86 L70 88.5" stroke={MOUTH} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" fill="none" />
        )}
      </g>

      {/* Extras sit outside the body so they keep their own motion. */}
      {face.extra === "sparkles" && (
        <g fill={SPARK}>
          <path className="coach-twinkle" d={sparkle(12, 26, 7)} />
          <path className="coach-twinkle coach-delay-1" d={sparkle(110, 16, 6)} />
          <path className="coach-twinkle coach-delay-2" d={sparkle(112, 92, 5)} />
        </g>
      )}
      {face.extra === "zzz" && (
        <g fill={BAND} fontWeight="800" fontFamily="inherit">
          <text className="coach-zzz" x="96" y="22" fontSize="14">z</text>
          <text className="coach-zzz coach-delay-1" x="106" y="10" fontSize="18">Z</text>
        </g>
      )}
      {face.extra === "sweat" && <path className="coach-drip" d="M92 36 Q98 45 92 49 Q86 45 92 36 Z" fill={DROP} />}
      {face.extra === "tear" && <path className="coach-drip" d="M44 64 Q49 72 44 75 Q39 72 44 64 Z" fill={DROP} />}
      {face.extra === "dots" && (
        <g fill={BAND}>
          <circle className="coach-dot" cx="96" cy="18" r="3.2" />
          <circle className="coach-dot coach-delay-1" cx="105" cy="12" r="3.2" />
          <circle className="coach-dot coach-delay-2" cx="114" cy="6" r="3.2" />
        </g>
      )}
    </svg>
  )
}
