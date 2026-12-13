"use client";
import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { TriangleAlert } from "lucide-react";
import { memo } from "react";
import { NODE_H, NODE_W } from "@/lib/layout";
import { NODE_STYLE } from "@/lib/nodeStyle";
import type { NodeType } from "@/lib/types";

export type KNodeData = {
  label: string;
  type: NodeType;
  conflict: boolean;
  meta: string; // timestamp or "3 sessions"
  fresh: boolean;
  dimmed: boolean;
  horizontal: boolean;
};
export type KNode = Node<KNodeData, "knowledge">;

function KnowledgeNodeImpl({ data, selected }: NodeProps<KNode>) {
  const s = NODE_STYLE[data.type];
  const Icon = s.icon;
  const accent = data.conflict ? "var(--c-conflict)" : s.accent;
  return (
    <div
      style={{ width: NODE_W, minHeight: NODE_H, borderColor: selected ? "var(--text)" : data.conflict ? "var(--c-conflict)" : "var(--border-strong)" }}
      className={`relative flex rounded-md border bg-surface-2 text-left ${data.conflict ? "border-2" : ""} ${data.fresh ? "anim-node-in" : ""} ${data.dimmed ? "opacity-30" : ""}`}
    >
      <span aria-hidden className="w-1 shrink-0 rounded-l-[5px]" style={{ background: accent }} />
      <div className="min-w-0 flex-1 px-2.5 py-2">
        <div className="mb-1 flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wide" style={{ color: s.accent }}>
          <Icon className="h-3 w-3" aria-hidden />
          <span>{s.label}</span>
          <span className="ml-auto font-mono normal-case tracking-normal text-faint">{data.meta}</span>
        </div>
        <p className="line-clamp-2 text-[13px] font-medium leading-snug text-fg">{data.label}</p>
      </div>
      {data.conflict && (
        <span className="absolute -right-2 -top-2 inline-flex items-center gap-0.5 rounded bg-conflict px-1 py-px text-[10px] font-bold text-bg"
          title="Contradicts an earlier meeting">
          <TriangleAlert className="h-3 w-3" aria-hidden /> CONFLICT
        </span>
      )}
      <Handle type="target" position={data.horizontal ? Position.Left : Position.Top} className="!h-1.5 !w-1.5 !border-0 !bg-line-strong" />
      <Handle type="source" position={data.horizontal ? Position.Right : Position.Bottom} className="!h-1.5 !w-1.5 !border-0 !bg-line-strong" />
    </div>
  );
}

export const KnowledgeNode = memo(KnowledgeNodeImpl);
