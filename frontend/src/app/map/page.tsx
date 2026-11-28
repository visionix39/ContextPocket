"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import useSWR from "swr";
import { api } from "@/lib/api";
import { EmptyState } from "@/components/EmptyState";
import { ConceptGraph } from "@/components/map/ConceptGraph";
import { ConceptPanel, Legend } from "@/components/map/ConceptPanel";
import { QualityPanel } from "@/components/map/QualityPanel";
import { Pocket } from "@/components/illustrations/Pocket";

function MapPageInner() {
  const router = useRouter();
  const params = useSearchParams();
  const subject = params.get("subject") ?? undefined;
  const key = subject ? `?subject=${encodeURIComponent(subject)}` : "";
  const { data: subjects } = useSWR("subjects", api.subjects);
  const { data: graph, error } = useSWR(`graph${key}`, () => api.graph(subject));
  const [selected, setSelected] = useState<string | null>(null);

  const pick = (s?: string) => {
    setSelected(null);
    router.replace(s ? `/map?subject=${encodeURIComponent(s)}` : "/map");
  };

  const node = graph?.nodes.find((n) => n.id === selected) ?? null;
  const counts = graph
    ? graph.nodes.reduce<Record<string, number>>((acc, n) => ({ ...acc, [n.status]: (acc[n.status] ?? 0) + 1 }), {})
    : {};

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold text-ink">Concept map</h1>
          <p className="mt-1 text-ink-soft">
            Every concept your questions test, coloured by how well you know it and linked when they come from the same passage,
            mention each other, or say similar things.
          </p>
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

      {error ? (
        <div className="cp-card flex flex-col items-center gap-3 p-10 text-center">
          <Pocket mood="sleepy" className="h-24 w-24" />
          <p className="text-ink-soft">Couldn&apos;t load the map. Is the backend running?</p>
        </div>
      ) : !graph ? (
        <div className="flex flex-col items-center gap-3 py-20 text-ink-soft">
          <Pocket mood="thinking" className="h-20 w-20 animate-bounce-soft" />
          Mapping your concepts…
        </div>
      ) : graph.nodes.length === 0 ? (
        <EmptyState
          title="No concepts to map yet"
          body="The map is built from your practice questions. Generate a set and the concepts it tests will appear here, linked by the passages they share."
          cta={{ href: subject ? `/study?subject=${encodeURIComponent(subject)}` : "/study", label: "Make a quiz" }}
        />
      ) : (
        <section className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <div className="cp-card relative overflow-hidden p-2">
            <div className="absolute left-4 top-3 z-10 flex flex-wrap gap-x-3 gap-y-1 text-[11px] font-semibold text-ink-soft">
              <span>{graph.nodes.length} concepts</span>
              <span>· {graph.edges.length} links</span>
              {counts.weak ? <span className="text-rose-700">· {counts.weak} weak</span> : null}
              {counts.mastered ? <span className="text-grape">· {counts.mastered} mastered</span> : null}
            </div>
            <ConceptGraph nodes={graph.nodes} edges={graph.edges} selectedId={selected} onSelect={setSelected} />
            <div className="px-3 pb-2">
              <Legend />
            </div>
          </div>
          <ConceptPanel node={node} nodes={graph.nodes} edges={graph.edges} onSelect={setSelected} />
        </section>
      )}

      <section>
        <h2 className="mb-1 text-xl font-semibold text-ink">Quality checks</h2>
        <p className="mb-4 text-sm text-ink-soft">Two honest measurements of the system itself, runnable any time.</p>
        <QualityPanel />
      </section>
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

export default function MapPage() {
  return (
    <Suspense fallback={<div className="h-40" />}>
      <MapPageInner />
    </Suspense>
  );
}
