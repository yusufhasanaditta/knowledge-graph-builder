"use client";
import { CalendarClock, ListChecks, User } from "lucide-react";
import { useState } from "react";
import { useShallow } from "zustand/react/shallow";
import { useAuth } from "@/components/AuthProvider";
import { Empty } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/store";
import type { ActionItem } from "@/lib/types";

export function ActionsPanel({ sessionId }: { sessionId: string }) {
  const { can } = useAuth();
  const { actions, handle, select, set } = useSession(useShallow((s) => ({ actions: s.actions, handle: s.handle, select: s.select, set: s.set })));
  const [showDismissed, setShowDismissed] = useState(false);

  async function setStatus(a: ActionItem, status: ActionItem["status"]) {
    handle({ type: "action_update", item: { ...a, status } });
    try {
      await api.patch(`/api/sessions/${sessionId}/actions/${a.id}`, { status });
    } catch {
      handle({ type: "action_update", item: a });
    }
  }

  if (!actions.length) {
    return <Empty icon={<ListChecks className="h-8 w-8" />} title="No action items yet"
      body={'Commitments like "I\'ll benchmark Redis by Friday" are captured with owner and deadline.'} />;
  }
  const visible = actions.filter((a) => showDismissed || a.status !== "dismissed");
  const dismissed = actions.length - actions.filter((a) => a.status !== "dismissed").length;

  return (
    <div>
      <ul className="divide-y divide-line">
        {visible.map((a) => (
          <li key={a.id} className="flex gap-2.5 p-3">
            <input type="checkbox" aria-label={`Mark "${a.task}" ${a.status === "completed" ? "open" : "completed"}`}
              checked={a.status === "completed"} disabled={!can("write") || a.status === "dismissed"}
              onChange={() => setStatus(a, a.status === "completed" ? "open" : "completed")}
              className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--c-decision)]" />
            <div className="min-w-0 flex-1">
              <p className={`text-sm leading-snug ${a.status !== "open" ? "text-muted line-through" : ""}`}>{a.task}</p>
              <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-muted">
                <span className="inline-flex items-center gap-1"><User className="h-3 w-3" aria-hidden />{a.owner}</span>
                {a.deadline && <span className="inline-flex items-center gap-1 text-question"><CalendarClock className="h-3 w-3" aria-hidden />{a.deadline}</span>}
                <button className="font-mono text-faint hover:text-concept" onClick={() => { set({ timelineT: a.timestamp_sec }); if (a.node_id) select(a.node_id); }}>
                  @{a.source_timestamp}
                </button>
              </div>
            </div>
            {can("write") && a.status !== "dismissed" && (
              <button className="self-start text-[11px] text-faint hover:text-fg" onClick={() => setStatus(a, "dismissed")}>Dismiss</button>
            )}
          </li>
        ))}
      </ul>
      {dismissed > 0 && (
        <button className="w-full p-2 text-xs text-muted hover:text-fg" onClick={() => setShowDismissed(!showDismissed)}>
          {showDismissed ? "Hide" : "Show"} {dismissed} dismissed
        </button>
      )}
    </div>
  );
}
