"use client";
import { CornerDownLeft, MessagesSquare } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Button, Empty, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/store";
import type { AskResult } from "@/lib/types";

const SUGGESTIONS = ["When is the mobile launch?", "What did we decide about tokens?", "Who owns the threat model?", "What is blocking the release?"];

/** Ask-the-meeting: retrieval over transcripts + nodes, answers cite exact moments. */
export function AskPanel({ sessionId }: { sessionId?: string }) {
  const { can } = useAuth();
  const set = useSession((s) => s.set);
  const select = useSession((s) => s.select);
  const [q, setQ] = useState("");
  const [scope, setScope] = useState<"session" | "all">(sessionId ? "session" : "all");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<AskResult | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function ask(question: string, e?: FormEvent) {
    e?.preventDefault();
    if (question.trim().length < 2) return;
    setBusy(true);
    setErr(null);
    try {
      setRes(await api.post<AskResult>("/api/ask", { question, session_id: scope === "session" ? sessionId : null }));
    } catch (er) {
      setErr(er instanceof Error ? er.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  if (!can("ask")) return <Empty icon={<MessagesSquare className="h-8 w-8" />} title="No access" body="Your role cannot query meetings." />;

  return (
    <div className="flex flex-col gap-3 p-3">
      <form onSubmit={(e) => ask(q, e)} className="flex flex-col gap-2">
        <label htmlFor="ask" className="text-xs font-medium text-muted">Ask about {scope === "session" ? "this meeting" : "all meetings"}</label>
        <div className="relative">
          <input id="ask" value={q} onChange={(e) => setQ(e.target.value)} maxLength={500} placeholder="What did we decide about…"
            className="h-9 w-full rounded-md border border-line bg-surface-2 pl-2.5 pr-9 text-sm placeholder:text-faint" />
          <button type="submit" aria-label="Ask" disabled={busy} className="absolute right-1 top-1 grid h-7 w-7 place-items-center rounded text-muted hover:bg-surface-3 hover:text-fg">
            <CornerDownLeft className="h-4 w-4" />
          </button>
        </div>
        {sessionId && (
          <div role="radiogroup" aria-label="Search scope" className="flex gap-1 text-xs">
            {(["session", "all"] as const).map((s) => (
              <button key={s} type="button" role="radio" aria-checked={scope === s} onClick={() => setScope(s)}
                className={`rounded px-2 py-0.5 ${scope === s ? "bg-surface-3 text-fg" : "text-muted hover:text-fg"}`}>
                {s === "session" ? "This meeting" : "All meetings"}
              </button>
            ))}
          </div>
        )}
      </form>

      {!res && !busy && (
        <div className="flex flex-wrap gap-1.5">
          {SUGGESTIONS.map((s) => (
            <Button key={s} size="sm" variant="ghost" className="border border-line" onClick={() => { setQ(s); void ask(s); }}>{s}</Button>
          ))}
        </div>
      )}
      {busy && <div className="space-y-2" aria-busy="true"><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-4/5" /><Skeleton className="h-4 w-3/5" /></div>}
      {err && <p role="alert" className="text-xs text-conflict">{err}</p>}
      {res && !busy && (
        <div aria-live="polite">
          <p className="whitespace-pre-wrap text-sm leading-6">{res.answer}</p>
          <p className="mt-1 text-[11px] text-faint">Answered by: {res.mode === "offline" ? "offline retrieval (add a free AI key for written answers)" : res.mode}</p>
          {res.citations.length > 0 && (
            <ol className="mt-3 space-y-1.5">
              {res.citations.map((c) => {
                const here = c.session_id === sessionId;
                const body = (
                  <>
                    <span className="font-mono text-concept">[{c.n}]</span>{" "}
                    <span className="text-muted">{here ? "" : `${c.session_title} · `}{c.timestamp_label}</span>
                    <span className="mt-0.5 block line-clamp-2 text-fg/80">{c.text}</span>
                  </>
                );
                return (
                  <li key={c.n} className="rounded-md border border-line p-2 text-xs hover:border-line-strong">
                    {here ? (
                      <button className="w-full text-left" onClick={() => { set({ timelineT: c.timestamp_sec }); if (c.node_id) select(c.node_id); }}>{body}</button>
                    ) : <Link href={`/session/${c.session_id}`}>{body}</Link>}
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </div>
  );
}
