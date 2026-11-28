import type { ReviewStats } from "@/lib/api";

/** Two weeks of practice as little bars: full height = attempts, filled part = correct. */
export function ActivityStrip({ days }: { days: ReviewStats["days"] }) {
  const max = Math.max(1, ...days.map((d) => d.attempts));
  return (
    <div className="flex h-16 items-end gap-1.5" aria-label="Attempts per day for the last two weeks">
      {days.map((d) => {
        const h = d.attempts ? Math.max(8, (d.attempts / max) * 100) : 4;
        const ok = d.attempts ? (d.correct / d.attempts) * 100 : 0;
        const label = new Date(d.date + "T00:00:00Z").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
        return (
          <div
            key={d.date}
            className="relative flex-1 overflow-hidden rounded-md bg-lavender/30"
            style={{ height: `${h}%` }}
            title={`${label}: ${d.attempts} answered, ${d.correct} right`}
          >
            <div className="absolute inset-x-0 bottom-0 bg-grape/80" style={{ height: `${ok}%` }} />
          </div>
        );
      })}
    </div>
  );
}
