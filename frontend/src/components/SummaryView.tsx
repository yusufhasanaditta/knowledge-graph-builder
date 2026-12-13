"use client";
import { ArrowLeft, CircleHelp, FileDown, Gavel, ListChecks, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api, download } from "@/lib/api";
import { fmtTime } from "@/lib/nodeStyle";
import type { SessionSnapshot } from "@/lib/types";
import { useAuth } from "./AuthProvider";
import { Badge, Button, Skeleton } from "./ui";

/** Auto-generated minutes: summary, decisions, actions, conflicts, open questions. */
export function SummaryView() {
  const { id } = useParams<{ id: string }>();
  const { can } = useAuth();
  const [snap, setSnap] = useState<SessionSnapshot | null>(null);
  const [summary, setSummary] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api.get<SessionSnapshot>(`/api/sessions/${id}`).then(setSnap).catch((e) => setErr(e.message));
    api.get<{ summary: string }>(`/api/sessions/${id}/summary`).then((r) => setSummary(r.summary)).catch(() => setSummary(""));
  }, [id]);

  if (err) return <p role="alert" className="p-8 text-sm text-conflict">{err}</p>;
  const decisions = snap?.nodes.filter((n) => n.type === "decision") ?? [];
  const questions = snap?.nodes.filter((n) => n.type === "question") ?? [];

  return (
    <main className="mx-auto max-w-3xl px-4 py-8">
      <Link href={`/session/${id}`} className="mb-6 inline-flex items-center gap-1.5 text-sm text-muted hover:text-fg"><ArrowLeft className="h-4 w-4" />Back to graph</Link>
      {!snap ? <Skeleton className="h-8 w-2/3" /> : (
        <>
          <header className="mb-8 flex flex-wrap items-start justify-between gap-4">
            <div>
              <h1 className="text-2xl font-semibold">{snap.meta.title}</h1>
              <p className="mt-1 text-sm text-muted">
                {new Date(snap.meta.created_at * 1000).toLocaleString()} · {fmtTime(snap.meta.duration_sec)} · {snap.nodes.length} concepts · {snap.transcript.length} lines
              </p>
            </div>
            {can("export") && (
              <div className="flex gap-2">
                <Button size="sm" onClick={() => download(`/api/sessions/${id}/export?format=pdf`, "minutes.pdf")}><FileDown className="h-3.5 w-3.5" />PDF</Button>
                <Button size="sm" onClick={() => download(`/api/sessions/${id}/export?format=md`, "minutes.md")}><FileDown className="h-3.5 w-3.5" />Markdown</Button>
              </div>
            )}
          </header>

          <Block title="Summary">
            {summary === null ? <div className="space-y-2"><Skeleton className="h-4" /><Skeleton className="h-4 w-4/5" /></div>
              : <p className="leading-7 text-fg/90">{summary || "No summary yet."}</p>}
          </Block>

          {decisions.length > 0 && (
            <Block title="Decisions" icon={<Gavel className="h-4 w-4 text-decision" />}>
              <ul className="space-y-2">{decisions.map((n) => (
                <li key={n.id}><span className="font-medium">{n.label}</span> <span className="font-mono text-xs text-faint">{n.timestamp_label}</span>
                  {n.has_conflict && <span className="ml-2"><Badge tone="conflict">conflict</Badge></span>}
                  <p className="text-sm text-muted">{n.summary}</p></li>))}</ul>
            </Block>
          )}

          {snap.action_items.length > 0 && (
            <Block title="Action items" icon={<ListChecks className="h-4 w-4 text-concept" />}>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs text-muted"><tr><th className="py-1.5 pr-3 font-medium">Task</th><th className="pr-3 font-medium">Owner</th><th className="pr-3 font-medium">Due</th><th className="font-medium">Status</th></tr></thead>
                  <tbody className="divide-y divide-line">{snap.action_items.map((a) => (
                    <tr key={a.id}><td className="py-2 pr-3">{a.task}</td><td className="pr-3 text-muted">{a.owner}</td><td className="pr-3 text-muted">{a.deadline ?? "-"}</td><td><Badge tone={a.status === "completed" ? "decision" : "neutral"}>{a.status}</Badge></td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Block>
          )}

          {snap.contradictions.length > 0 && (
            <Block title="Conflicts with earlier meetings" icon={<TriangleAlert className="h-4 w-4 text-conflict" />}>
              <ul className="space-y-3">{snap.contradictions.map((c) => (
                <li key={c.id} className="text-sm"><Badge tone="conflict">{c.severity}</Badge> <Badge>{c.status}</Badge>
                  <p className="mt-1">Now: &ldquo;{c.current_claim}&rdquo;</p>
                  <p className="text-muted">{c.prior_meeting}: &ldquo;{c.prior_claim}&rdquo;</p></li>))}</ul>
            </Block>
          )}

          {questions.length > 0 && (
            <Block title="Open questions" icon={<CircleHelp className="h-4 w-4 text-question" />}>
              <ul className="list-disc space-y-1 pl-5 text-sm">{questions.map((n) => <li key={n.id}>{n.label}</li>)}</ul>
            </Block>
          )}
        </>
      )}
    </main>
  );
}

function Block({ title, icon, children }: { title: string; icon?: ReactNode; children: ReactNode }) {
  return (
    <section className="mb-8">
      <h2 className="mb-3 flex items-center gap-2 border-b border-line pb-2 text-sm font-semibold">{icon}{title}</h2>
      {children}
    </section>
  );
}
