import dagre from "@dagrejs/dagre";

export const NODE_W = 220;
export const NODE_H = 64;

/** Hierarchical auto-layout. Returns top-left positions keyed by node id. */
export function layoutGraph(
  nodes: { id: string }[],
  edges: { source: string; target: string }[],
  direction: "LR" | "TB",
): Record<string, { x: number; y: number }> {
  const g = new dagre.graphlib.Graph();
  g.setGraph({ rankdir: direction, nodesep: 36, ranksep: 90, marginx: 20, marginy: 20 });
  g.setDefaultEdgeLabel(() => ({}));
  nodes.forEach((n) => g.setNode(n.id, { width: NODE_W, height: NODE_H }));
  edges.forEach((e) => g.setEdge(e.source, e.target));
  dagre.layout(g);
  const out: Record<string, { x: number; y: number }> = {};
  nodes.forEach((n) => {
    const p = g.node(n.id);
    if (p) out[n.id] = { x: p.x - NODE_W / 2, y: p.y - NODE_H / 2 };
  });
  return out;
}
