"use client";

import { useState } from "react";
import { Loader2, RotateCw, ThumbsDown, ThumbsUp, Zap } from "lucide-react";
import { ApiError, api, type AttemptOut, type Confidence, type Verdict } from "@/lib/api";
import { useElapsed } from "@/lib/useElapsed";
import { styleFor } from "@/lib/colors";
import type { CardProps } from "./McqCard";
import { ReviewOutcome } from "./ReviewOutcome";
import { SourcePeek } from "./SourcePeek";

type Rating = { verdict: Verdict; confidence: Confidence; label: string; icon: typeof Zap; cls: string };

/** Three self-ratings instead of two: "Knew it" is what lets the scheduler stretch the interval fastest. */
const RATINGS: Rating[] = [
  { verdict: "missed", confidence: 2, label: "Still learning", icon: ThumbsDown, cls: "bg-coral/25 text-rose-900 hover:bg-coral/40" },
  { verdict: "correct", confidence: 2, label: "Got it", icon: ThumbsUp, cls: "bg-sunny/40 text-amber-900 hover:bg-sunny/60" },
  { verdict: "correct", confidence: 3, label: "Knew it cold", icon: Zap, cls: "bg-mint/40 text-emerald-900 hover:bg-mint/60" },
];

export function Flashcard({ q, onAnswer }: CardProps) {
  const [flipped, setFlipped] = useState(false);
  const [rated, setRated] = useState<Rating | null>(null);
  const [attempt, setAttempt] = useState<AttemptOut | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const elapsed = useElapsed();
  const s = styleFor(q.source.color);

  const rate = async (r: Rating) => {
    if (rated) return;
    setRated(r);
    setSaving(true);
    try {
      const a = await api.recordAttempt({
        question_id: q.id,
        verdict: r.verdict,
        confidence: r.confidence,
        time_ms: elapsed(),
      });
      setAttempt(a);
      onAnswer(a.verdict, a);
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.message : "backend offline");
      onAnswer(r.verdict, null);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className={`cp-flip h-64 w-full cursor-pointer select-none sm:h-72 ${flipped ? "is-flipped" : ""}`} onClick={() => setFlipped((f) => !f)}>
        <div className="cp-flip-inner h-full w-full">
          <div className={`cp-flip-face flex flex-col items-center justify-center rounded-3xl ${s.bg} p-8 text-center shadow-card`}>
            <span className="mb-3 rounded-full bg-white/70 px-3 py-0.5 text-[11px] font-bold uppercase tracking-wider text-ink/70">{q.concept}</span>
            <p className="text-xl font-semibold leading-snug text-ink md:text-2xl">{q.prompt}</p>
            <span className="mt-6 inline-flex items-center gap-1.5 text-xs font-semibold text-ink/60">
              <RotateCw className="h-3.5 w-3.5" /> tap to flip
            </span>
          </div>
          <div className="cp-flip-face cp-flip-back flex flex-col items-center justify-center rounded-3xl border-2 border-line bg-white p-8 text-center shadow-card">
            <p className="text-base leading-relaxed text-ink md:text-lg">{q.answer}</p>
          </div>
        </div>
      </div>

      {flipped && !rated && (
        <div className="animate-pop flex flex-wrap items-center justify-center gap-3">
          {RATINGS.map((r) => {
            const Icon = r.icon;
            return (
              <button
                key={r.label}
                onClick={() => rate(r)}
                className={`inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold transition ${r.cls}`}
              >
                <Icon className="h-4 w-4" /> {r.label}
              </button>
            );
          })}
        </div>
      )}
      {rated && (
        <div className="animate-pop space-y-3">
          {saving ? (
            <p className="inline-flex items-center gap-1.5 text-xs text-ink-soft">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Updating your schedule…
            </p>
          ) : (
            <ReviewOutcome a={attempt} saveError={saveError} />
          )}
          <SourcePeek q={q} quote={q.answer !== q.evidence} />
        </div>
      )}
    </div>
  );
}
