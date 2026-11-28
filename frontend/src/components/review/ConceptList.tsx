"use client";

import { useState } from "react";
import { CalendarClock } from "lucide-react";
import { formatDue, type ConceptState, type ConceptStatus } from "@/lib/api";
import { styleFor } from "@/lib/colors";
import { STATUS_META, StatusBadge } from "../study/ReviewOutcome";

const ORDER: ConceptStatus[] = ["weak", "shaky", "solid", "mastered", "new"];

/** Every concept the student has practised, weakest first, with the reason in plain words. */
export function ConceptList({ concepts, showSubject }: { concepts: ConceptState[]; showSubject: boolean }) {
  const [filter, setFilter] = useState<ConceptStatus | "all">("all");
  const counts = ORDER.reduce<Record<string, number>>((acc, s) => ({ ...acc, [s]: concepts.filter((c) => c.status === s).length }), {});
  const shown = (filter === "all" ? concepts : concepts.filter((c) => c.status === filter)).slice().sort(
    (a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || a.mastery - b.mastery || a.concept.localeCompare(b.concept),
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Chip on={filter === "all"} onClick={() => setFilter("all")}>
          All · {concepts.length}
        </Chip>
        {ORDER.filter((s) => counts[s]).map((s) => (
          <Chip key={s} on={filter === s} onClick={() => setFilter(s)}>
            <span className={`h-1.5 w-1.5 rounded-full ${STATUS_META[s].dot}`} /> {STATUS_META[s].label} · {counts[s]}
          </Chip>
        ))}
      </div>

      <ul className="cp-card divide-y divide-line/70">
        {shown.map((c) => (
          <ConceptRow key={c.id} c={c} showSubject={showSubject} />
        ))}
        {shown.length === 0 && <li className="p-6 text-center text-sm text-ink-soft">Nothing here yet.</li>}
      </ul>
    </div>
  );
}

function ConceptRow({ c, showSubject }: { c: ConceptState; showSubject: boolean }) {
  const s = styleFor(c.color);
  const meta = STATUS_META[c.status];
  return (
    <li className="grid gap-x-4 gap-y-2 p-4 sm:grid-cols-[1fr_140px_auto] sm:items-center">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          {showSubject && <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${s.dot}`} title={c.subject} />}
          <span className="truncate font-semibold text-ink">{c.concept}</span>
          <StatusBadge status={c.status} />
        </div>
        <p className="mt-1 text-xs text-ink-soft">
          {c.reason}
          {c.attempts > 0 && (
            <>
              {" "}
              · {c.correct}/{c.attempts} right
              {c.overconfident > 0 && <span className="text-rose-700"> · certain-but-wrong ×{c.overconfident}</span>}
            </>
          )}
        </p>
      </div>
      <div className="flex items-center gap-2" title={`Mastery ${Math.round(c.mastery * 100)}% — recent attempts count more, easy misses count against you more`}>
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-canvas">
          <div className={`h-full rounded-full ${meta.bar} transition-all`} style={{ width: `${Math.round(c.mastery * 100)}%` }} />
        </div>
        <span className="w-9 text-right text-xs font-semibold text-ink-soft">{Math.round(c.mastery * 100)}%</span>
      </div>
      <div className="flex items-center gap-3 text-xs text-ink-soft">
        <span className="flex items-center gap-0.5" title="Last attempts, oldest first">
          {c.recent.map((v, i) => (
            <span
              key={i}
              className={`h-2 w-2 rounded-full ${v === "correct" ? "bg-mint" : v === "partial" ? "bg-sunny" : "bg-coral"}`}
            />
          ))}
        </span>
        {c.due_at && (
          <span className="inline-flex items-center gap-1 whitespace-nowrap">
            <CalendarClock className="h-3.5 w-3.5" /> {formatDue(c.due_at)}
          </span>
        )}
      </div>
    </li>
  );
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold transition ${
        on ? "bg-grape text-white shadow-soft" : "bg-white text-ink-soft shadow-soft hover:text-grape"
      }`}
    >
      {children}
    </button>
  );
}
