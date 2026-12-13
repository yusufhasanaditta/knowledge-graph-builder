"use client";
import { Archive, ChevronRight, GraduationCap, History, Play, Plus, Radio, Search, Trash2, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { fmtTime } from "@/lib/nodeStyle";
import type { SessionMeta } from "@/lib/types";
import { AppHeader } from "./AppHeader";
import { useAuth } from "./AuthProvider";
import { ConsentDialog } from "./ConsentDialog";
import { Badge, Button, Empty, IconButton, Skeleton } from "./ui";

const fmtDate = (t: number) => new Date(t * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

export function Dashboard() {
  const { can } = useAuth();
  const router = useRouter();
  const [sessions, setSessions] = useState<SessionMeta[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dialog, setDialog] = useState<"session" | "demo" | null>(null);
  const [query, setQuery] = useState("");

  const load = useCallback(() => {
    api.get<SessionMeta[]>("/api/sessions").then(setSessions).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function create({ title, kind }: { title: string; kind: "meeting" | "lecture" }) {
    const meta = dialog === "demo"
      ? await api.post<SessionMeta>("/api/demo", { consent_confirmed: true, speed: 2 })
      : await api.post<SessionMeta>("/api/sessions", { title, kind, consent_confirmed: true });
    setDialog(null);
    router.push(`/session/${meta.id}`);
  }

  async function remove(s: SessionMeta) {
    if (!confirm(`Permanently delete "${s.title}"? Transcript, frames, graph and search index are erased. This cannot be undone.`)) return;
    await api.del(`/api/sessions/${s.id}`).catch((e) => setError(e.message));
    load();
  }

  const q = query.trim().toLowerCase();
  const shown = sessions?.filter((s) => !q || s.title.toLowerCase().includes(q) || s.summary?.toLowerCase().includes(q)) ?? [];
  const live = shown.filter((s) => s.status === "live");
  const past = shown.filter((s) => s.status === "ended");
  const totalSec = sessions?.reduce((t, s) => t + s.duration_sec, 0) ?? 0;

  return (
    <div className="min-h-full">
      <AppHeader current="sessions" />
      <main className="mx-auto max-w-5xl px-4 py-8">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold">Sessions</h1>
            <p className="mt-1 text-sm text-muted">Every meeting and lecture becomes a living concept graph, checked against what was decided before.</p>
          </div>
          {can("stream") && (
            <div className="flex gap-2">
              <Button onClick={() => setDialog("demo")}><Play className="h-4 w-4" />Run demo</Button>
              <Button variant="primary" onClick={() => setDialog("session")}><Plus className="h-4 w-4" />New session</Button>
            </div>
          )}
        </div>

        {error && <p role="alert" className="mb-4 rounded-md border border-conflict/40 px-3 py-2 text-sm text-conflict">{error}</p>}

        {!sessions ? (
          <div className="space-y-2" aria-busy="true">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}</div>
        ) : sessions.length === 0 ? (
          <Empty icon={<Archive className="h-8 w-8" />} title="No sessions yet" body="Start a session or run the offline demo to see the graph build live." />
        ) : (
          <div className="space-y-8">
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Stat label="Sessions" value={sessions.length} />
              <Stat label="Live now" value={sessions.filter((s) => s.status === "live").length} live />
              <Stat label="Lectures" value={sessions.filter((s) => s.kind === "lecture").length} />
              <Stat label="Time captured" value={fmtTime(totalSec)} />
            </dl>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" aria-hidden />
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search sessions"
                placeholder="Search sessions by title or summary…"
                className="h-10 w-full rounded-lg border border-line bg-surface pl-9 pr-3 text-sm placeholder:text-faint hover:border-line-strong" />
            </div>
            {shown.length === 0 && <Empty icon={<Search className="h-8 w-8" />} title="No matching sessions" body={`Nothing matches "${query}".`} />}
            {live.length > 0 && <Section title="Live" icon={<Radio className="h-4 w-4 text-live" />} items={live} onDelete={can("delete") ? remove : undefined} />}
            {past.length > 0 && <Section title="Past" icon={<History className="h-4 w-4 text-muted" />} items={past} onDelete={can("delete") ? remove : undefined} />}
          </div>
        )}
      </main>
      <ConsentDialog open={dialog !== null} mode={dialog ?? "session"} onCancel={() => setDialog(null)} onConfirm={create} />
    </div>
  );
}

function Section({ title, icon, items, onDelete }: { title: string; icon: ReactNode; items: SessionMeta[]; onDelete?: (s: SessionMeta) => void }) {
  return (
    <section aria-labelledby={`h-${title}`}>
      <h2 id={`h-${title}`} className="mb-2 flex items-center gap-2 text-sm font-medium text-muted">{icon}{title}</h2>
      <ul className="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
        {items.map((s) => (
          <li key={s.id} className="group relative flex items-center gap-3 px-4 py-3 transition-colors hover:bg-surface-2">
            <span aria-hidden className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-surface-3 text-muted">
              {s.kind === "lecture" ? <GraduationCap className="h-4 w-4" /> : <Users className="h-4 w-4" />}
            </span>
            <Link href={`/session/${s.id}`} className="min-w-0 flex-1 after:absolute after:inset-0 after:content-['']">
              <p className="truncate text-sm font-medium">{s.title}</p>
              <p className="mt-0.5 text-xs text-muted">
                {fmtDate(s.created_at)} · {s.kind} · {fmtTime(s.duration_sec)}
                {s.summary && <span className="ml-1 hidden text-faint md:inline">· {s.summary.slice(0, 90)}{s.summary.length > 90 ? "…" : ""}</span>}
              </p>
            </Link>
            {s.is_historical && <Badge>seeded history</Badge>}
            {s.is_demo && <Badge tone="question">demo</Badge>}
            {s.status === "live" && <Badge tone="live">LIVE</Badge>}
            {onDelete && (
              <IconButton label={`Delete ${s.title}`} onClick={() => onDelete(s)} className="relative z-10 opacity-0 focus:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100">
                <Trash2 className="h-4 w-4" />
              </IconButton>
            )}
            <ChevronRight aria-hidden className="h-4 w-4 shrink-0 text-faint transition-transform group-hover:translate-x-0.5 group-hover:text-muted" />
          </li>
        ))}
      </ul>
    </section>
  );
}

function Stat({ label, value, live }: { label: string; value: number | string; live?: boolean }) {
  return (
    <div className="rounded-lg border border-line bg-surface px-4 py-3">
      <dt className="flex items-center gap-1.5 text-xs text-muted">
        {live && <span aria-hidden className={`h-1.5 w-1.5 rounded-full ${Number(value) > 0 ? "anim-rec bg-live" : "bg-line-strong"}`} />}
        {label}
      </dt>
      <dd className="mt-1 font-mono text-xl font-semibold tabular-nums">{value}</dd>
    </div>
  );
}
