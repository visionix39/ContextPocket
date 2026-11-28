"use client";

import { useState } from "react";
import { Check, Loader2, X } from "lucide-react";
import { ApiError, api, type AttemptOut, type Confidence, type Question, type Verdict } from "@/lib/api";
import { useElapsed } from "@/lib/useElapsed";
import { ConfidencePicker } from "./ConfidencePicker";
import { ReviewOutcome } from "./ReviewOutcome";
import { SourcePeek } from "./SourcePeek";

export type CardProps = {
  q: Question;
  onAnswer: (verdict: Verdict, attempt: AttemptOut | null) => void;
};

export function McqCard({ q, onAnswer }: CardProps) {
  const [picked, setPicked] = useState<string | null>(null);
  const [confidence, setConfidence] = useState<Confidence | null>(null);
  const [attempt, setAttempt] = useState<AttemptOut | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const elapsed = useElapsed();
  const done = picked !== null;
  const correct = picked === q.answer;

  const pick = async (opt: string) => {
    if (done) return;
    setPicked(opt);
    setSaving(true);
    const verdict: Verdict = opt === q.answer ? "correct" : "missed";
    try {
      const a = await api.recordAttempt({
        question_id: q.id,
        answer: opt,
        confidence: confidence ?? undefined,
        time_ms: elapsed(),
      });
      setAttempt(a);
      onAnswer(a.verdict, a);
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.message : "backend offline");
      onAnswer(verdict, null);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <p className="text-lg font-medium leading-relaxed text-ink md:text-xl">{q.prompt}</p>
      <ConfidencePicker value={confidence} onChange={setConfidence} disabled={done} />
      <div className="grid gap-2.5 sm:grid-cols-2">
        {q.options.map((opt, i) => {
          const isAnswer = opt === q.answer;
          const isPicked = opt === picked;
          let cls = "border-line bg-white hover:border-grape hover:bg-grape-soft";
          if (done && isAnswer) cls = "border-emerald-400 bg-mint/30 text-emerald-900";
          else if (done && isPicked) cls = "animate-shake border-rose-400 bg-coral/25 text-rose-900";
          else if (done) cls = "border-line bg-white opacity-60";
          return (
            <button
              key={opt}
              onClick={() => pick(opt)}
              disabled={done}
              className={`flex items-center gap-3 rounded-2xl border-2 px-4 py-3 text-left text-sm font-medium transition ${cls}`}
            >
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-canvas text-xs font-bold text-ink-soft">
                {done && isAnswer ? <Check className="h-3.5 w-3.5 text-emerald-700" /> : done && isPicked ? <X className="h-3.5 w-3.5 text-rose-700" /> : String.fromCharCode(65 + i)}
              </span>
              {opt}
            </button>
          );
        })}
      </div>
      {done && (
        <div className="animate-pop space-y-3">
          <p className={`text-sm font-semibold ${correct ? "text-emerald-700" : "text-rose-700"}`}>
            {correct ? "Nice! That's right." : `Not quite — the answer is “${q.answer}”.`}
            {!correct && confidence === 3 && <span className="ml-1 font-normal text-ink-soft">You were certain, so this concept is flagged as weak.</span>}
          </p>
          {q.explanation && <p className="text-sm leading-relaxed text-ink-soft">{q.explanation}</p>}
          {saving ? (
            <p className="inline-flex items-center gap-1.5 text-xs text-ink-soft">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Updating your schedule…
            </p>
          ) : (
            <ReviewOutcome a={attempt} saveError={saveError} />
          )}
          <SourcePeek q={q} />
        </div>
      )}
    </div>
  );
}
