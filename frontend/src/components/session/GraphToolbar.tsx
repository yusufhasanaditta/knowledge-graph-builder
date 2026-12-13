"use client";
import { ArrowDownUp, ArrowRightLeft, LayoutGrid, Search } from "lucide-react";
import { useEffect, useMemo, useRef } from "react";
import { useShallow } from "zustand/react/shallow";
import { IconButton, Kbd } from "@/components/ui";
import { NODE_STYLE, NODE_TYPES } from "@/lib/nodeStyle";
import { useSession } from "@/lib/store";

export function GraphToolbar() {
  const { nodes, hiddenTypes, toggleType, search, speaker, direction, set, relayout } = useSession(
    useShallow((s) => ({
      nodes: s.nodes, hiddenTypes: s.hiddenTypes, toggleType: s.toggleType, search: s.search, speaker: s.speaker,
      direction: s.direction, set: s.set, relayout: s.relayout,
    })),
  );
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    nodes.forEach((n) => (c[n.type] = (c[n.type] ?? 0) + 1));
    return c;
  }, [nodes]);
  const searchRef = useRef<HTMLInputElement>(null);

  // "/" jumps to graph search from anywhere except another text field.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key !== "/" || e.ctrlKey || e.metaKey || t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
      e.preventDefault();
      searchRef.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const speakers = useMemo(() => Array.from(new Set(nodes.flatMap((n) => n.speakers))).sort(), [nodes]);

  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-line bg-surface/60 px-3 py-1.5">
      <div className="relative">
        <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-faint" aria-hidden />
        <input ref={searchRef} type="search" aria-label="Search nodes (shortcut: /)" placeholder="Search graph…" value={search}
          onChange={(e) => set({ search: e.target.value })}
          onKeyDown={(e) => e.key === "Escape" && (set({ search: "" }), e.currentTarget.blur())}
          className="peer h-7 w-48 rounded-md border border-line bg-surface-2 pl-7 pr-7 text-xs placeholder:text-faint hover:border-line-strong" />
        {!search && <span aria-hidden className="pointer-events-none absolute right-1.5 top-1/2 -translate-y-1/2 peer-focus:hidden"><Kbd>/</Kbd></span>}
      </div>

      <div role="group" aria-label="Filter by node type" className="flex flex-wrap items-center gap-1">
        {NODE_TYPES.map((t) => {
          const s = NODE_STYLE[t];
          const Icon = s.icon;
          const on = !hiddenTypes.includes(t);
          return (
            <button key={t} aria-pressed={on} onClick={() => toggleType(t)}
              className={`inline-flex h-7 items-center gap-1.5 rounded-md border px-2 text-xs transition-colors ${on ? "border-line bg-surface-2 text-fg" : "border-transparent text-faint line-through"}`}>
              <Icon className="h-3 w-3" style={{ color: on ? s.accent : undefined }} aria-hidden />
              {s.label}
              <span className="font-mono text-[10px] text-faint">{counts[t] ?? 0}</span>
            </button>
          );
        })}
      </div>

      {speakers.length > 0 && (
        <>
          <label htmlFor="spkf" className="sr-only">Filter by speaker</label>
          <select id="spkf" value={speaker ?? ""} onChange={(e) => set({ speaker: e.target.value || null })}
            className="h-7 rounded-md border border-line bg-surface-2 px-1.5 text-xs">
            <option value="">All speakers</option>
            {speakers.map((s) => <option key={s}>{s}</option>)}
          </select>
        </>
      )}

      <div className="ml-auto flex items-center gap-0.5">
        <IconButton label="Left-to-right layout" active={direction === "LR"} onClick={() => set({ direction: "LR" })}><ArrowRightLeft className="h-4 w-4" /></IconButton>
        <IconButton label="Top-to-bottom layout" active={direction === "TB"} onClick={() => set({ direction: "TB" })}><ArrowDownUp className="h-4 w-4" /></IconButton>
        <IconButton label="Re-run auto layout" onClick={relayout}><LayoutGrid className="h-4 w-4" /></IconButton>
      </div>
    </div>
  );
}
