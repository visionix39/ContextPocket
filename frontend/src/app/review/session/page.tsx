"use client";

import { Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
import { ArrowLeft } from "lucide-react";
import { api, type QueueBucket } from "@/lib/api";
import { StudySession } from "@/components/study/StudySession";
import { Pocket } from "@/components/illustrations/Pocket";

function ReviewSessionInner() {
  const params = useSearchParams();
  const subject = params.get("subject") ?? undefined;
  const key = subject ? `?subject=${encodeURIComponent(subject)}` : "";
  // snapshot the queue for this session: answering cards must not reshuffle it under the student
  const { data: queue, error } = useSWR(`review-session${key}`, () => api.reviewQueue(subject, 12), {
    revalidateOnFocus: false,
    revalidateIfStale: false,
    revalidateOnReconnect: false,
  });

  if (error) {
    return (
      <div className="cp-card flex flex-col items-center gap-3 p-10 text-center">
        <Pocket mood="sleepy" className="h-24 w-24" />
        <p className="text-ink-soft">Couldn&apos;t load today&apos;s queue. Is the backend running?</p>
        <Link href="/review" className="rounded-full bg-grape px-5 py-2 text-sm font-semibold text-white">
          Back to review
        </Link>
      </div>
    );
  }
  if (!queue) {
    return (
      <div className="flex flex-col items-center gap-3 py-20 text-ink-soft">
        <Pocket mood="thinking" className="h-20 w-20 animate-bounce-soft" />
        Picking today&apos;s cards…
      </div>
    );
  }
  if (queue.items.length === 0) {
    return (
      <div className="cp-card flex flex-col items-center gap-3 p-10 text-center">
        <Pocket mood="happy" className="h-24 w-24" />
        <p className="text-ink-soft">Nothing in the queue right now.</p>
        <Link href={`/review${key}`} className="rounded-full bg-grape px-5 py-2 text-sm font-semibold text-white">
          Back to review
        </Link>
      </div>
    );
  }

  const questions = queue.items.map((i) => i.question);
  const reasons: Record<number, { bucket: QueueBucket; reason: string }> = {};
  for (const i of queue.items) reasons[i.question.id] = { bucket: i.bucket, reason: i.reason };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header className="flex items-start gap-3">
        <Link href={`/review${key}`} className="mt-1 rounded-full p-2 text-ink-soft hover:bg-white hover:text-grape" aria-label="Back to review">
          <ArrowLeft className="h-5 w-5" />
        </Link>
        <div>
          <h1 className="text-2xl font-semibold text-ink md:text-3xl">Today&apos;s review{subject ? ` · ${subject}` : ""}</h1>
          <p className="text-sm text-ink-soft">
            {queue.items.length} cards · {queue.weak} weak · {queue.due} due · {queue.new} new
          </p>
        </div>
      </header>
      <StudySession questions={questions} reasons={reasons} mode="review" back={{ href: `/review${key}`, label: "Back to review" }} />
    </div>
  );
}

export default function ReviewSessionPage() {
  return (
    <Suspense fallback={<div className="h-40" />}>
      <ReviewSessionInner />
    </Suspense>
  );
}
