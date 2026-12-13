"use client";
import { ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "./ui";

interface Props {
  open: boolean;
  mode: "session" | "demo";
  onCancel: () => void;
  onConfirm: (v: { title: string; kind: "meeting" | "lecture" }) => Promise<void>;
}

/** Host must explicitly confirm participant consent before anything is recorded or indexed. */
export function ConsentDialog({ open, mode, onCancel, onConfirm }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<"meeting" | "lecture">("meeting");
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal(); // native modal: focus trap + Esc + inert background
    if (!open && d.open) d.close();
  }, [open]);

  // Unmounting an open modal can leave the page inert in Chromium: always close it first.
  useEffect(() => {
    const d = ref.current;
    return () => {
      if (d?.open) d.close();
    };
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await onConfirm({ title: title.trim() || "Untitled session", kind });
    } catch (er) {
      setErr(er instanceof Error ? er.message : "Failed");
      setBusy(false);
    }
  }

  return (
    <dialog ref={ref} onCancel={onCancel} aria-labelledby="consent-title"
      className="m-auto w-[min(440px,calc(100%-2rem))] rounded-lg border border-line-strong bg-surface p-0 text-fg backdrop:bg-black/60">
      <form onSubmit={submit} className="p-5">
        <h2 id="consent-title" className="mb-1 flex items-center gap-2 text-base font-semibold">
          <ShieldCheck className="h-4 w-4 text-decision" aria-hidden />
          {mode === "demo" ? "Start the demo meeting" : "Start a recorded session"}
        </h2>
        <p className="mb-4 text-sm text-muted">
          {mode === "demo"
            ? "Replays a scripted architecture meeting offline. It conflicts on purpose with three earlier meetings."
            : "Audio and screen captures are transcribed, redacted for sensitive data, encrypted at rest, and indexed for this workspace only."}
        </p>
        {mode === "session" && (
          <>
            <label htmlFor="title" className="mb-1 block text-xs font-medium text-muted">Title</label>
            <input id="title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} placeholder="e.g. Sprint 13 planning"
              className="mb-3 h-9 w-full rounded-md border border-line bg-surface-2 px-2.5 text-sm placeholder:text-faint" autoFocus />
            <fieldset className="mb-4">
              <legend className="mb-1 text-xs font-medium text-muted">Type</legend>
              <div className="flex gap-2 text-sm">
                {(["meeting", "lecture"] as const).map((k) => (
                  <label key={k} className={`flex cursor-pointer items-center gap-2 rounded-md border px-3 py-1.5 ${kind === k ? "border-line-strong bg-surface-2" : "border-line"}`}>
                    <input type="radio" name="kind" value={k} checked={kind === k} onChange={() => setKind(k)} className="accent-[var(--c-concept)]" />
                    {k === "meeting" ? "Meeting" : "Lecture"}
                  </label>
                ))}
              </div>
            </fieldset>
          </>
        )}
        <label className="mb-4 flex gap-2.5 rounded-md border border-line p-3 text-sm">
          <input type="checkbox" required checked={agreed} onChange={(e) => setAgreed(e.target.checked)} className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--c-decision)]" />
          <span>I confirm every participant has been told this session is being recorded and has agreed to it.</span>
        </label>
        {err && <p role="alert" className="mb-3 text-xs text-conflict">{err}</p>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onCancel}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!agreed || busy}>{busy ? "Starting…" : mode === "demo" ? "Start demo" : "Start session"}</Button>
        </div>
      </form>
    </dialog>
  );
}
