"use client";
import { ArrowRight, Clock, ImageIcon, ListChecks, TriangleAlert, User, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { useShallow } from "zustand/react/shallow";
import { Badge, IconButton } from "@/components/ui";
import { frameUrl } from "@/lib/api";
import { NODE_STYLE, RELATION_STYLE } from "@/lib/nodeStyle";
import { useSession } from "@/lib/store";

/** Provenance drawer: summary, speakers, exact timestamp, linked actions, conflicts, captured frame. */
export function Inspector({ sessionId }: { sessionId: string }) {
  const { selectedId, nodes, edges, actions, contradictions, select, set } = useSession(
    useShallow((s) => ({ selectedId: s.selectedId, nodes: s.nodes, edges: s.edges, actions: s.actions, contradictions: s.contradictions, select: s.select, set: s.set })),
  );
  const closeRef = useRef<HTMLButtonElement>(null);
  const node = nodes.find((n) => n.id === selectedId);

  useEffect(() => {
    if (node) closeRef.current?.focus({ preventScroll: true });
  }, [node?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && select(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [select]);

  if (!node) return null;
  const st = NODE_STYLE[node.type];
  const Icon = st.icon;
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const out = edges.filter((e) => e.source === node.id);
  const inc = edges.filter((e) => e.target === node.id);
  const linked = actions.filter((a) => a.node_id === node.id || a.task.toLowerCase().includes(node.label.toLowerCase()));
  const conflicts = contradictions.filter((c) => c.conflicting_node_id === node.id);

  return (
    <aside aria-label={`Details for ${node.label}`}
      className="elev anim-pop absolute right-3 top-3 z-20 flex max-h-[calc(100%-1.5rem)] w-[340px] max-w-[calc(100%-1.5rem)] flex-col overflow-hidden rounded-lg border border-line-strong bg-surface">
      <div className="flex items-start gap-2 border-b border-line p-3">
        <Icon className="mt-0.5 h-4 w-4 shrink-0" style={{ color: st.accent }} aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-medium uppercase tracking-wide" style={{ color: st.accent }}>{st.label}</p>
          <h2 className="text-sm font-semibold leading-snug">{node.label}</h2>
        </div>
        <IconButton ref={closeRef} label="Close details" onClick={() => select(null)}><X className="h-4 w-4" /></IconButton>
      </div>
      <div className="scroll-thin flex-1 space-y-4 overflow-y-auto p-3 text-sm">
        {node.summary && <p className="leading-6 text-fg/90">{node.summary}</p>}
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-xs">
          <dt className="flex items-center gap-1 text-muted"><Clock className="h-3 w-3" aria-hidden />First said</dt>
          <dd><button className="font-mono text-concept underline-offset-2 hover:underline" onClick={() => set({ timelineT: node.timestamp_sec })}>
            {node.timestamp_label}</button> <span className="text-faint">via {node.source}</span></dd>
          <dt className="flex items-center gap-1 text-muted"><User className="h-3 w-3" aria-hidden />Speakers</dt>
          <dd>{node.speakers.join(", ") || "-"}</dd>
          <dt className="text-muted">Mentions</dt><dd>{node.mentions}</dd>
          <dt className="text-muted">Confidence</dt><dd>{Math.round(node.confidence * 100)}%</dd>
          {node.aliases.length > 0 && <><dt className="text-muted">Also called</dt><dd>{node.aliases.join(", ")}</dd></>}
        </dl>

        {conflicts.map((c) => (
          <div key={c.id} className="rounded-md border border-conflict/50 p-2.5 text-xs" role="note">
            <p className="mb-1 flex items-center gap-1 font-semibold text-conflict"><TriangleAlert className="h-3.5 w-3.5" aria-hidden />
              Conflicts with {c.prior_meeting} <Badge tone="conflict">{c.severity}</Badge></p>
            <p className="text-muted">Earlier: <span className="text-fg">&ldquo;{c.prior_claim}&rdquo;</span></p>
            {c.rationale && <p className="mt-1 text-faint">{c.rationale}</p>}
          </div>
        ))}

        {(out.length > 0 || inc.length > 0) && (
          <section>
            <h3 className="mb-1.5 text-xs font-medium text-muted">Relationships</h3>
            <ul className="space-y-1 text-xs">
              {[...out.map((e) => ({ e, other: e.target, dir: "out" })), ...inc.map((e) => ({ e, other: e.source, dir: "in" }))].map(({ e, other, dir }) => (
                <li key={e.id + dir}>
                  <button className="flex w-full items-center gap-1.5 rounded px-1.5 py-1 text-left hover:bg-surface-2" onClick={() => select(other)}>
                    {dir === "in" && <span className="truncate">{byId.get(other)?.label}</span>}
                    {dir === "in" && <ArrowRight className="h-3 w-3 shrink-0 text-faint" aria-hidden />}
                    <span className="shrink-0 font-mono text-[10px]" style={{ color: RELATION_STYLE[e.relation].color }}>{RELATION_STYLE[e.relation].label}</span>
                    {dir === "out" && <ArrowRight className="h-3 w-3 shrink-0 text-faint" aria-hidden />}
                    {dir === "out" && <span className="truncate">{byId.get(other)?.label}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {linked.length > 0 && (
          <section>
            <h3 className="mb-1.5 flex items-center gap-1 text-xs font-medium text-muted"><ListChecks className="h-3.5 w-3.5" aria-hidden />Linked action items</h3>
            <ul className="space-y-1 text-xs">{linked.map((a) => <li key={a.id}>{a.task} <span className="text-faint">· {a.owner}</span></li>)}</ul>
          </section>
        )}

        <section>
          <h3 className="mb-1.5 flex items-center gap-1 text-xs font-medium text-muted"><ImageIcon className="h-3.5 w-3.5" aria-hidden />Screen at capture</h3>
          {node.frame_id ? (
            // eslint-disable-next-line @next/next/no-img-element -- authenticated API image, not optimisable
            <img src={frameUrl(sessionId, node.frame_id)} alt={`Screen captured when "${node.label}" came up`}
              className="w-full rounded border border-line" />
          ) : <p className="text-xs text-faint">No screen share was active.</p>}
        </section>
      </div>
    </aside>
  );
}
