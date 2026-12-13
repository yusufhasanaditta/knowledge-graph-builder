"use client";
import { Check, ShieldCheck, TriangleAlert, X } from "lucide-react";
import { useShallow } from "zustand/react/shallow";
import { useAuth } from "@/components/AuthProvider";
import { Badge, Button, Empty } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtTime } from "@/lib/nodeStyle";
import { useSession } from "@/lib/store";
import type { Contradiction } from "@/lib/types";

const ORDER = { high: 0, medium: 1, low: 2 };

export function AlertsPanel({ sessionId }: { sessionId: string }) {
  const { can } = useAuth();
  const { contradictions, select, handle } = useSession(useShallow((s) => ({ contradictions: s.contradictions, select: s.select, handle: s.handle })));

  async function setStatus(c: Contradiction, status: Contradiction["status"]) {
    handle({ type: "contradiction_update", item: { ...c, status } }); // optimistic
    try {
      await api.patch(`/api/sessions/${sessionId}/contradictions/${c.id}`, { status });
    } catch {
      handle({ type: "contradiction_update", item: c });
    }
  }

  if (!contradictions.length) {
    return <Empty icon={<ShieldCheck className="h-8 w-8" />} title="No conflicts detected"
      body="New decisions and dated claims are checked against earlier meetings in this workspace." />;
  }
  const sorted = [...contradictions].sort((a, b) =>
    (a.status === "unresolved" ? 0 : 1) - (b.status === "unresolved" ? 0 : 1) || ORDER[a.severity] - ORDER[b.severity]);

  return (
    <ul className="divide-y divide-line">
      {sorted.map((c) => (
        <li key={c.id} className={`p-3 ${c.status !== "unresolved" ? "opacity-55" : ""}`}>
          <div className="mb-2 flex items-center gap-1.5">
            <TriangleAlert className="h-3.5 w-3.5 text-conflict" aria-hidden />
            <Badge tone={c.severity === "low" ? "neutral" : "conflict"}>{c.severity.toUpperCase()}</Badge>
            <span className="text-[11px] text-muted">at {fmtTime(c.timestamp_sec)}</span>
            {c.status !== "unresolved" && <Badge>{c.status}</Badge>}
          </div>
          <button className="block w-full text-left" onClick={() => c.conflicting_node_id && select(c.conflicting_node_id)}>
            <p className="text-[11px] font-medium uppercase tracking-wide text-faint">Now</p>
            <p className="mb-2 text-sm text-fg">&ldquo;{c.current_claim}&rdquo;</p>
            <p className="text-[11px] font-medium uppercase tracking-wide text-faint">{c.prior_meeting}</p>
            <p className="text-sm text-muted">&ldquo;{c.prior_claim}&rdquo;</p>
          </button>
          {c.rationale && <p className="mt-1.5 text-xs text-faint">{c.rationale}</p>}
          {can("write") && c.status === "unresolved" && (
            <div className="mt-2 flex gap-1.5">
              <Button size="sm" onClick={() => setStatus(c, "resolved")}><Check className="h-3 w-3" />Resolve</Button>
              <Button size="sm" variant="ghost" onClick={() => setStatus(c, "dismissed")}><X className="h-3 w-3" />Not a conflict</Button>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}
