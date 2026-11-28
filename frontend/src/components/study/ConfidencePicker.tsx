"use client";

import { HelpCircle, Smile, Zap } from "lucide-react";
import type { Confidence } from "@/lib/api";

export const CONFIDENCE_META: Record<Confidence, { label: string; icon: typeof Zap; cls: string }> = {
  1: { label: "Guessing", icon: HelpCircle, cls: "bg-coral/20 text-rose-900 ring-coral/50" },
  2: { label: "Fairly sure", icon: Smile, cls: "bg-sunny/40 text-amber-900 ring-sunny/70" },
  3: { label: "Certain", icon: Zap, cls: "bg-mint/40 text-emerald-900 ring-mint/70" },
};

/**
 * Asked *before* the answer is revealed. Confidence changes how the scheduler
 * treats the result: being certain and wrong is the strongest "weak concept"
 * signal there is, and a lucky guess only barely counts.
 */
export function ConfidencePicker({
  value,
  onChange,
  disabled = false,
}: {
  value: Confidence | null;
  onChange: (c: Confidence) => void;
  disabled?: boolean;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2" role="radiogroup" aria-label="How sure are you?">
      <span className="text-xs font-semibold text-ink-soft">How sure are you?</span>
      {([1, 2, 3] as Confidence[]).map((c) => {
        const m = CONFIDENCE_META[c];
        const Icon = m.icon;
        const on = value === c;
        return (
          <button
            key={c}
            type="button"
            role="radio"
            aria-checked={on}
            disabled={disabled}
            onClick={() => onChange(c)}
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold transition ${
              on ? `${m.cls} ring-2` : "bg-white text-ink-soft ring-1 ring-line hover:text-ink"
            } disabled:opacity-60`}
          >
            <Icon className="h-3.5 w-3.5" /> {m.label}
          </button>
        );
      })}
    </div>
  );
}
