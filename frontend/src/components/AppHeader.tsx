"use client";
import { LogOut, Network } from "lucide-react";
import Link from "next/link";
import { useAuth } from "./AuthProvider";
import { IconButton } from "./ui";

export function AppHeader({ current }: { current: "sessions" | "global" | "governance" }) {
  const { me, config, can, logout } = useAuth();
  const links = [
    { id: "sessions", href: "/", label: "Sessions" },
    { id: "global", href: "/global", label: "Global graph" },
    ...(can("audit_read") || can("admin") ? [{ id: "governance", href: "/governance", label: "Governance" }] : []),
  ];
  const aiOn = !!config?.llm_provider && config.llm_provider !== "offline";
  return (
    <header className="flex h-12 items-center gap-4 border-b border-line bg-surface px-4">
      <Link href="/" className="flex items-center gap-2 text-sm font-semibold">
        <Network className="h-4 w-4 text-concept" aria-hidden />
        <span className="hidden sm:inline">Knowledge Graph Builder</span>
      </Link>
      <nav aria-label="Main" className="flex gap-1">
        {links.map((l) => (
          <Link key={l.id} href={l.href} aria-current={current === l.id ? "page" : undefined}
            className={`rounded-md px-2.5 py-1 text-sm ${current === l.id ? "bg-surface-3 text-fg" : "text-muted hover:text-fg"}`}>
            {l.label}
          </Link>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-3 text-xs text-muted">
        {config && (
          <span className="hidden items-center gap-1.5 rounded-full border border-line px-2.5 py-1 md:inline-flex"
            title={aiOn ? "A free AI key is configured" : "No AI key: offline extractor, local embeddings and browser speech recognition"}>
            <span aria-hidden className={`h-1.5 w-1.5 rounded-full ${aiOn ? "bg-decision" : "bg-question"}`} />
            AI <span className="text-fg">{aiOn ? config.llm_provider : "offline"}</span>
            <span className="text-faint" aria-hidden>·</span>
            STT <span className="text-fg">{config.server_stt ? "Groq Whisper" : "browser"}</span>
          </span>
        )}
        <span className="flex items-center gap-2">
          <span aria-hidden className="grid h-6 w-6 place-items-center rounded-full bg-surface-3 text-[11px] font-semibold uppercase text-fg">
            {me.display_name.slice(0, 1)}
          </span>
          <span className="hidden sm:inline">{me.display_name}</span>
        </span>
        <IconButton label="Sign out" onClick={logout}><LogOut className="h-4 w-4" /></IconButton>
      </div>
    </header>
  );
}
