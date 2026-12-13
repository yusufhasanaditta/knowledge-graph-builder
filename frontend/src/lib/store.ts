"use client";
import { create } from "zustand";
import type { ConnState } from "./socket";
import type {
  ActionItem, Contradiction, Frame, GraphDiff, KGEdge, KGNode, NodeType, ServerMessage, SessionMeta,
  SessionSnapshot, TranscriptLine,
} from "./types";

export interface Toast {
  id: string;
  tone: "alert" | "info";
  title: string;
  body: string;
  nodeId?: string | null;
}

interface SessionState {
  meta: SessionMeta | null;
  nodes: KGNode[];
  edges: KGEdge[];
  actions: ActionItem[];
  contradictions: Contradiction[];
  transcript: TranscriptLine[];
  frames: Frame[];

  conn: ConnState;
  queued: number;
  extractor: string | null;
  replay: "idle" | "running" | "paused" | "done";
  clock: number;
  fresh: Record<string, number>; // node ids added by the latest diff (entry highlight)

  selectedId: string | null;
  hiddenTypes: NodeType[];
  speaker: string | null;
  search: string;
  timelineT: number | null; // null = live
  direction: "LR" | "TB";
  layoutVersion: number;
  toasts: Toast[];

  handle: (m: ServerMessage) => void;
  load: (s: SessionSnapshot) => void;
  setConn: (c: ConnState, queued: number) => void;
  select: (id: string | null) => void;
  toggleType: (t: NodeType) => void;
  set: (p: Partial<SessionState>) => void;
  relayout: () => void;
  dismissToast: (id: string) => void;
  reset: () => void;
}

const upsert = <T extends { id: string }>(list: T[], items: T[]) => {
  if (!items.length) return list;
  const idx = new Map(list.map((x, i) => [x.id, i]));
  const out = [...list];
  for (const it of items) {
    const i = idx.get(it.id);
    if (i === undefined) {
      idx.set(it.id, out.length);
      out.push(it);
    } else out[i] = it;
  }
  return out;
};

const initial = {
  meta: null, nodes: [], edges: [], actions: [], contradictions: [], transcript: [], frames: [],
  conn: "connecting" as ConnState, queued: 0, extractor: null, replay: "idle" as const, clock: 0, fresh: {},
  selectedId: null, hiddenTypes: [] as NodeType[], speaker: null, search: "", timelineT: null,
  direction: "LR" as const, layoutVersion: 0, toasts: [] as Toast[],
};

export const useSession = create<SessionState>((set, get) => ({
  ...initial,

  load: (s) =>
    set({
      meta: s.meta, nodes: s.nodes, edges: s.edges, actions: s.action_items, contradictions: s.contradictions,
      transcript: s.transcript, frames: s.frames, layoutVersion: get().layoutVersion + 1,
    }),

  handle: (m) => {
    const st = get();
    switch (m.type) {
      case "snapshot":
        return st.load(m.snapshot);
      case "graph_diff": {
        const d: GraphDiff = m.diff;
        // Only nodes from the latest diff play the entry animation.
        const fresh = Object.fromEntries(d.added_nodes.map((n) => [n.id, 1]));
        const toasts = [...st.toasts];
        d.contradictions.forEach((c) =>
          toasts.push({
            id: c.id, tone: "alert", title: `${c.severity.toUpperCase()} conflict with ${c.prior_meeting}`,
            body: `"${c.current_claim}" vs "${c.prior_claim}"`, nodeId: c.conflicting_node_id,
          }),
        );
        return set({
          nodes: upsert(st.nodes, [...d.added_nodes, ...d.updated_nodes]),
          edges: upsert(st.edges, d.added_edges),
          actions: upsert(st.actions, d.action_items),
          contradictions: upsert(st.contradictions, d.contradictions),
          fresh,
          toasts: toasts.slice(-4),
          meta: st.meta ? { ...st.meta, duration_sec: Math.max(st.meta.duration_sec, d.timestamp_sec) } : st.meta,
        });
      }
      case "transcript":
        return set({
          transcript: upsert(st.transcript, [m.line]),
          meta: st.meta ? { ...st.meta, duration_sec: Math.max(st.meta.duration_sec, m.line.timestamp_sec) } : st.meta,
        });
      case "frame":
        return set({ frames: upsert(st.frames, [m.frame]) });
      case "action_update":
        return set({ actions: upsert(st.actions, [m.item]) });
      case "contradiction_update":
        return set({ contradictions: upsert(st.contradictions, [m.item]) });
      case "session":
        return set({ meta: m.meta });
      case "status":
        return set({ extractor: m.extractor });
      case "replay":
        return set({ replay: m.state === "started" ? "running" : "done" });
      case "clock":
        return set({ clock: m.t });
    }
  },

  setConn: (conn, queued) => set({ conn, queued }),
  select: (selectedId) => set({ selectedId }),
  toggleType: (t) => {
    const h = get().hiddenTypes;
    set({ hiddenTypes: h.includes(t) ? h.filter((x) => x !== t) : [...h, t] });
  },
  set: (p) => set(p),
  relayout: () => set({ layoutVersion: get().layoutVersion + 1 }),
  dismissToast: (id) => set({ toasts: get().toasts.filter((t) => t.id !== id) }),
  reset: () => set({ ...initial }),
}));

/** Nodes/edges visible under the current filters and timeline position. */
export type VisibilityInput = Pick<SessionState, "nodes" | "edges" | "hiddenTypes" | "speaker" | "search" | "timelineT">;

export const pickVisibility = (s: SessionState): VisibilityInput => ({
  nodes: s.nodes, edges: s.edges, hiddenTypes: s.hiddenTypes, speaker: s.speaker, search: s.search, timelineT: s.timelineT,
});

export function selectVisible(s: VisibilityInput) {
  const t = s.timelineT;
  const q = s.search.trim().toLowerCase();
  const nodes = s.nodes.filter(
    (n) =>
      (t === null || n.timestamp_sec <= t) &&
      !s.hiddenTypes.includes(n.type) &&
      (!s.speaker || n.speakers.includes(s.speaker)) &&
      (!q || n.label.toLowerCase().includes(q) || n.summary.toLowerCase().includes(q) ||
        n.aliases.some((a) => a.toLowerCase().includes(q))),
  );
  const ids = new Set(nodes.map((n) => n.id));
  const edges = s.edges.filter((e) => ids.has(e.source) && ids.has(e.target) && (t === null || e.timestamp_sec <= t));
  return { nodes, edges };
}
