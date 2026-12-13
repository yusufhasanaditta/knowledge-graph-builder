"use client";
import { ListChecks, MessageSquareText, MessagesSquare, TriangleAlert, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useShallow } from "zustand/react/shallow";
import { IconButton } from "@/components/ui";
import { useSession } from "@/lib/store";
import { ActionsPanel } from "./panels/ActionsPanel";
import { AlertsPanel } from "./panels/AlertsPanel";
import { AskPanel } from "./panels/AskPanel";
import { TranscriptPanel } from "./panels/TranscriptPanel";

type Tab = "alerts" | "actions" | "transcript" | "ask";

export function RightRail({ sessionId, open, onClose, interim }: { sessionId: string; open: boolean; onClose: () => void; interim: string }) {
  const [tab, setTab] = useState<Tab>("alerts");
  const { unresolved, openActions, lines } = useSession(
    useShallow((s) => ({
      unresolved: s.contradictions.filter((c) => c.status === "unresolved").length,
      openActions: s.actions.filter((a) => a.status === "open").length,
      lines: s.transcript.length,
    })),
  );
  const tabs: { id: Tab; label: string; icon: ReactNode; count?: number; alert?: boolean }[] = [
    { id: "alerts", label: "Conflicts", icon: <TriangleAlert className="h-3.5 w-3.5" />, count: unresolved, alert: unresolved > 0 },
    { id: "actions", label: "Actions", icon: <ListChecks className="h-3.5 w-3.5" />, count: openActions },
    { id: "transcript", label: "Transcript", icon: <MessageSquareText className="h-3.5 w-3.5" />, count: lines },
    { id: "ask", label: "Ask", icon: <MessagesSquare className="h-3.5 w-3.5" /> },
  ];

  return (
    <aside aria-label="Intelligence rail"
      className={`${open ? "flex" : "hidden"} absolute inset-y-0 right-0 z-30 w-[min(380px,100%)] flex-col border-l border-line bg-surface lg:static lg:flex lg:w-[380px]`}>
      <div role="tablist" aria-label="Panels" className="flex shrink-0 items-center border-b border-line px-1">
        {tabs.map((t) => (
          <button key={t.id} role="tab" id={`tab-${t.id}`} aria-selected={tab === t.id} aria-controls={`panel-${t.id}`}
            onClick={() => setTab(t.id)}
            className={`relative flex h-10 flex-1 items-center justify-center gap-1.5 text-xs font-medium transition-colors ${tab === t.id ? "text-fg" : "text-muted hover:text-fg"}`}>
            <span className={t.alert ? "text-conflict" : ""} aria-hidden>{t.icon}</span>
            {t.label}
            {t.count !== undefined && t.count > 0 && (
              <span className={`rounded px-1 font-mono text-[10px] ${t.alert ? "bg-conflict text-bg" : "bg-surface-3 text-muted"}`}>{t.count}</span>
            )}
            {tab === t.id && <span className="absolute inset-x-2 bottom-0 h-0.5 rounded bg-fg" aria-hidden />}
          </button>
        ))}
        <IconButton label="Close panel" className="lg:hidden" onClick={onClose}><X className="h-4 w-4" /></IconButton>
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        {tab === "alerts" && <AlertsPanel sessionId={sessionId} />}
        {tab === "actions" && <ActionsPanel sessionId={sessionId} />}
        {tab === "transcript" && <TranscriptPanel interim={interim} />}
        {tab === "ask" && <AskPanel sessionId={sessionId} />}
      </div>
    </aside>
  );
}
