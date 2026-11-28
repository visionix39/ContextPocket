"use client";

import { useState } from "react";
import Link from "next/link";
import useSWR, { mutate } from "swr";
import { CheckCircle2, Loader2, RefreshCw, Search, ShieldCheck } from "lucide-react";
import { ApiError, api, type RetrievalEval } from "@/lib/api";

/** Milestone 4 quality checks: are questions grounded, and does retrieval find the right passage? */
export function QualityPanel() {
  return (
    <section className="grid gap-4 lg:grid-cols-2">
      <SupportCard />
      <RetrievalCard />
    </section>
  );
}

function SupportCard() {
  const { data, error } = useSWR("eval-support", api.supportSummary);
  const [busy, setBusy] = useState(false);

  const recheck = async () => {
    setBusy(true);
    try {
      const fresh = await api.recheckSupport();
      await mutate("eval-support", fresh, { revalidate: false });
    } finally {
      setBusy(false);
    }
  };

  const pct = data && data.total ? Math.round((data.supported / data.total) * 100) : null;

  return (
    <div className="cp-card p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 font-semibold text-ink">
            <ShieldCheck className="h-4 w-4 text-grape" /> Question grounding
          </h3>
          <p className="mt-1 text-xs leading-relaxed text-ink-soft">
            Every question quotes a sentence from your notes. This check asks the harder question: does that sentence actually
            back the answer? It compares the answer&apos;s key terms and meaning with the quote. Unsupported items are dropped
            at generation time and kept out of your review queue.
          </p>
        </div>
        <button
          onClick={recheck}
          disabled={busy || !data}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-grape-soft px-3 py-1.5 text-xs font-semibold text-grape transition hover:bg-lavender/60 disabled:opacity-50"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} Re-check all
        </button>
      </div>

      {error && <p className="mt-3 text-sm text-rose-700">Couldn&apos;t load the grounding summary.</p>}
      {data && (
        <>
          <div className="mt-4 grid grid-cols-3 gap-2 text-center">
            <Tile label="Supported" value={data.supported} cls="bg-mint/30 text-emerald-900" />
            <Tile label="Weak" value={data.weak} cls="bg-sunny/40 text-amber-900" />
            <Tile label="Unsupported" value={data.unsupported} cls="bg-coral/25 text-rose-900" />
          </div>
          <p className="mt-2 text-xs text-ink-soft">
            {data.total === 0
              ? "No questions yet."
              : `${pct}% of ${data.total} questions are fully supported by their quoted evidence.`}
          </p>
          {data.flagged.length > 0 && (
            <details className="mt-3">
              <summary className="cursor-pointer text-xs font-semibold text-grape">Show {data.flagged.length} flagged</summary>
              <ul className="mt-2 space-y-2">
                {data.flagged.map((f) => (
                  <li key={f.id} className="rounded-2xl bg-canvas p-3 text-xs">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`rounded-full px-2 py-0.5 font-bold ${f.support === "weak" ? "bg-sunny/50 text-amber-900" : "bg-coral/30 text-rose-900"}`}>
                        {f.support} · {Math.round(f.support_score * 100)}%
                      </span>
                      <span className="text-ink-soft">{f.generator === "llm" ? "local LLM" : "rules"} · {f.kind}</span>
                      <Link href={`/study/${f.set_id}`} className="ml-auto font-semibold text-grape hover:underline">
                        {f.set_title}
                      </Link>
                    </div>
                    <p className="mt-1.5 font-medium text-ink">{f.prompt}</p>
                    <p className="text-ink-soft">
                      Answer: <span className="text-ink">{f.answer}</span>
                    </p>
                    <p className="mt-1 border-l-2 border-ink/20 pl-2 italic text-ink/70">“{f.evidence}”</p>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
    </div>
  );
}

function RetrievalCard() {
  const [result, setResult] = useState<RetrievalEval | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.runRetrievalEval(5));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Evaluation failed.");
    } finally {
      setBusy(false);
    }
  };

  const misses = result?.items.filter((i) => !i.relevant) ?? [];
  const late = result?.items.filter((i) => i.rank && i.rank > 1) ?? [];
  const nothingFound = result && result.n > 0 && (result.hit_at_k ?? 0) === 0;

  return (
    <div className="cp-card p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 font-semibold text-ink">
            <Search className="h-4 w-4 text-grape" /> Retrieval quality
          </h3>
          <p className="mt-1 text-xs leading-relaxed text-ink-soft">
            A curated set of questions over the bundled sample notes, each naming the passage that answers it. We run the
            app&apos;s own search and report how often the right passage comes first (Hit@1), in the top 3, in the top 5, and the
            mean reciprocal rank.
          </p>
        </div>
        <button
          onClick={run}
          disabled={busy}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-grape px-3 py-1.5 text-xs font-semibold text-white shadow-soft transition hover:bg-grape-dark disabled:opacity-50"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />} Run evaluation
        </button>
      </div>

      {error && <p className="mt-3 text-sm text-rose-700">{error}</p>}
      {result && (
        <>
          <div className="mt-4 grid grid-cols-4 gap-2 text-center">
            <Tile label="Hit@1" value={pct(result.hit_at_1)} cls="bg-lavender/30 text-grape" />
            <Tile label="Hit@3" value={pct(result.hit_at_3)} cls="bg-aqua/30 text-cyan-900" />
            <Tile label={`Hit@${result.k}`} value={pct(result.hit_at_k)} cls="bg-mint/30 text-emerald-900" />
            <Tile label="MRR" value={result.mrr === null ? "–" : result.mrr.toFixed(2)} cls="bg-sunny/40 text-amber-900" />
          </div>
          <p className="mt-2 text-xs text-ink-soft">
            {result.n} questions from <code className="rounded bg-canvas px-1">{result.eval_set}</code>.
            {nothingFound && " Nothing matched: load the sample notes first (backend/scripts/seed.py)."}
          </p>
          {(misses.length > 0 || late.length > 0) && (
            <details className="mt-3">
              <summary className="cursor-pointer text-xs font-semibold text-grape">
                {misses.length} missed · {late.length} found below rank 1
              </summary>
              <ul className="mt-2 space-y-1.5 text-xs">
                {[...misses, ...late].map((i) => (
                  <li key={i.id} className="rounded-xl bg-canvas px-3 py-2">
                    <span className={`mr-2 rounded-full px-1.5 py-0.5 font-bold ${i.rank ? "bg-sunny/50 text-amber-900" : "bg-coral/30 text-rose-900"}`}>
                      {i.rank ? `rank ${i.rank}` : "miss"}
                    </span>
                    <span className="text-ink">{i.question}</span>
                    {i.top[0] && <span className="text-ink-soft"> → top hit: {i.top[0].document_title}</span>}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
    </div>
  );
}

function pct(v: number | null) {
  return v === null ? "–" : `${Math.round(v * 100)}%`;
}

function Tile({ label, value, cls }: { label: string; value: number | string; cls: string }) {
  return (
    <div className={`rounded-2xl ${cls} px-2 py-2.5`}>
      <div className="text-lg font-bold leading-none">{value}</div>
      <div className="mt-1 text-[10px] font-semibold uppercase tracking-wider opacity-80">{label}</div>
    </div>
  );
}
