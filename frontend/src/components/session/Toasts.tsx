"use client";
import { TriangleAlert, X } from "lucide-react";
import { useEffect } from "react";
import { useShallow } from "zustand/react/shallow";
import { useSession } from "@/lib/store";

/** New contradictions surface immediately over the canvas (assertive live region). */
export function Toasts() {
  const { toasts, dismiss, select } = useSession(useShallow((s) => ({ toasts: s.toasts, dismiss: s.dismissToast, select: s.select })));

  useEffect(() => {
    if (!toasts.length) return;
    const t = setTimeout(() => dismiss(toasts[0].id), 12000);
    return () => clearTimeout(t);
  }, [toasts, dismiss]);

  return (
    <div aria-live="assertive" className="pointer-events-none absolute bottom-3 left-1/2 z-30 flex w-[420px] max-w-[calc(100%-1.5rem)] -translate-x-1/2 flex-col gap-2">
      {toasts.map((t) => (
        <div key={t.id} role="alert" className="anim-toast pointer-events-auto flex gap-2 rounded-md border border-conflict/60 bg-surface-2 p-3">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-conflict" aria-hidden />
          <button className="min-w-0 flex-1 text-left" onClick={() => { if (t.nodeId) select(t.nodeId); dismiss(t.id); }}>
            <p className="text-xs font-semibold text-conflict">{t.title}</p>
            <p className="mt-0.5 line-clamp-2 text-xs text-muted">{t.body}</p>
          </button>
          <button aria-label="Dismiss alert" className="self-start text-faint hover:text-fg" onClick={() => dismiss(t.id)}><X className="h-3.5 w-3.5" /></button>
        </div>
      ))}
    </div>
  );
}
