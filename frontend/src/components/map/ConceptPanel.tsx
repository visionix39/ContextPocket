"use client";

import Link from "next/link";
import { BookOpen, CalendarClock, GraduationCap, Link2 } from "lucide-react";
import { formatDue, type GraphEdge, type GraphNode } from "@/lib/api";
import { styleFor } from "@/lib/colors";
import { STATUS_META, StatusBadge } from "../study/ReviewOutcome";
import { Pocket } from "../illustrations/Pocket";

const EDGE_LABEL = { passage: "same passage", mention: "mentioned in its notes", similar: "similar wording" } as const;

export function ConceptPanel({
  node,
  nodes,
  edges,
  onSelect,
}: {
  node: GraphNode | null;
  nodes: GraphNode[];
  edges: GraphEdge[];
  onSelect: (id: string) => void;
}) {
  if (!node) {
    return (
      <aside className="cp-card flex h-full flex-col items-center justify-center gap-3 p-6 text-center text-sm text-ink-soft">
        <Pocket mood="thinking" className="h-16 w-16 animate-float" />
        <p>Tap a concept to see where it comes from, how you&apos;re doing on it, and what it connects to.</p>
        <Legend />
      </aside>
    );
  }
  const s = styleFor(node.color);
  const meta = STATUS_META[node.status];
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const links = edges
    .filter((e) => e.source === node.id || e.target === node.id)
    .map((e) => ({ other: byId.get(e.source === node.id ? e.target : e.source)!, e }))
    .filter((l) => l.other)
    .sort((a, b) => b.e.weight - a.e.weight)
    .slice(0, 8);

  return (
    <aside className="cp-card animate-pop space-y-4 p-5">
      <div>
        <div className="flex items-center gap-2 text-xs font-semibold text-ink-soft">
          <span className={`h-2.5 w-2.5 rounded-full ${s.dot}`} /> {node.subject}
        </div>
        <h3 className="mt-1 text-xl font-semibold text-ink">{node.concept}</h3>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <StatusBadge status={node.status} />
          <span className="text-xs text-ink-soft">{node.reason}</span>
        </div>
      </div>

      {node.attempts > 0 && (
        <div>
          <div className="flex items-center justify-between text-xs text-ink-soft">
            <span>Mastery</span>
            <span className="font-semibold">{Math.round(node.mastery * 100)}%</span>
          </div>
          <div className="mt-1 h-2 overflow-hidden rounded-full bg-canvas">
            <div className={`h-full rounded-full ${meta.bar}`} style={{ width: `${Math.round(node.mastery * 100)}%` }} />
          </div>
          <div className="mt-1.5 flex flex-wrap gap-x-3 text-xs text-ink-soft">
            <span>{node.attempts} {node.attempts === 1 ? "attempt" : "attempts"}</span>
            {node.due_at && (
              <span className="inline-flex items-center gap-1">
                <CalendarClock className="h-3.5 w-3.5" /> {formatDue(node.due_at)}
              </span>
            )}
          </div>
        </div>
      )}

      <div className="text-xs text-ink-soft">
        {node.question_count} {node.question_count === 1 ? "question" : "questions"}
        {Object.entries(node.kinds).length > 0 && (
          <> · {Object.entries(node.kinds).map(([k, n]) => `${n} ${k === "mcq" ? "MCQ" : k}`).join(", ")}</>
        )}
      </div>

      {node.evidence && (
        <div className={`rounded-2xl ${s.soft} p-3 text-sm`}>
          <div className="flex flex-wrap items-center gap-x-2 text-xs font-semibold text-ink/70">
            <BookOpen className="h-3.5 w-3.5" />
            {node.documents.map((d, i) => (
              <span key={d.id}>
                <Link href={`/library/${d.id}`} className="hover:underline">
                  {d.title}
                </Link>
                {i < node.documents.length - 1 && ","}
              </span>
            ))}
          </div>
          <p className="mt-1.5 border-l-2 border-ink/20 pl-3 italic leading-relaxed text-ink/80">“{node.evidence}”</p>
        </div>
      )}

      {links.length > 0 && (
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink-soft">
            <Link2 className="h-3.5 w-3.5" /> Connected to
          </div>
          <ul className="mt-2 space-y-1">
            {links.map(({ other, e }) => (
              <li key={other.id}>
                <button onClick={() => onSelect(other.id)} className="group flex w-full items-center gap-2 rounded-xl px-2 py-1.5 text-left text-sm hover:bg-canvas">
                  <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: STATUS_META[other.status].dot.includes("grape") ? "#6c5ce7" : undefined }}>
                    <span className={`block h-2 w-2 rounded-full ${STATUS_META[other.status].dot}`} />
                  </span>
                  <span className="truncate font-medium text-ink group-hover:text-grape">{other.concept}</span>
                  <span className="ml-auto shrink-0 text-[11px] text-ink-soft">{e.kinds.map((k) => EDGE_LABEL[k]).join(" · ")}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-wrap gap-2 pt-1">
        <Link
          href={`/study?subject=${encodeURIComponent(node.subject)}&topic=${encodeURIComponent(node.concept)}`}
          className="inline-flex items-center gap-2 rounded-full bg-grape px-4 py-2 text-xs font-semibold text-white shadow-soft transition hover:bg-grape-dark"
        >
          <GraduationCap className="h-3.5 w-3.5" /> Practise this
        </Link>
        <Link
          href={`/review?subject=${encodeURIComponent(node.subject)}`}
          className="inline-flex items-center gap-2 rounded-full bg-grape-soft px-4 py-2 text-xs font-semibold text-grape transition hover:bg-lavender/60"
        >
          Review queue
        </Link>
      </div>
    </aside>
  );
}

export function Legend() {
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1.5 text-[11px] font-semibold text-ink-soft">
      {(["new", "weak", "shaky", "solid", "mastered"] as const).map((st) => (
        <span key={st} className="inline-flex items-center gap-1">
          <span className={`h-2.5 w-2.5 rounded-full ${st === "new" ? "border-2 border-lavender bg-white" : STATUS_META[st].dot}`} /> {STATUS_META[st].label}
        </span>
      ))}
      <span className="inline-flex items-center gap-1">
        <span className="h-0.5 w-4 bg-grape" /> same passage
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="h-0.5 w-4 bg-cyan-700" /> mention
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="h-0.5 w-4 border-t-2 border-dashed border-ink-soft/60" /> similar
      </span>
    </div>
  );
}
