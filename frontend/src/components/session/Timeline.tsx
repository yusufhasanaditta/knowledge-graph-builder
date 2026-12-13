"use client";
import { History, Pause, Play, Radio } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useShallow } from "zustand/react/shallow";
import { Button, IconButton } from "@/components/ui";
import { fmtTime } from "@/lib/nodeStyle";
import { useSession } from "@/lib/store";

/** Scrub through the session: the graph shows only what existed at time T. */
export function Timeline() {
  const { nodes, contradictions, meta, timelineT, set } = useSession(
    useShallow((s) => ({ nodes: s.nodes, contradictions: s.contradictions, meta: s.meta, timelineT: s.timelineT, set: s.set })),
  );
  const [playing, setPlaying] = useState(false);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const duration = Math.max(1, meta?.duration_sec ?? 0, ...nodes.map((n) => n.timestamp_sec));

  const markers = useMemo(
    () => [
      ...nodes.filter((n) => n.type === "decision").map((n) => ({ t: n.timestamp_sec, kind: "decision" as const, label: n.label })),
      ...contradictions.map((c) => ({ t: c.timestamp_sec, kind: "conflict" as const, label: c.current_claim })),
    ],
    [nodes, contradictions],
  );

  useEffect(() => {
    if (!playing) return;
    const step = duration / 120; // full playback in ~12 s
    timer.current = setInterval(() => {
      const cur = useSession.getState().timelineT ?? 0;
      if (cur >= duration) {
        setPlaying(false);
        set({ timelineT: null });
      } else set({ timelineT: Math.min(duration, cur + step) });
    }, 100);
    return () => {
      if (timer.current) clearInterval(timer.current);
    };
  }, [playing, duration, set]);

  const value = timelineT ?? duration;
  const visibleCount = nodes.filter((n) => n.timestamp_sec <= value).length;

  return (
    <div className="flex h-11 shrink-0 items-center gap-2 border-t border-line bg-surface px-3">
      <History className="h-4 w-4 shrink-0 text-faint" aria-hidden />
      <IconButton label={playing ? "Pause timeline playback" : "Play the graph growing from the start"}
        onClick={() => {
          if (!playing && (timelineT === null || timelineT >= duration)) set({ timelineT: 0 });
          setPlaying(!playing);
        }}>
        {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
      </IconButton>
      <div className="relative flex-1">
        <input type="range" min={0} max={duration} step={0.5} value={value} aria-label="Session timeline"
          aria-valuetext={`${fmtTime(value)} of ${fmtTime(duration)}, ${visibleCount} nodes`}
          onChange={(e) => { setPlaying(false); set({ timelineT: Number(e.target.value) }); }}
          className="relative z-10 w-full accent-[var(--c-concept)]" />
        <div aria-hidden className="pointer-events-none absolute inset-x-0 -bottom-0.5 h-1.5">
          {markers.map((m, i) => (
            <span key={i} title={m.label}
              className={`absolute h-1.5 w-0.5 ${m.kind === "conflict" ? "bg-conflict" : "bg-decision"}`}
              style={{ left: `${(m.t / duration) * 100}%` }} />
          ))}
        </div>
      </div>
      <span className="w-24 shrink-0 text-right font-mono text-[11px] tabular-nums text-muted">
        {fmtTime(value)} · {visibleCount}n
      </span>
      {timelineT !== null ? (
        <Button size="sm" variant="ghost" onClick={() => { setPlaying(false); set({ timelineT: null }); }}>
          <Radio className="h-3.5 w-3.5" />Live
        </Button>
      ) : (
        <span className="hidden w-16 text-[11px] text-faint sm:inline">Showing all</span>
      )}
    </div>
  );
}
