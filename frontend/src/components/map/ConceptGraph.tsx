"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { ConceptStatus, GraphEdge, GraphNode } from "@/lib/api";
import { hexFor } from "@/lib/colors";

export const STATUS_HEX: Record<ConceptStatus, string> = {
  new: "#ffffff",
  weak: "#f28b94",
  shaky: "#fbd98b",
  solid: "#8ed1b3",
  mastered: "#6c5ce7",
};

type Pos = { x: number; y: number; vx: number; vy: number };

const W = 900;
const H = 560;
const TICKS = 260;

function radius(n: GraphNode) {
  return 7 + 3 * Math.sqrt(n.question_count);
}

/**
 * A small force-directed layout in plain SVG: repulsion between all nodes,
 * springs along edges (shorter for heavier edges), gentle gravity to the centre.
 * ~150 nodes settle in well under a second; no graph library needed.
 */
export function ConceptGraph({
  nodes,
  edges,
  selectedId,
  onSelect,
}: {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
}) {
  const [positions, setPositions] = useState<Record<string, Pos>>({});
  const [hover, setHover] = useState<string | null>(null);
  const frame = useRef<number | null>(null);

  const index = useMemo(() => new Map(nodes.map((n, i) => [n.id, i])), [nodes]);
  const neighbours = useMemo(() => {
    const m = new Map<string, Set<string>>();
    for (const e of edges) {
      if (!m.has(e.source)) m.set(e.source, new Set());
      if (!m.has(e.target)) m.set(e.target, new Set());
      m.get(e.source)!.add(e.target);
      m.get(e.target)!.add(e.source);
    }
    return m;
  }, [edges]);

  useEffect(() => {
    if (nodes.length === 0) return; // nothing to lay out; stale positions are never read
    // deterministic start: a spiral, so the same graph always lays out the same way
    const pos: Pos[] = nodes.map((_, i) => {
      const a = i * 2.39996; // golden angle
      const r = 18 * Math.sqrt(i + 1);
      return { x: W / 2 + r * Math.cos(a), y: H / 2 + r * Math.sin(a), vx: 0, vy: 0 };
    });
    const springs = edges
      .map((e) => ({ a: index.get(e.source)!, b: index.get(e.target)!, w: e.weight }))
      .filter((s) => s.a !== undefined && s.b !== undefined);
    const radii = nodes.map(radius);
    let tick = 0;

    const step = () => {
      const alpha = 1 - tick / TICKS;
      // repulsion
      for (let i = 0; i < pos.length; i++) {
        for (let j = i + 1; j < pos.length; j++) {
          let dx = pos[j].x - pos[i].x;
          let dy = pos[j].y - pos[i].y;
          let d2 = dx * dx + dy * dy;
          if (d2 < 1) {
            dx = (i % 2 ? 1 : -1) * 0.5;
            dy = (j % 2 ? 1 : -1) * 0.5;
            d2 = 0.5;
          }
          const minD = radii[i] + radii[j] + 14;
          const d = Math.sqrt(d2);
          const f = (900 * alpha) / d2 + (d < minD ? (minD - d) * 0.6 : 0);
          const fx = (dx / d) * f;
          const fy = (dy / d) * f;
          pos[i].vx -= fx;
          pos[i].vy -= fy;
          pos[j].vx += fx;
          pos[j].vy += fy;
        }
      }
      // springs
      for (const s of springs) {
        const a = pos[s.a];
        const b = pos[s.b];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const d = Math.max(1, Math.sqrt(dx * dx + dy * dy));
        const rest = 70 + 50 / Math.max(0.3, s.w);
        const f = ((d - rest) * 0.04 * Math.min(1.5, s.w)) * alpha + 0.0;
        const fx = (dx / d) * f;
        const fy = (dy / d) * f;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      }
      // gravity + integrate
      for (const p of pos) {
        p.vx += (W / 2 - p.x) * 0.012 * alpha;
        p.vy += (H / 2 - p.y) * 0.012 * alpha;
        p.vx *= 0.82;
        p.vy *= 0.82;
        p.x += p.vx;
        p.y += p.vy;
      }
      tick += 1;
      if (tick % 2 === 0 || tick >= TICKS) {
        const next: Record<string, Pos> = {};
        nodes.forEach((n, i) => (next[n.id] = { ...pos[i] }));
        setPositions(next);
      }
      if (tick < TICKS) frame.current = requestAnimationFrame(step);
    };
    frame.current = requestAnimationFrame(step);
    return () => {
      if (frame.current) cancelAnimationFrame(frame.current);
    };
  }, [nodes, edges, index]);

  // fit the view to the laid-out nodes
  const box = useMemo(() => {
    const ps = Object.values(positions);
    if (ps.length === 0) return `0 0 ${W} ${H}`;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const p of ps) {
      minX = Math.min(minX, p.x);
      minY = Math.min(minY, p.y);
      maxX = Math.max(maxX, p.x);
      maxY = Math.max(maxY, p.y);
    }
    const pad = 70;
    const w = Math.max(320, maxX - minX + pad * 2);
    const h = Math.max(240, maxY - minY + pad * 2);
    return `${minX - pad} ${minY - pad} ${w} ${h}`;
  }, [positions]);

  const focus = hover ?? selectedId;
  const focusSet = focus ? new Set([focus, ...(neighbours.get(focus) ?? [])]) : null;
  const showAllLabels = nodes.length <= 45;

  return (
    <svg
      viewBox={box}
      className="h-[420px] w-full select-none md:h-[520px]"
      role="img"
      aria-label="Concept map"
      onClick={() => onSelect(null)}
    >
      {/* edges */}
      {edges.map((e) => {
        const a = positions[e.source];
        const b = positions[e.target];
        if (!a || !b) return null;
        const lit = !focusSet || (focusSet.has(e.source) && focusSet.has(e.target) && (e.source === focus || e.target === focus));
        return (
          <line
            key={`${e.source}|${e.target}`}
            x1={a.x}
            y1={a.y}
            x2={b.x}
            y2={b.y}
            stroke={e.kinds.includes("passage") ? "#6c5ce7" : e.kinds.includes("mention") ? "#0e7490" : "#9aa0b8"}
            strokeOpacity={lit ? 0.35 + 0.35 * Math.min(1, e.weight) : 0.06}
            strokeWidth={1 + 1.5 * Math.min(1.5, e.weight)}
            strokeDasharray={e.kinds.includes("passage") || e.kinds.includes("mention") ? undefined : "4 4"}
          />
        );
      })}
      {/* nodes */}
      {nodes.map((n) => {
        const p = positions[n.id];
        if (!p) return null;
        const r = radius(n);
        const dim = focusSet ? !focusSet.has(n.id) : false;
        const isFocus = n.id === focus;
        const label = showAllLabels || isFocus || n.degree >= 3 || n.question_count >= 3 || (focusSet?.has(n.id) ?? false);
        return (
          <g
            key={n.id}
            transform={`translate(${p.x},${p.y})`}
            opacity={dim ? 0.25 : 1}
            className="cursor-pointer transition-opacity"
            onMouseEnter={() => setHover(n.id)}
            onMouseLeave={() => setHover(null)}
            onClick={(ev) => {
              ev.stopPropagation();
              onSelect(n.id === selectedId ? null : n.id);
            }}
          >
            {isFocus && <circle r={r + 6} fill="none" stroke="#6c5ce7" strokeOpacity={0.35} strokeWidth={3} />}
            <circle r={r} fill={STATUS_HEX[n.status]} stroke={hexFor(n.color)} strokeWidth={n.status === "new" ? 3 : 2.5} />
            {n.status === "mastered" && <circle r={Math.max(2, r * 0.3)} fill="#fff" />}
            {label && (
              <text
                y={r + 13}
                textAnchor="middle"
                fontSize={isFocus ? 13 : 11}
                fontWeight={isFocus ? 700 : 600}
                fill="#1f2235"
                stroke="#f6f5fc"
                strokeWidth={3}
                paintOrder="stroke"
              >
                {n.concept.length > 26 ? n.concept.slice(0, 24) + "…" : n.concept}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
