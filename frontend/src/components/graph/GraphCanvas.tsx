"use client";
import {
  Background, BackgroundVariant, Controls, MarkerType, MiniMap, Panel, ReactFlow, ReactFlowProvider, useReactFlow,
  type Edge,
} from "@xyflow/react";
import { Info, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { layoutGraph } from "@/lib/layout";
import { NODE_HEX, NODE_STYLE, NODE_TYPES, RELATION_STYLE } from "@/lib/nodeStyle";
import type { NodeType, Relation } from "@/lib/types";
import { KnowledgeNode, type KNode } from "./KnowledgeNode";

export interface CanvasNode {
  id: string;
  label: string;
  type: NodeType;
  conflict: boolean;
  meta: string;
  fresh?: boolean;
}
export interface CanvasEdge {
  id: string;
  source: string;
  target: string;
  relation: Relation;
  weight?: number;
}

interface Props {
  nodes: CanvasNode[];
  edges: CanvasEdge[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  direction: "LR" | "TB";
  layoutVersion: number;
  ariaLabel: string;
}

const nodeTypes = { knowledge: KnowledgeNode };

function Canvas({ nodes, edges, selectedId, onSelect, direction, layoutVersion, ariaLabel }: Props) {
  const rf = useReactFlow();
  // Positions are kept between renders so existing nodes don't jump when new ones arrive;
  // a full re-layout happens on new nodes, explicit request, or direction change.
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});
  const layoutKey = useRef("");
  // Follow the growing graph until the user pans/zooms by hand; re-layout resumes following.
  const follow = useRef(true);

  useEffect(() => {
    follow.current = true;
  }, [layoutVersion, direction]);

  const ids = nodes.map((n) => n.id).join("|");
  useEffect(() => {
    const key = `${ids}::${edges.length}::${direction}::${layoutVersion}`;
    if (key === layoutKey.current) return;
    layoutKey.current = key;
    setPositions(layoutGraph(nodes, edges, direction));
    if (follow.current && nodes.length) {
      // wait for React Flow to measure the repositioned nodes before fitting
      const t = setTimeout(() => rf.fitView({ padding: 0.15, duration: 350, maxZoom: 1.1 }), 60);
      return () => clearTimeout(t);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ids, edges.length, direction, layoutVersion]);

  const neighbours = useMemo(() => {
    if (!selectedId) return null;
    const s = new Set([selectedId]);
    edges.forEach((e) => {
      if (e.source === selectedId) s.add(e.target);
      if (e.target === selectedId) s.add(e.source);
    });
    return s;
  }, [selectedId, edges]);

  const rfNodes: KNode[] = useMemo(
    () =>
      nodes.map((n) => ({
        id: n.id,
        type: "knowledge",
        position: positions[n.id] ?? { x: 0, y: 0 },
        selected: n.id === selectedId,
        ariaLabel: `${NODE_STYLE[n.type].label}: ${n.label}${n.conflict ? " (conflict)" : ""}`,
        data: {
          label: n.label, type: n.type, conflict: n.conflict, meta: n.meta, fresh: !!n.fresh,
          dimmed: !!neighbours && !neighbours.has(n.id), horizontal: direction === "LR",
        },
      })),
    [nodes, positions, selectedId, neighbours, direction],
  );

  const rfEdges: Edge[] = useMemo(
    () =>
      edges.map((e) => {
        const st = RELATION_STYLE[e.relation];
        const dim = !!neighbours && !(neighbours.has(e.source) && neighbours.has(e.target));
        return {
          id: e.id,
          source: e.source,
          target: e.target,
          label: st.label,
          animated: e.relation === "blocks",
          markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16, color: st.color },
          style: {
            stroke: st.color, strokeWidth: Math.min(1.25 + (e.weight ?? 1) * 0.25, 3),
            strokeDasharray: st.dashed ? "5 4" : undefined, opacity: dim ? 0.15 : 1,
          },
          labelBgPadding: [4, 2] as [number, number],
          labelBgBorderRadius: 3,
          labelStyle: { opacity: dim ? 0.2 : 1 },
        };
      }),
    [edges, neighbours],
  );

  const usedRelations = useMemo(() => Array.from(new Set(edges.map((e) => e.relation))), [edges]);

  return (
    <ReactFlow
      aria-label={ariaLabel}
      nodes={rfNodes}
      edges={rfEdges}
      nodeTypes={nodeTypes}
      onNodeClick={(_, n) => onSelect(n.id)}
      onPaneClick={() => onSelect(null)}
      onMoveStart={(event) => {
        if (event) follow.current = false; // event is null for programmatic moves (fitView)
      }}
      nodesConnectable={false}
      minZoom={0.15}
      maxZoom={2}
      proOptions={{ hideAttribution: true }}
      fitView
    >
      <Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#253040" />
      <Controls showInteractive={false} position="bottom-left" />
      <MiniMap
        pannable zoomable position="bottom-right" maskColor="rgba(11,15,20,.7)"
        nodeColor={(n) => ((n.data as { conflict?: boolean }).conflict ? "#f87171" : NODE_HEX[(n.data as { type: NodeType }).type])}
        nodeStrokeWidth={0}
      />
      <Panel position="top-left"><Legend relations={usedRelations} /></Panel>
    </ReactFlow>
  );
}

/** Explains the visual code: node colours/icons and edge styles actually present in the graph. */
function Legend({ relations }: { relations: Relation[] }) {
  const [open, setOpen] = useState(false);
  if (!open) {
    return (
      <button onClick={() => setOpen(true)} aria-expanded={false}
        className="inline-flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface/90 px-2 text-xs text-muted backdrop-blur hover:border-line-strong hover:text-fg">
        <Info className="h-3.5 w-3.5" aria-hidden />Legend
      </button>
    );
  }
  return (
    <div role="region" aria-label="Graph legend" className="elev anim-pop w-56 rounded-lg border border-line-strong bg-surface p-3 text-xs">
      <div className="mb-2 flex items-center justify-between">
        <span className="font-medium text-fg">Legend</span>
        <button onClick={() => setOpen(false)} aria-label="Close legend" aria-expanded className="grid h-6 w-6 place-items-center rounded text-muted hover:bg-surface-2 hover:text-fg">
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
      <ul className="space-y-1.5">
        {NODE_TYPES.map((t) => {
          const st = NODE_STYLE[t];
          const Icon = st.icon;
          return (
            <li key={t} className="flex items-center gap-2 text-muted">
              <Icon className="h-3.5 w-3.5" style={{ color: st.accent }} aria-hidden />{st.label}
            </li>
          );
        })}
        <li className="flex items-center gap-2 text-muted">
          <span aria-hidden className="h-3.5 w-3.5 rounded-sm border-2 border-conflict" />Conflicts with an earlier meeting
        </li>
      </ul>
      {relations.length > 0 && (
        <>
          <p className="mb-1.5 mt-3 border-t border-line pt-2 font-medium text-fg">Relationships</p>
          <ul className="space-y-1.5">
            {relations.map((r) => {
              const st = RELATION_STYLE[r];
              return (
                <li key={r} className="flex items-center gap-2 text-muted">
                  <svg aria-hidden width="28" height="6" className="shrink-0">
                    <line x1="0" y1="3" x2="28" y2="3" stroke={st.color} strokeWidth="2" strokeDasharray={st.dashed ? "5 4" : undefined} />
                  </svg>
                  {st.label}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}

export function GraphCanvas(props: Props) {
  return (
    <ReactFlowProvider>
      <Canvas {...props} />
    </ReactFlowProvider>
  );
}
