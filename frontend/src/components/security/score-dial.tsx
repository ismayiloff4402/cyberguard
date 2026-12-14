import { GRADE_BANDS, gradeFor, scoreTone, TONE_COLOR, TONE_LABEL } from "@/lib/score";
import { cn } from "@/lib/utils";

/**
 * The score instrument: a 240° scale from 0 to 100 with ticks at the grade boundaries.
 * The filled arc and the grade letter carry the reading; the colour only reinforces it.
 */
const START = 150; // degrees, measured clockwise from 3 o'clock
const SWEEP = 240;

function polar(cx: number, cy: number, r: number, deg: number) {
  const rad = (deg * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}

function arcPath(cx: number, cy: number, r: number, from: number, to: number) {
  const a = polar(cx, cy, r, from);
  const b = polar(cx, cy, r, to);
  const large = to - from > 180 ? 1 : 0;
  return `M ${a.x.toFixed(2)} ${a.y.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${b.x.toFixed(2)} ${b.y.toFixed(2)}`;
}

export function ScoreDial({
  score,
  grade,
  size = 200,
  caption,
  className,
}: {
  score: number | null;
  grade?: string | null;
  size?: number;
  caption?: string;
  className?: string;
}) {
  const cx = 100;
  const cy = 100;
  const r = 82;
  const hasScore = score !== null && score !== undefined;
  const value = hasScore ? Math.max(0, Math.min(100, score)) : 0;
  const tone = hasScore ? scoreTone(value) : null;
  const color = tone ? TONE_COLOR[tone] : "var(--border-strong)";
  const end = START + (SWEEP * value) / 100;
  const g = hasScore ? grade ?? gradeFor(value) : null;
  const boundaries = GRADE_BANDS.filter((b) => b.min > 0).map((b) => b.min);
  const bandLabels = GRADE_BANDS.map((b, i) => {
    const upper = i === 0 ? 100 : GRADE_BANDS[i - 1].min;
    return { grade: b.grade, mid: (b.min + upper) / 2 };
  });

  return (
    <figure className={cn("relative inline-flex flex-col items-center", className)} style={{ width: size }}>
      <svg
        viewBox="0 0 200 172"
        width={size}
        height={(size * 172) / 200}
        role="img"
        aria-label={hasScore ? `Security score ${value} out of 100, grade ${g}, ${TONE_LABEL[tone!]}` : "No score yet"}
      >
        <path d={arcPath(cx, cy, r, START, START + SWEEP)} stroke="#1d2a43" strokeWidth="12" fill="none" strokeLinecap="round" />
        {hasScore && value > 0 && (
          <path d={arcPath(cx, cy, r, START, end)} stroke={color} strokeWidth="12" fill="none" strokeLinecap="round" />
        )}
        {boundaries.map((b) => {
          const deg = START + (SWEEP * b) / 100;
          const p1 = polar(cx, cy, r - 10, deg);
          const p2 = polar(cx, cy, r + 10, deg);
          return <line key={b} x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y} stroke="#0b1221" strokeWidth="2.5" />;
        })}
        {bandLabels.map(({ grade: bg, mid }) => {
          const outer = polar(cx, cy, r - 22, START + (SWEEP * mid) / 100);
          return (
            <text
              key={bg}
              x={outer.x}
              y={outer.y + 3.5}
              textAnchor="middle"
              fontSize="10"
              fontWeight={g === bg ? 700 : 500}
              fill={g === bg ? "#e6ebf4" : "#5f6d86"}
            >
              {bg}
            </text>
          );
        })}
        <text x={cx} y={cy + 8} textAnchor="middle" fontSize="46" fontWeight="600" fill="#e6ebf4" className="tabular" style={{ letterSpacing: "-0.02em" }}>
          {hasScore ? value : "—"}
        </text>
        <text x={cx} y={cy + 30} textAnchor="middle" fontSize="11" fill="#93a0b8">
          {hasScore ? "out of 100" : "not assessed yet"}
        </text>
        {hasScore && (
          <g>
            <rect x={cx - 34} y={cy + 44} width="68" height="22" rx="5" fill="#152036" stroke={color} strokeOpacity="0.55" />
            <text x={cx} y={cy + 59} textAnchor="middle" fontSize="11.5" fontWeight="600" fill="#e6ebf4">
              Grade {g}
            </text>
          </g>
        )}
      </svg>
      {caption && <figcaption className="mt-1 text-center text-xs text-muted-foreground">{caption}</figcaption>}
    </figure>
  );
}

/** Compact score + grade chip for tables. */
export function ScorePill({ score, grade, className }: { score: number | null; grade?: string | null; className?: string }) {
  if (score === null || score === undefined) {
    return <span className={cn("text-sm text-subtle", className)}>No score</span>;
  }
  const tone = scoreTone(score);
  return (
    <span className={cn("inline-flex items-center gap-2 text-sm", className)}>
      <span className="inline-block h-4 w-1 rounded-full" style={{ background: TONE_COLOR[tone] }} aria-hidden />
      <span className="tabular font-semibold">{score}</span>
      <span className="text-muted-foreground">{grade ?? gradeFor(score)}</span>
    </span>
  );
}
