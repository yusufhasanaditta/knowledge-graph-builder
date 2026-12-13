"use client";
import { Network } from "lucide-react";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useShallow } from "zustand/react/shallow";
import { GraphCanvas } from "@/components/graph/GraphCanvas";
import { useAuth } from "@/components/AuthProvider";
import { Empty } from "@/components/ui";
import { useCapture } from "@/lib/capture";
import { pickVisibility, selectVisible, useSession } from "@/lib/store";
import { SessionSocket } from "@/lib/socket";
import { GraphToolbar } from "./GraphToolbar";
import { Inspector } from "./Inspector";
import { RightRail } from "./RightRail";
import { Timeline } from "./Timeline";
import { Toasts } from "./Toasts";
import { TopBar } from "./TopBar";

export function SessionView() {
  const { id } = useParams<{ id: string }>();
  const { config, can } = useAuth();
  const handle = useSession((s) => s.handle);
  const setConn = useSession((s) => s.setConn);
  const reset = useSession((s) => s.reset);
  const meta = useSession((s) => s.meta);
  const vis = useSession(useShallow(pickVisibility));
  const { nodes, edges } = useMemo(() => selectVisible(vis), [vis]);
  const { selectedId, select, direction, layoutVersion, fresh, timelineT, conn } = useSession(
    useShallow((s) => ({
      selectedId: s.selectedId, select: s.select, direction: s.direction, layoutVersion: s.layoutVersion,
      fresh: s.fresh, timelineT: s.timelineT, conn: s.conn,
    })),
  );
  const [speaker, setSpeaker] = useState("Speaker 0");
  const [railOpen, setRailOpen] = useState(false);
  const socket = useRef<SessionSocket | null>(null);
  const openedAt = useRef(0);

  useEffect(() => {
    reset();
    const s = new SessionSocket(id, handle, setConn);
    socket.current = s;
    s.connect();
    return () => s.close();
  }, [id, handle, setConn, reset]);

  // Session clock for timestamps of uploaded audio: continues from the stored duration.
  const baseDuration = meta?.duration_sec ?? 0;
  useEffect(() => {
    if (meta && !openedAt.current) openedAt.current = Date.now() - baseDuration * 1000;
  }, [meta, baseDuration]);
  const sessionTime = useCallback(() => (openedAt.current ? (Date.now() - openedAt.current) / 1000 : 0), []);
  const sendText = useCallback((text: string, spk: string) => socket.current?.send({ type: "transcript", text, speaker: spk }), []);

  const capture = useCapture({ sessionId: id, speaker, sessionTime, sendText, serverStt: !!config?.server_stt });

  const canvasNodes = useMemo(() => {
    return nodes.map((n) => ({
      id: n.id, label: n.label, type: n.type, conflict: n.has_conflict, meta: n.timestamp_label,
      fresh: n.id in fresh,
    }));
  }, [nodes, fresh]);

  const notFound = conn === "unauthorized";
  return (
    <div className="flex h-full flex-col">
      <TopBar capture={capture} speaker={speaker} setSpeaker={setSpeaker} canStream={can("stream")}
        onToggleRail={() => setRailOpen((v) => !v)} sessionId={id} />
      <div className="relative flex min-h-0 flex-1">
        <main className="relative flex min-w-0 flex-1 flex-col" aria-label="Knowledge graph">
          <GraphToolbar />
          <div className="relative min-h-0 flex-1">
            {notFound ? (
              <Empty icon={<Network className="h-8 w-8" />} title="Session unavailable"
                body="It doesn't exist, was deleted, or belongs to another workspace." />
            ) : (
              <GraphCanvas nodes={canvasNodes} edges={edges} selectedId={selectedId} onSelect={select}
                direction={direction} layoutVersion={layoutVersion} ariaLabel="Live knowledge graph" />
            )}
            {!notFound && meta && nodes.length === 0 && (
              <div className="pointer-events-none absolute inset-0 grid place-items-center">
                {timelineT !== null ? (
                  <Empty icon={<Network className="h-8 w-8" />} title="Nothing yet at this point" body="Drag the timeline forward." />
                ) : (
                  <div role="status" className="elev pointer-events-auto w-[min(380px,calc(100%-2rem))] rounded-xl border border-line bg-surface p-5">
                    <p className="flex items-center gap-2 text-sm font-semibold"><Network className="h-4 w-4 text-concept" aria-hidden />The graph builds as people talk</p>
                    <ol className="mt-3 space-y-2.5 text-xs text-muted">
                      {(meta.is_demo
                        ? [["Play demo", "Press Play demo in the top bar. Pick 1x, 2x or 4x speed."], ["Watch", "Concepts, decisions and questions appear within seconds."], ["Conflicts", "Within a minute two contradictions with earlier meetings pop up."]]
                        : [["Speaker", "Pick who is talking in the top bar (switch as people change)."], ["Capture", "Turn on the microphone, and share a screen for slides or a whiteboard."], ["Explore", "Click any node for its source, timestamp and captured screen."]]
                      ).map(([h, b], i) => (
                        <li key={h} className="flex gap-2.5">
                          <span aria-hidden className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-surface-3 font-mono text-[10px] text-fg">{i + 1}</span>
                          <span><span className="font-medium text-fg">{h}.</span> {b}</span>
                        </li>
                      ))}
                    </ol>
                  </div>
                )}
              </div>
            )}
            <Inspector sessionId={id} />
            <Toasts />
          </div>
          <Timeline />
        </main>
        <RightRail sessionId={id} open={railOpen} onClose={() => setRailOpen(false)} interim={capture.interim} />
      </div>
    </div>
  );
}
