"use client";

import Link from "next/link";
import { mutate } from "swr";
import { useEffect } from "react";
import { ArrowRight, CalendarClock, RotateCcw } from "lucide-react";
import { formatDue, type AttemptOut, type Question } from "@/lib/api";
import { Confetti, Trophy } from "../illustrations/Trophy";
import { Pocket } from "../illustrations/Pocket";
import { StatusBadge } from "./ReviewOutcome";
import type { SessionResult } from "./StudySession";

export function SessionSummary({
  questions,
  results,
  onRestart,
  back,
  mode,
}: {
  questions: Question[];
  results: Record<number, SessionResult>;
  onRestart: () => void;
  back: { href: string; label: string };
  mode: "set" | "review";
}) {
  // the session changed concept states, so refresh the pages that show them
  // (not "review-session": that is this session's own queue snapshot)
  useEffect(() => {
    mutate(
      (key) =>
        typeof key === "string" &&
        (key.startsWith("review-queue") || key.startsWith("review-stats") || key.startsWith("review-concepts") || key === "health"),
    );
  }, []);

  const tally = { correct: 0, partial: 0, missed: 0 };
  for (const r of Object.values(results)) tally[r.verdict] += 1;
  const answered = tally.correct + tally.partial + tally.missed;
  const pct = answered ? Math.round(((tally.correct + tally.partial * 0.5) / answered) * 100) : 0;

  // one row per concept: the state after its *last* attempt in this session
  const latest = new Map<number, AttemptOut>();
  for (const q of questions) {
    const a = results[q.id]?.attempt;
    if (a) latest.set(a.concept.id, a);
  }
  for (const r of Object.values(results)) if (r.attempt && !latest.has(r.attempt.concept.id)) latest.set(r.attempt.concept.id, r.attempt);
  const outcomes = [...latest.values()].sort((a, b) => a.concept.mastery - b.concept.mastery);
  const weak = outcomes.filter((a) => a.concept.status === "weak" || a.concept.status === "shaky");
  const improved = outcomes.filter((a) => rank(a.concept.status) > rank(a.previous_status));
  const nextUp = outcomes
    .filter((a) => a.schedule.due_at)
    .sort((a, b) => new Date(a.schedule.due_at!).getTime() - new Date(b.schedule.due_at!).getTime())
    .slice(0, 3);
  const great = pct >= 80;
  const unsaved = Object.values(results).filter((r) => !r.attempt).length;

  return (
    <div className="cp-card relative overflow-hidden p-8 text-center md:p-10">
      {great && <Confetti />}
      <div className="mx-auto flex max-w-lg flex-col items-center">
        {great ? <Trophy className="h-40 w-40 animate-float" /> : <Pocket mood={pct >= 50 ? "happy" : "thinking"} className="h-32 w-32 animate-float" />}
        <h2 className="mt-4 text-2xl font-semibold text-ink">
          {mode === "review"
            ? great
              ? "Review done — brilliant!"
              : pct >= 50
                ? "Review done — nice work"
                : "Review done. A few need another look"
            : great
              ? "Brilliant session!"
              : pct >= 50
                ? "Solid work — keep going"
                : "Good start. Let's revisit a few"}
        </h2>
        <p className="mt-1 text-ink-soft">
          You scored <span className="font-bold text-grape">{pct}%</span> across {answered} {answered === 1 ? "question" : "questions"}.
        </p>

        <div className="mt-6 grid w-full grid-cols-3 gap-3">
          <Stat label="Got it" value={tally.correct} cls="bg-mint/30 text-emerald-900" />
          <Stat label="Partly" value={tally.partial} cls="bg-sunny/40 text-amber-900" />
          <Stat label="Missed" value={tally.missed} cls="bg-coral/25 text-rose-900" />
        </div>

        {improved.length > 0 && (
          <div className="mt-6 w-full rounded-2xl bg-mint/15 p-4 text-left">
            <div className="text-xs font-semibold uppercase tracking-wider text-emerald-800">Levelled up</div>
            <ul className="mt-2 space-y-1.5">
              {improved.map((a) => (
                <li key={a.concept.id} className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="font-semibold text-ink">{a.concept.concept}</span>
                  <StatusBadge status={a.previous_status} className="opacity-60" />
                  <ArrowRight className="h-3 w-3 text-ink-soft" />
                  <StatusBadge status={a.concept.status} />
                </li>
              ))}
            </ul>
          </div>
        )}

        {weak.length > 0 && (
          <div className="mt-4 w-full rounded-2xl bg-canvas p-4 text-left">
            <div className="text-xs font-semibold uppercase tracking-wider text-ink-soft">Worth another look</div>
            <ul className="mt-2 space-y-2">
              {weak.map((a) => (
                <li key={a.concept.id} className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                  <span className="font-semibold text-ink">{a.concept.concept}</span>
                  <StatusBadge status={a.concept.status} />
                  <span className="text-xs text-ink-soft">{a.concept.reason}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {nextUp.length > 0 && (
          <div className="mt-4 w-full rounded-2xl border border-line bg-white p-4 text-left">
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink-soft">
              <CalendarClock className="h-3.5 w-3.5" /> Coming back
            </div>
            <ul className="mt-2 grid gap-1.5 text-sm sm:grid-cols-3">
              {nextUp.map((a) => (
                <li key={a.concept.id} className="truncate">
                  <span className="font-semibold text-ink">{a.concept.concept}</span>
                  <span className="text-ink-soft"> · {formatDue(a.schedule.due_at)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {unsaved > 0 && (
          <p className="mt-4 text-xs text-rose-700">
            {unsaved} {unsaved === 1 ? "answer wasn't" : "answers weren't"} saved (backend offline), so {unsaved === 1 ? "it won't" : "they won't"} count towards your schedule.
          </p>
        )}

        <div className="mt-8 flex flex-wrap justify-center gap-3">
          {mode === "set" && (
            <button
              onClick={onRestart}
              className="inline-flex items-center gap-2 rounded-full bg-grape px-5 py-2.5 text-sm font-semibold text-white shadow-soft transition hover:bg-grape-dark"
            >
              <RotateCcw className="h-4 w-4" /> Study again
            </button>
          )}
          <Link
            href={back.href}
            className={`rounded-full px-5 py-2.5 text-sm font-semibold transition ${
              mode === "review" ? "bg-grape text-white shadow-soft hover:bg-grape-dark" : "bg-grape-soft text-grape hover:bg-lavender/60"
            }`}
          >
            {back.label}
          </Link>
        </div>
      </div>
    </div>
  );
}

function rank(status: AttemptOut["concept"]["status"]) {
  return ["weak", "shaky", "new", "solid", "mastered"].indexOf(status);
}

function Stat({ label, value, cls }: { label: string; value: number; cls: string }) {
  return (
    <div className={`rounded-2xl ${cls} p-3`}>
      <div className="text-2xl font-bold">{value}</div>
      <div className="text-xs font-semibold uppercase tracking-wider opacity-80">{label}</div>
    </div>
  );
}
