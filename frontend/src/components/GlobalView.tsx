"use client";
import { Layers, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { NODE_STYLE } from "@/lib/nodeStyle";
import type { GlobalGraph } from "@/lib/types";
import { AppHeader } from "./AppHeader";
import { GraphCanvas } from "./graph/GraphCanvas";
import { AskPanel } from "./session/panels/AskPanel";
import { Badge, Empty, IconButton, Skeleton } from "./ui";

/** Organisation-wide map: every session merged, recurring topics tracked over time. */
export function GlobalView() {
  const [g, setG] = useState<GlobalGraph | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [minSessions, setMinSessions] = useState(1);
  const [session, setSession] = useState<string>("");

  useEffect(() => {
    api.get<GlobalGraph>("/api/global-graph").then(setG).catch((e) => setErr(e.message));
  }, []);

  const { nodes, edges } = useMemo(() => {
    if (!g) return { nodes: [], edges: [] };
    const keep = g.nodes.filter((n) => n.session_count >= minSessions && (!session || n.occurrences.some((o) => o.session_id === session)));
    const ids = new Set(keep.map((n) => n.id));
    return {
      nodes: keep.map((n) => ({ id: n.id, label: n.label, type: n.type, conflict: n.has_conflict, meta: n.session_count > 1 ? `${n.session_count} mtgs` : "1 mtg" })),
      edges: g.edges.filter((e) => ids.has(e.source) && ids.has(e.target)).map((e) => ({ ...e })),
    };
  }, [g, minSessions, session]);

  const node = g?.nodes.find((n) => n.id === selected);

  return (
    <div className="flex h-full flex-col">
      <AppHeader current="global" />
      <div className="flex items-center gap-3 border-b border-line bg-surface/60 px-3 py-1.5 text-xs">
        <Layers className="h-4 w-4 text-faint" aria-hidden />
        <span className="text-muted">{g ? `${g.nodes.length} topics across ${g.sessions.length} sessions` : "Loading…"}</span>
        <label className="ml-4 flex items-center gap-1.5 text-muted">Recurring in at least
          <select value={minSessions} onChange={(e) => setMinSessions(Number(e.target.value))} className="h-7 rounded-md border border-line bg-surface-2 px-1">
            {[1, 2, 3].map((n) => <option key={n} value={n}>{n} session{n > 1 ? "s" : ""}</option>)}
          </select>
        </label>
        <label className="flex items-center gap-1.5 text-muted">Session
          <select value={session} onChange={(e) => setSession(e.target.value)} className="h-7 max-w-56 rounded-md border border-line bg-surface-2 px-1">
            <option value="">All</option>
            {g?.sessions.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
          </select>
        </label>
      </div>
      <div className="flex min-h-0 flex-1">
        <main className="relative min-w-0 flex-1">
          {err ? <p role="alert" className="p-6 text-sm text-conflict">{err}</p>
            : !g ? <div className="p-6"><Skeleton className="h-64" /></div>
            : nodes.length === 0 ? <Empty icon={<Layers className="h-8 w-8" />} title="Nothing matches" body="Lower the recurrence filter." />
            : <GraphCanvas nodes={nodes} edges={edges} selectedId={selected} onSelect={setSelected} direction="LR" layoutVersion={minSessions * 100 + (session ? 1 : 0)} ariaLabel="Global knowledge graph" />}
          {node && (
            <aside aria-label={`History of ${node.label}`} className="absolute right-3 top-3 z-20 max-h-[calc(100%-1.5rem)] w-[340px] overflow-y-auto rounded-lg border border-line-strong bg-surface p-3">
              <div className="mb-2 flex items-start gap-2">
                <div className="flex-1">
                  <p className="text-[11px] font-medium uppercase tracking-wide" style={{ color: NODE_STYLE[node.type].accent }}>{NODE_STYLE[node.type].label}</p>
                  <h2 className="text-sm font-semibold">{node.label}</h2>
                </div>
                <IconButton label="Close" onClick={() => setSelected(null)}><X className="h-4 w-4" /></IconButton>
              </div>
              <p className="mb-3 text-xs text-muted">Discussed in {node.session_count} session(s), {node.mentions} mention(s){node.has_conflict && <> · <Badge tone="conflict">conflict</Badge></>}</p>
              <h3 className="mb-2 text-xs font-medium text-muted">How it evolved</h3>
              <ol className="relative space-y-3 border-l border-line pl-3">
                {node.occurrences.map((o, i) => (
                  <li key={i} className="text-xs">
                    <span className="absolute -left-[3.5px] mt-1 h-1.5 w-1.5 rounded-full bg-line-strong" aria-hidden />
                    <Link href={`/session/${o.session_id}`} className="font-medium text-concept hover:underline">{o.session_title}</Link>
                    <span className="ml-1 font-mono text-faint">@{o.timestamp_label}</span>
                    {o.summary && <p className="mt-0.5 text-muted">{o.summary}</p>}
                  </li>
                ))}
              </ol>
            </aside>
          )}
        </main>
        <aside className="hidden w-[360px] border-l border-line bg-surface lg:block" aria-label="Ask across all meetings">
          <div className="border-b border-line px-3 py-2.5 text-xs font-medium text-muted">Ask across all meetings</div>
          <AskPanel />
        </aside>
      </div>
    </div>
  );
}
