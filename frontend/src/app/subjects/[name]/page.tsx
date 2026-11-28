"use client";

import { Suspense } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { ArrowLeft, CalendarCheck, GraduationCap, Waypoints } from "lucide-react";
import { api } from "@/lib/api";
import { colorForSubject, styleFor } from "@/lib/colors";
import { SubjectIcon } from "@/lib/subjectIcon";
import { AskPanel } from "@/components/AskPanel";
import { DocumentCard } from "@/components/DocumentCard";
import { UploadDropzone } from "@/components/UploadDropzone";
import { EmptyState } from "@/components/EmptyState";

function SubjectPageInner() {
  const params = useParams<{ name: string }>();
  const subject = decodeURIComponent(params.name);
  const { data: docs } = useSWR("documents", () => api.documents());
  const { data: subjects } = useSWR("subjects", api.subjects);
  const { data: review } = useSWR(`review-stats?subject=${encodeURIComponent(subject)}`, () => api.reviewStats(subject));

  const mine = (docs ?? []).filter((d) => d.subject === subject);
  const color = mine[0]?.color ?? colorForSubject(subject);
  const s = styleFor(color);
  const passages = mine.reduce((n, d) => n + d.chunk_count, 0);

  return (
    <div className="space-y-8">
      <Link href="/" className="inline-flex items-center gap-1 text-sm font-semibold text-grape hover:underline">
        <ArrowLeft className="h-4 w-4" /> Dashboard
      </Link>

      <header className={`cp-tile relative overflow-hidden p-8 ${s.bg}`}>
        <div className="flex items-center gap-5">
          <span className="flex h-20 w-20 shrink-0 items-center justify-center rounded-full bg-white shadow-soft">
            <SubjectIcon subject={subject} className={`h-9 w-9 ${s.text}`} />
          </span>
          <div>
            <h1 className="text-3xl font-semibold text-ink">{subject}</h1>
            <p className="mt-1 text-sm font-medium text-ink/70">
              {mine.length} {mine.length === 1 ? "file" : "files"} · {passages} passages
            </p>
            <p className="mt-2 text-xs text-ink/60">
              {!review
                ? "…"
                : review.total_concepts === 0
                  ? "No concepts tracked yet — make a quiz to start."
                  : review.due + review.weak > 0
                    ? `${review.due + review.weak} to review today · ${review.weak} weak · ${review.total_concepts} concepts tracked`
                    : `All caught up · ${review.total_concepts} concepts tracked`}
            </p>
          </div>
          <div className="ml-auto hidden items-center gap-2 sm:flex">
            {review && review.total_concepts > 0 && (
              <Link
                href={`/map?subject=${encodeURIComponent(subject)}`}
                className="inline-flex items-center gap-2 rounded-full bg-white px-4 py-2.5 text-sm font-semibold text-grape shadow-soft transition hover:bg-grape hover:text-white"
                title="Concept map"
              >
                <Waypoints className="h-4 w-4" /> Map
              </Link>
            )}
            {review && review.total_concepts > 0 && (
              <Link
                href={`/review?subject=${encodeURIComponent(subject)}`}
                className="inline-flex items-center gap-2 rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-grape shadow-soft transition hover:bg-grape hover:text-white"
              >
                <CalendarCheck className="h-4 w-4" /> Review{review.due + review.weak > 0 ? ` (${review.due + review.weak})` : ""}
              </Link>
            )}
            <Link
              href={`/study?subject=${encodeURIComponent(subject)}`}
              className="inline-flex items-center gap-2 rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-grape shadow-soft transition hover:bg-grape hover:text-white"
            >
              <GraduationCap className="h-4 w-4" /> Make a quiz
            </Link>
          </div>
        </div>
        <div className="mt-5 flex flex-wrap gap-2 sm:hidden">
          {review && review.total_concepts > 0 && (
            <Link
              href={`/review?subject=${encodeURIComponent(subject)}`}
              className="inline-flex items-center gap-2 rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-grape shadow-soft"
            >
              <CalendarCheck className="h-4 w-4" /> Review
            </Link>
          )}
          <Link
            href={`/study?subject=${encodeURIComponent(subject)}`}
            className="inline-flex items-center gap-2 rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-grape shadow-soft"
          >
            <GraduationCap className="h-4 w-4" /> Make a quiz
          </Link>
        </div>
      </header>

      <section>
        <h2 className="mb-3 text-lg font-semibold text-ink">Ask about {subject}</h2>
        <AskPanel subject={subject} />
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold text-ink">Files</h2>
        {docs && mine.length === 0 ? (
          <EmptyState title={`Nothing in ${subject} yet`} body="Upload notes below to start this class." />
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {mine.map((d) => (
              <DocumentCard key={d.id} doc={d} />
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold text-ink">Add more to {subject}</h2>
        <UploadDropzone subjects={(subjects ?? []).map((x) => x.subject)} defaultSubject={subject} />
      </section>
    </div>
  );
}

export default function SubjectPage() {
  return (
    <Suspense fallback={<div className="cp-card h-40 animate-pulse" />}>
      <SubjectPageInner />
    </Suspense>
  );
}
