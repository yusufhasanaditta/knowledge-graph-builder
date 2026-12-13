"use client";
import {
  ArrowLeft, Download, Mic, MicOff, Monitor, MonitorOff, PanelRight, Pause, Play, Square, Sparkles, Wifi, WifiOff,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useShallow } from "zustand/react/shallow";
import { useAuth } from "@/components/AuthProvider";
import { Badge, Button, IconButton } from "@/components/ui";
import { api, download } from "@/lib/api";
import type { useCapture } from "@/lib/capture";
import { fmtTime } from "@/lib/nodeStyle";
import { useSession } from "@/lib/store";

interface Props {
  sessionId: string;
  capture: ReturnType<typeof useCapture>;
  speaker: string;
  setSpeaker: (s: string) => void;
  canStream: boolean;
  onToggleRail: () => void;
}

const SPEEDS = [1, 2, 4];

export function TopBar({ sessionId, capture, speaker, setSpeaker, canStream, onToggleRail }: Props) {
  const router = useRouter();
  const { config, can } = useAuth();
  const { meta, conn, queued, extractor, replay, clock, transcript } = useSession(
    useShallow((s) => ({ meta: s.meta, conn: s.conn, queued: s.queued, extractor: s.extractor, replay: s.replay, clock: s.clock, transcript: s.transcript.length })),
  );
  const [speed, setSpeed] = useState(2);
  const [paused, setPaused] = useState(false);
  const [busy, setBusy] = useState(false);
  const live = meta?.status === "live";

  // Live timer: seconds since this page opened, added to the duration stored when it opened.
  const [ticks, setTicks] = useState(0);
  const [base, setBase] = useState<number | null>(null);
  if (meta && base === null) setBase(meta.duration_sec);
  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => setTicks((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [live]);
  const elapsed = meta?.is_demo
    ? Math.max(clock, meta.duration_sec)
    : live ? (base ?? 0) + ticks : meta?.duration_sec ?? 0;

  const speakers = Array.from(new Set(["Speaker 0", "Speaker 1", "Speaker 2", "Speaker 3", ...Object.values(meta?.speaker_names ?? {})]));

  async function replayCtl(action: string, extra: object = {}) {
    await api.post(`/api/sessions/${sessionId}/replay`, { action, ...extra }).catch((e) => capture.setError(e.message));
  }

  async function endSession() {
    if (!confirm("End this session? Capture stops and minutes are generated.")) return;
    setBusy(true);
    capture.stopMic();
    capture.stopScreen();
    await api.post(`/api/sessions/${sessionId}/end`).catch((e) => capture.setError(e.message));
    setBusy(false);
  }

  const connLabel = { open: "Connected", connecting: "Connecting…", reconnecting: `Reconnecting… ${queued ? `(${queued} queued)` : ""}`, closed: "Offline", unauthorized: "No access" }[conn];

  return (
    <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line bg-surface px-2 sm:px-3">
      <IconButton label="Back to sessions" onClick={() => router.push("/")}><ArrowLeft className="h-4 w-4" /></IconButton>
      <div className="min-w-0">
        <h1 className="truncate text-sm font-semibold">{meta?.title ?? "Loading…"}</h1>
      </div>
      {meta && (live ? <Badge tone="live">LIVE</Badge> : <Badge>Ended</Badge>)}
      <span className="font-mono text-xs tabular-nums text-muted" aria-label="Elapsed time">{fmtTime(elapsed)}</span>

      {/* Unambiguous recording indicators (text + icon, not colour alone) */}
      <div className="flex items-center gap-1.5" aria-live="polite">
        {capture.micOn && <Badge tone="live"><span className="anim-rec h-1.5 w-1.5 rounded-full bg-live" aria-hidden />REC audio</Badge>}
        {capture.screenOn && <Badge tone="live"><span className="anim-rec h-1.5 w-1.5 rounded-full bg-live" aria-hidden />REC screen</Badge>}
      </div>

      <div className="ml-auto flex items-center gap-1">
        {meta?.is_demo && live && canStream && (
          <div className="mr-1 flex items-center gap-1 rounded-md border border-line px-1">
            {replay === "idle" && transcript === 0 ? (
              <Button size="sm" variant="ghost" onClick={() => replayCtl("start", { speed })}><Play className="h-3.5 w-3.5" />Play demo</Button>
            ) : replay === "running" ? (
              <IconButton label={paused ? "Resume replay" : "Pause replay"}
                onClick={() => { void replayCtl(paused ? "resume" : "pause"); setPaused(!paused); }}>
                {paused ? <Play className="h-4 w-4" /> : <Pause className="h-4 w-4" />}
              </IconButton>
            ) : <span className="px-1 text-xs text-muted">Replay done</span>}
            <label className="sr-only" htmlFor="speed">Replay speed</label>
            <select id="speed" value={speed} onChange={(e) => { const v = Number(e.target.value); setSpeed(v); void replayCtl("speed", { speed: v }); }}
              className="h-7 rounded bg-transparent text-xs text-muted">
              {SPEEDS.map((s) => <option key={s} value={s}>{s}x</option>)}
            </select>
          </div>
        )}

        {live && canStream && !meta?.is_demo && (
          <>
            <label className="sr-only" htmlFor="spk">Current speaker</label>
            <select id="spk" value={speaker} onChange={(e) => setSpeaker(e.target.value)} title="Who is speaking now"
              className="hidden h-8 max-w-32 rounded-md border border-line bg-surface-2 px-1.5 text-xs md:block">
              {speakers.map((s) => <option key={s}>{s}</option>)}
            </select>
            <IconButton label={capture.micOn ? "Stop microphone" : "Start microphone"} active={capture.micOn}
              onClick={() => (capture.micOn ? capture.stopMic() : capture.startMic())}>
              {capture.micOn ? <Mic className="h-4 w-4 text-live" /> : <MicOff className="h-4 w-4" />}
            </IconButton>
            <IconButton label={capture.screenOn ? "Stop screen share" : "Share screen / whiteboard"} active={capture.screenOn}
              onClick={() => (capture.screenOn ? capture.stopScreen() : capture.startScreen())}>
              {capture.screenOn ? <Monitor className="h-4 w-4 text-live" /> : <MonitorOff className="h-4 w-4" />}
            </IconButton>
          </>
        )}

        <span className="hidden items-center gap-1 px-1 text-[11px] text-faint lg:inline-flex" title="Extraction engine">
          <Sparkles className="h-3 w-3" aria-hidden />{extractor ?? config?.llm_provider ?? "offline"}
        </span>
        <span className="inline-flex items-center gap-1 px-1 text-[11px] text-muted" role="status" title={connLabel}>
          {conn === "open" ? <Wifi className="h-3.5 w-3.5 text-decision" aria-hidden /> : <WifiOff className="h-3.5 w-3.5 text-question" aria-hidden />}
          <span className="hidden xl:inline">{connLabel}</span>
        </span>

        {can("export") && <ExportMenu sessionId={sessionId} onError={capture.setError} />}
        {live && can("write") && (
          <Button size="sm" variant="danger" disabled={busy} onClick={endSession}><Square className="h-3 w-3" />End</Button>
        )}
        <IconButton label="Toggle side panel" className="lg:hidden" onClick={onToggleRail}><PanelRight className="h-4 w-4" /></IconButton>
      </div>
      {capture.error && (
        <div role="alert" className="absolute left-1/2 top-14 z-40 -translate-x-1/2 rounded-md border border-conflict/50 bg-surface-2 px-3 py-1.5 text-xs text-conflict">
          {capture.error} <button className="ml-2 underline" onClick={() => capture.setError(null)}>Dismiss</button>
        </div>
      )}
    </header>
  );
}

const EXPORTS = [["md", "Minutes (Markdown)"], ["pdf", "Minutes (PDF)"], ["json", "Full graph (JSON)"], ["csv", "Action items (CSV for Jira/Trello/Linear)"]];

function ExportMenu({ sessionId, onError }: { sessionId: string; onError: (m: string | null) => void }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => !root.current?.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={root} className="relative">
      <button aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((v) => !v)}
        className={`flex h-8 items-center gap-1.5 rounded-md px-2 text-sm transition-colors hover:bg-surface-2 hover:text-fg ${open ? "bg-surface-2 text-fg" : "text-muted"}`}>
        <Download className="h-4 w-4" aria-hidden /><span className="hidden sm:inline">Export</span>
      </button>
      {open && (
        <div role="menu" className="elev anim-pop absolute right-0 z-30 mt-1 w-60 rounded-lg border border-line-strong bg-surface-2 p-1 text-sm">
          {EXPORTS.map(([f, label]) => (
            <button key={f} role="menuitem" className="block w-full rounded px-2 py-1.5 text-left hover:bg-surface-3"
              onClick={() => {
                setOpen(false);
                download(`/api/sessions/${sessionId}/export?format=${f}`, `session.${f}`).catch((e) => onError(e.message));
              }}>
              {label}
            </button>
          ))}
          <div className="my-1 border-t border-line" />
          <Link role="menuitem" href={`/session/${sessionId}/summary`} className="block rounded px-2 py-1.5 hover:bg-surface-3">View summary page</Link>
        </div>
      )}
    </div>
  );
}
