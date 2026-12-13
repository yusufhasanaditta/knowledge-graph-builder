"use client";
import { MessageSquareText, MonitorUp, ShieldAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useShallow } from "zustand/react/shallow";
import { Empty } from "@/components/ui";
import { fmtTime } from "@/lib/nodeStyle";
import { useSession } from "@/lib/store";

const PALETTE = ["#8ea2ff", "#34d399", "#fbbf24", "#5eead4", "#c4b5fd", "#fca5a5"];

export function TranscriptPanel({ interim }: { interim: string }) {
  const { transcript, timelineT, set } = useSession(useShallow((s) => ({ transcript: s.transcript, timelineT: s.timelineT, set: s.set })));
  const end = useRef<HTMLDivElement>(null);
  const [follow, setFollow] = useState(true);
  const speakers = Array.from(new Set(transcript.map((l) => l.speaker)));

  useEffect(() => {
    if (follow) end.current?.scrollIntoView({ block: "end" });
  }, [transcript.length, interim, follow]);

  if (!transcript.length && !interim) {
    return <Empty icon={<MessageSquareText className="h-8 w-8" />} title="Waiting for speech"
      body="Speaker-labelled lines and slide/whiteboard text (OCR) appear here. Sensitive data is redacted before storage." />;
  }
  return (
    <div className="p-3" onWheel={() => setFollow(false)}>
      <ol className="space-y-2.5" aria-live="polite" aria-relevant="additions">
        {transcript.map((l) => {
          const future = timelineT !== null && l.timestamp_sec > timelineT;
          return (
            <li key={l.id} className={`text-sm leading-6 ${future ? "opacity-30" : ""}`}>
              <div className="flex items-center gap-2 text-xs">
                {l.source === "ocr"
                  ? <span className="inline-flex items-center gap-1 font-medium text-system"><MonitorUp className="h-3 w-3" aria-hidden />Screen</span>
                  : <span className="font-medium" style={{ color: PALETTE[speakers.indexOf(l.speaker) % PALETTE.length] }}>{l.speaker}</span>}
                <button className="font-mono text-faint hover:text-concept" onClick={() => set({ timelineT: l.timestamp_sec })}>{fmtTime(l.timestamp_sec)}</button>
                {l.redactions > 0 && <span className="inline-flex items-center gap-0.5 text-question" title="Sensitive data was redacted">
                  <ShieldAlert className="h-3 w-3" aria-hidden />{l.redactions} redacted</span>}
              </div>
              <p className={l.source === "ocr" ? "text-muted" : "text-fg/90"}>{l.text}</p>
            </li>
          );
        })}
        {interim && <li className="text-sm italic text-faint">{interim}…</li>}
      </ol>
      <div ref={end} />
      {!follow && (
        <button className="sticky bottom-2 mx-auto mt-2 block rounded-full border border-line bg-surface-2 px-3 py-1 text-xs text-muted hover:text-fg"
          onClick={() => setFollow(true)}>Jump to latest</button>
      )}
    </div>
  );
}
