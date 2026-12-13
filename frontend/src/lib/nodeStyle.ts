import { CircleHelp, Cpu, Gavel, Lightbulb, Quote, type LucideIcon } from "lucide-react";
import type { NodeType, Relation } from "./types";

// Semantic coding from the blueprint. Colour is always paired with an icon + text label.
export const NODE_STYLE: Record<NodeType, { label: string; icon: LucideIcon; accent: string; chip: string }> = {
  concept: { label: "Concept", icon: Lightbulb, accent: "var(--c-concept)", chip: "text-[var(--c-concept)]" },
  decision: { label: "Decision", icon: Gavel, accent: "var(--c-decision)", chip: "text-[var(--c-decision)]" },
  system: { label: "System", icon: Cpu, accent: "var(--c-system)", chip: "text-[var(--c-system)]" },
  question: { label: "Open question", icon: CircleHelp, accent: "var(--c-question)", chip: "text-[var(--c-question)]" },
  claim: { label: "Claim", icon: Quote, accent: "var(--c-claim)", chip: "text-[var(--c-claim)]" },
};

// Raw values for places CSS variables can't reach (SVG presentation attributes in the minimap).
export const NODE_HEX: Record<NodeType, string> = {
  concept: "#8ea2ff", decision: "#34d399", system: "#5eead4", question: "#fbbf24", claim: "#c4b5fd",
};

export const NODE_TYPES: NodeType[] = ["concept", "decision", "system", "question", "claim"];

export const RELATION_STYLE: Record<Relation, { label: string; color: string; dashed?: boolean }> = {
  depends_on: { label: "depends on", color: "var(--e-depends)" },
  blocks: { label: "blocks", color: "var(--c-conflict)", dashed: false },
  part_of: { label: "part of", color: "var(--e-muted)", dashed: true },
  contradicts: { label: "contradicts", color: "var(--c-conflict)", dashed: true },
  relates_to: { label: "relates to", color: "var(--e-muted)", dashed: true },
  decides: { label: "decides", color: "var(--c-decision)" },
  answers: { label: "answers", color: "var(--c-decision)", dashed: true },
  implements: { label: "implements", color: "var(--c-system)" },
};

export const fmtTime = (sec: number) => {
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(r).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
};
