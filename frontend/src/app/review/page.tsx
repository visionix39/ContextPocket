"use client";

import { Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import useSWR from "swr";
import { AlertTriangle, CalendarCheck, Flame, Play, Sparkles, Target } from "lucide-react";
import { api, formatDue } from "@/lib/api";
import { Pocket } from "@/components/illustrations/Pocket";
import { StatTile } from "@/components/StatTile";
import { EmptyState } from "@/components/EmptyState";
import { ActivityStrip } from "@/components/review/ActivityStrip";
import { ConceptList } from "@/components/review/ConceptList";
import { HowItWorks } from "@/components/review/HowItWorks";

function ReviewPageInner() {
  const router = useRouter();
  const params = useSearchParams();
  const subject = params.get("subject") ?? undefined;
  const key = subject ? `?subject=${encodeURIComponent(subject)}` : "";

  const { data: subjects } = useSWR("subjects", api.subjects);
  const { data: queue } = useSWR(`review-queue${key}`, () => api.reviewQueue(subject, 12));
  const { data: stats } = useSWR(`review-stats${key}`, () => api.reviewStats(subject));
  const { data: concepts } = useSWR(`review-concepts${key}`, () => api.reviewConcepts(subject));

  const pick = (s?: string) => router.replace(s ? `/review?subject=${encodeURIComponent(s)}` : "/review");

  const ready = queue ? queue.weak + queue.due + queue.new : 0;
  const nothingToPractise = queue && queue.total_concepts === 0;
  const caughtUp = queue && !nothingToPractise && ready === 0;
  const mood = !queue ? "thinking" : queue.weak > 0 ? "thinking" : caughtUp ? "happy" : "happy";

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold text-ink">Review</h1>
          <p className="mt-1 text-ink-soft">A short daily queue that puts your weak spots first. Every card says why it&apos;s here.</p>
        </div>
        {subjects && subjects.length > 1 && (
          <div className="flex flex-wrap gap-2">
            <Chip on={!subject} onClick={() => pick()}>
              All classes
            </Chip>
            {subjects.map((s) => (
              <Chip key={s.subject} on={subject === s.subject} onClick={() => pick(s.subject)}>
                {s.subject}
              </Chip>
            ))}
          </div>
        )}
      </header>

      {/* today's queue */}
      {nothingToPractise ? (
        <EmptyState
          title="Nothing to review yet"
          body="Make a practice set first. Once you've answered a few questions, ContextPocket will schedule when each concept should come back."
          cta={{ href: subject ? `/study?subject=${encodeURIComponent(subject)}` : "/study", label: "Make a quiz" }}
        />
      ) : (
        <section className="cp-card relative overflow-hidden p-6 md:p-8">
          <div className="grid items-center gap-6 md:grid-cols-[auto_1fr_auto]">
            <Pocket mood={mood} className={`h-24 w-24 ${queue ? "animate-float" : "animate-bounce-soft"}`} />
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-ink-soft">Today&apos;s queue{subject ? ` · ${subject}` : ""}</div>
              {!queue ? (
                <p className="mt-1 text-2xl font-semibold text-ink">Checking what&apos;s due…</p>
              ) : caughtUp ? (
                <>
                  <p className="mt-1 text-2xl font-semibold text-ink">You&apos;re all caught up! 🎉</p>
                  <p className="mt-1 text-sm text-ink-soft">
                    Next review {formatDue(queue.next_due_at)}.{queue.ahead > 0 && " You can practise ahead of schedule if you like."}
                  </p>
                </>
              ) : (
                <>
                  <p className="mt-1 text-2xl font-semibold text-ink">
                    {ready} {ready === 1 ? "card" : "cards"} ready for you
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs font-semibold">
                    {queue.weak > 0 && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-coral/20 px-2.5 py-1 text-rose-900">
                        <AlertTriangle className="h-3.5 w-3.5" /> {queue.weak} weak
                      </span>
                    )}
                    {queue.due > 0 && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-sunny/40 px-2.5 py-1 text-amber-900">
                        <CalendarCheck className="h-3.5 w-3.5" /> {queue.due} due
                      </span>
                    )}
                    {queue.new > 0 && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-aqua/30 px-2.5 py-1 text-cyan-900">
                        <Sparkles className="h-3.5 w-3.5" /> {queue.new} new
                      </span>
                    )}
                  </div>
                </>
              )}
            </div>
            {queue && queue.items.length > 0 && (
              <Link
                href={`/review/session${key}`}
                className="inline-flex items-center gap-2 self-center rounded-full bg-grape px-6 py-3 text-sm font-semibold text-white shadow-soft transition hover:bg-grape-dark"
              >
                <Play className="h-4 w-4" /> {caughtUp ? "Practise ahead" : `Start review (${queue.items.length})`}
              </Link>
            )}
          </div>
        </section>
      )}

      {/* stats */}
      {stats && stats.total_concepts > 0 && (
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatTile icon={Flame} label="Day streak" value={stats.streak_days} hint={stats.streak_days ? "keep it going" : "answer one card today"} tone="coral" />
          <StatTile icon={CalendarCheck} label="Today" value={`${stats.today_correct}/${stats.today_attempts}`} hint="right / answered" tone="sunny" />
          <StatTile
            icon={Target}
            label="7-day accuracy"
            value={stats.accuracy_7d === null ? "–" : `${Math.round(stats.accuracy_7d * 100)}%`}
            hint={stats.accuracy_7d === null ? "no attempts this week" : undefined}
            tone="mint"
          />
          <StatTile icon={AlertTriangle} label="Weak concepts" value={stats.by_status.weak} hint={`${stats.total_concepts} tracked`} tone="lavender" />
        </section>
      )}

      {stats && stats.days.some((d) => d.attempts) && (
        <section className="cp-card p-5">
          <div className="mb-3 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-ink-soft">
            <span>Last two weeks</span>
            <span className="normal-case tracking-normal">bar = answered · filled = right</span>
          </div>
          <ActivityStrip days={stats.days} />
        </section>
      )}

      {/* concepts */}
      {concepts && concepts.length > 0 && (
        <section>
          <h2 className="mb-4 text-xl font-semibold text-ink">Your concepts</h2>
          <ConceptList concepts={concepts} showSubject={!subject} />
        </section>
      )}

      <HowItWorks />
    </div>
  );
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${on ? "bg-grape text-white shadow-soft" : "bg-white text-ink-soft shadow-soft hover:text-grape"}`}
    >
      {children}
    </button>
  );
}

export default function ReviewPage() {
  return (
    <Suspense fallback={<div className="h-40" />}>
      <ReviewPageInner />
    </Suspense>
  );
}
