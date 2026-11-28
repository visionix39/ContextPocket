"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import useSWR from "swr";
import { api } from "@/lib/api";
import { useProfile } from "@/lib/useProfile";
import { Pocket } from "./illustrations/Pocket";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/library", label: "Library" },
  { href: "/study", label: "Study" },
  { href: "/review", label: "Review" },
  { href: "/map", label: "Map" },
  { href: "/ask", label: "Ask" },
];

export function Nav() {
  const pathname = usePathname();
  const { name } = useProfile();
  const { data: health, error } = useSWR("health", api.health, { refreshInterval: 15000 });

  const backendOk = !!health && !error;
  const todo = health ? health.due_today + health.weak_concepts : 0;
  const initials = name
    .split(/\s+/)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <header className="sticky top-0 z-20 border-b border-line/70 bg-white/80 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-4 px-4 sm:gap-8 sm:px-5">
        <Link href="/" className="flex items-center gap-2.5" aria-label="ContextPocket home">
          <Pocket className="h-9 w-9 drop-shadow-sm" />
          <span className="hidden text-base font-bold tracking-tight text-ink sm:block">
            Context<span className="text-grape">Pocket</span>
          </span>
        </Link>
        <nav className="flex min-w-0 items-center gap-3.5 overflow-x-auto [scrollbar-width:none] sm:gap-6 [&::-webkit-scrollbar]:hidden">
          {LINKS.map((l) => {
            const active = l.href === "/" ? pathname === "/" : pathname.startsWith(l.href);
            return (
              <Link
                key={l.href}
                href={l.href}
                className={`relative shrink-0 text-[11px] font-semibold uppercase tracking-[0.12em] transition-colors sm:text-[13px] sm:tracking-[0.18em] ${
                  active ? "text-ink" : "text-ink-soft hover:text-grape"
                }`}
              >
                {l.label}
                {l.href === "/review" && todo > 0 && (
                  <span
                    className="absolute -right-4 -top-2 flex h-4 min-w-4 items-center justify-center rounded-full bg-coral px-1 text-[10px] font-bold tracking-normal text-white"
                    title={`${todo} concept${todo === 1 ? "" : "s"} to review`}
                  >
                    {todo > 9 ? "9+" : todo}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex items-center gap-3">
          <span
            className={`hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold sm:inline-flex ${
              backendOk ? "bg-mint/30 text-emerald-800" : "bg-coral/20 text-rose-800"
            }`}
            title={
              backendOk
                ? `Backend online · ${health.embedding_model}${health.llm_available ? ` · ${health.llm_provider === "ollama" ? "Ollama" : health.llm_provider} (${health.llm_model})` : " · extractive answers"}`
                : "Backend offline — start the FastAPI server"
            }
          >
            <span className={`h-1.5 w-1.5 rounded-full ${backendOk ? "bg-emerald-500" : "bg-rose-500"}`} />
            {backendOk ? (health.llm_available ? (health.llm_provider === "ollama" ? "Local LLM" : "LLM ready") : "Search only") : "Offline"}
          </span>
          <div
            className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-grape to-aqua text-xs font-bold text-white shadow-soft"
            title={name}
          >
            {initials || "CP"}
          </div>
        </div>
      </div>
    </header>
  );
}
