"use client";

import { ArrowRight, CalendarClock } from "lucide-react";
import type { AttemptOut, ConceptStatus } from "@/lib/api";
import { formatDue } from "@/lib/api";

export const STATUS_META: Record<ConceptStatus, { label: string; cls: string; dot: string; bar: string }> = {
  new: { label: "New", cls: "bg-canvas text-ink-soft", dot: "bg-ink-soft/40", bar: "bg-ink-soft/40" },
  weak: { label: "Weak", cls: "bg-coral/25 text-rose-900", dot: "bg-coral", bar: "bg-coral" },
  shaky: { label: "Shaky", cls: "bg-sunny/50 text-amber-900", dot: "bg-sunny", bar: "bg-sunny" },
  solid: { label: "Solid", cls: "bg-mint/40 text-emerald-900", dot: "bg-mint", bar: "bg-mint" },
  mastered: { label: "Mastered", cls: "bg-lavender/40 text-grape", dot: "bg-grape", bar: "bg-grape" },
};

export function StatusBadge({ status, className = "" }: { status: ConceptStatus; className?: string }) {
  const m = STATUS_META[status];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${m.cls} ${className}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${m.dot}`} /> {m.label}
    </span>
  );
}

/** What this attempt did to the concept and when it comes back. Shown under every answered card. */
export function ReviewOutcome({ a, saveError }: { a: AttemptOut | null; saveError?: string | null }) {
  if (saveError) {
    return <p className="text-xs text-rose-700">Couldn&apos;t save this attempt ({saveError}), so it won&apos;t count towards your review schedule.</p>;
  }
  if (!a) return null;
  const changed = a.previous_status !== a.concept.status;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-2xl border border-line bg-white px-3.5 py-2.5 text-xs text-ink-soft">
      <span className="inline-flex items-center gap-1.5">
        <span className="font-semibold text-ink">{a.concept.concept}</span>
        {changed && (
          <>
            <StatusBadge status={a.previous_status} className="opacity-60" />
            <ArrowRight className="h-3 w-3" />
          </>
        )}
        <StatusBadge status={a.concept.status} />
      </span>
      <span className="inline-flex items-center gap-1.5">
        <CalendarClock className="h-3.5 w-3.5" />
        Next review {formatDue(a.schedule.due_at)}
      </span>
      <span className="basis-full text-[11px] text-ink-soft/80 sm:basis-auto">{a.schedule.explanation}</span>
    </div>
  );
}
