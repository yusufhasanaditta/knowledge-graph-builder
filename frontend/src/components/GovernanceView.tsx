"use client";
import { Activity, FileClock, ShieldAlert, ShieldCheck, ShieldX, Timer } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import type { TranscriptLine } from "@/lib/types";
import { AppHeader } from "./AppHeader";
import { useAuth } from "./AuthProvider";
import { Badge, Button, Empty, Skeleton } from "./ui";

interface AuditEntry { ts: number; actor: string; action: string; target: string; details: Record<string, unknown> }
interface Metrics {
  llm: Record<string, number>;
  sessions: { session_id: string; title: string; nodes: number; edges: number; merges: number; duplicate_merge_rate: number; p50_audio_to_node_ms: number | null; frames_received: number; contradictions: number }[];
}

/** Audit trail (tamper-evident), redaction review, pipeline metrics, retention. */
export function GovernanceView() {
  const { can, config } = useAuth();
  const [audit, setAudit] = useState<{ chain_valid: boolean; entries_checked: number; entries: AuditEntry[] } | null>(null);
  const [red, setRed] = useState<{ session_id: string; title: string; lines: TranscriptLine[] }[] | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (can("audit_read")) api.get<typeof audit>("/api/audit").then(setAudit).catch(() => undefined);
    if (can("review_redactions")) api.get<typeof red>("/api/redactions").then(setRed).catch(() => undefined);
    api.get<Metrics>("/api/metrics").then(setMetrics).catch(() => undefined);
  }, [can]);

  async function runRetention() {
    const r = await api.post<{ purged: string[] }>("/api/admin/retention/run");
    setMsg(`Retention run complete: ${r.purged.length} session(s) older than ${config?.retention_days} days purged.`);
  }

  return (
    <div className="min-h-full">
      <AppHeader current="governance" />
      <main className="mx-auto grid max-w-6xl gap-6 px-4 py-8 lg:grid-cols-2">
        <Card title="Pipeline metrics" icon={<Activity className="h-4 w-4" />}>
          {!metrics ? <Skeleton className="h-24" /> : (
            <>
              <dl className="mb-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                {Object.entries(metrics.llm).map(([k, v]) => (
                  <div key={k} className="rounded-md border border-line p-2"><dt className="text-faint">{k.replace(/_/g, " ")}</dt><dd className="font-mono text-base">{v}</dd></div>
                ))}
              </dl>
              <table className="w-full text-left text-xs">
                <thead className="text-faint"><tr><th className="py-1 font-medium">Session</th><th className="font-medium">Nodes</th><th className="font-medium">Merge rate</th><th className="font-medium">p50 latency</th><th className="font-medium">Conflicts</th></tr></thead>
                <tbody className="divide-y divide-line">{metrics.sessions.map((s) => (
                  <tr key={s.session_id}><td className="max-w-40 truncate py-1.5">{s.title}</td><td>{s.nodes}</td><td>{Math.round(s.duplicate_merge_rate * 100)}%</td>
                    <td>{s.p50_audio_to_node_ms === null ? "-" : `${s.p50_audio_to_node_ms} ms`}</td><td>{s.contradictions}</td></tr>
                ))}</tbody>
              </table>
            </>
          )}
        </Card>

        <Card title="Retention" icon={<Timer className="h-4 w-4" />}>
          <p className="mb-3 text-sm text-muted">Sessions older than <span className="text-fg">{config?.retention_days} days</span> are hard-deleted every 6 hours: transcript, frames, graph and vector index.</p>
          {can("admin") ? <Button size="sm" onClick={runRetention}>Run retention now</Button> : <p className="text-xs text-faint">Admins only.</p>}
          {msg && <p role="status" className="mt-2 text-xs text-decision">{msg}</p>}
        </Card>

        {can("audit_read") && (
          <Card title="Audit log" icon={<FileClock className="h-4 w-4" />} wide>
            {!audit ? <Skeleton className="h-40" /> : (
              <>
                <p className={`mb-3 flex items-center gap-1.5 text-sm ${audit.chain_valid ? "text-decision" : "text-conflict"}`}>
                  {audit.chain_valid ? <ShieldCheck className="h-4 w-4" /> : <ShieldX className="h-4 w-4" />}
                  Hash chain {audit.chain_valid ? "intact" : "BROKEN: the log was tampered with"} ({audit.entries_checked} entries verified)
                </p>
                <div className="scroll-thin max-h-96 overflow-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-surface text-faint"><tr><th className="py-1 font-medium">Time</th><th className="font-medium">Actor</th><th className="font-medium">Action</th><th className="font-medium">Target</th></tr></thead>
                    <tbody className="divide-y divide-line">{audit.entries.map((e, i) => (
                      <tr key={i}><td className="py-1.5 pr-3 font-mono text-faint">{new Date(e.ts * 1000).toLocaleString()}</td><td className="pr-3">{e.actor}</td>
                        <td className="pr-3"><Badge tone={e.action.includes("delete") || e.action.includes("failed") ? "conflict" : "neutral"}>{e.action}</Badge></td>
                        <td className="font-mono text-faint">{e.target}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              </>
            )}
          </Card>
        )}

        {can("review_redactions") && (
          <Card title="Redaction review" icon={<ShieldAlert className="h-4 w-4" />} wide>
            {!red ? <Skeleton className="h-24" /> : red.length === 0 ? (
              <Empty icon={<ShieldCheck className="h-6 w-6" />} title="Nothing redacted" body="No sensitive data has been detected yet." />
            ) : red.map((s) => (
              <div key={s.session_id} className="mb-4">
                <h3 className="mb-1 text-sm font-medium">{s.title}</h3>
                <ul className="space-y-1 text-xs">{s.lines.map((l) => (
                  <li key={l.id} className="text-muted"><span className="text-fg">{l.speaker}:</span> {l.text} <Badge tone="question">{l.redactions}</Badge></li>
                ))}</ul>
              </div>
            ))}
            <p className="mt-2 text-xs text-faint">Originals are never stored: redaction happens before storage, indexing and any AI call.</p>
          </Card>
        )}
      </main>
    </div>
  );
}

function Card({ title, icon, children, wide }: { title: string; icon: ReactNode; children: ReactNode; wide?: boolean }) {
  return (
    <section className={`rounded-lg border border-line bg-surface p-4 ${wide ? "lg:col-span-2" : ""}`}>
      <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold"><span className="text-muted">{icon}</span>{title}</h2>
      {children}
    </section>
  );
}
