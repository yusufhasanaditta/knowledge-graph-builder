"use client";
import type { ComponentProps, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-fg text-bg hover:bg-white",
  secondary: "bg-surface-2 text-fg border border-line hover:bg-surface-3 hover:border-line-strong",
  ghost: "text-muted hover:text-fg hover:bg-surface-2",
  danger: "bg-surface-2 text-conflict border border-line hover:border-conflict",
};

export function Button({
  variant = "secondary", size = "md", className = "", ...props
}: ComponentProps<"button"> & { variant?: Variant; size?: "sm" | "md" }) {
  const sz = size === "sm" ? "h-7 px-2 text-xs gap-1.5" : "h-8 px-3 text-sm gap-2";
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center rounded-md font-medium transition-[color,background-color,border-color,transform] duration-150 active:scale-[.97] disabled:opacity-40 disabled:pointer-events-none ${sz} ${VARIANTS[variant]} ${className}`}
    />
  );
}

export function IconButton({ label, children, active, className = "", ...props }:
  ComponentProps<"button"> & { label: string; active?: boolean }) {
  return (
    <button
      aria-label={label}
      title={label}
      aria-pressed={active}
      {...props}
      className={`inline-flex h-8 w-8 items-center justify-center rounded-md transition-[color,background-color,transform] duration-150 active:scale-95 ${active ? "bg-surface-3 text-fg" : "text-muted hover:bg-surface-2 hover:text-fg"} disabled:opacity-40 ${className}`}
    >
      {children}
    </button>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "conflict" | "decision" | "question" | "live" }) {
  const tones = {
    neutral: "border-line text-muted",
    conflict: "border-conflict/50 text-conflict",
    decision: "border-decision/40 text-decision",
    question: "border-question/40 text-question",
    live: "border-live/50 text-live",
  };
  return <span className={`inline-flex items-center gap-1 rounded border px-1.5 py-px text-[11px] font-medium leading-4 ${tones[tone]}`}>{children}</span>;
}

export function Empty({ icon, title, body }: { icon: ReactNode; title: string; body: string }) {
  return (
    <div role="status" className="flex flex-col items-center px-6 py-10 text-center">
      <div className="mb-3 text-faint">{icon}</div>
      <p className="text-sm font-medium text-fg">{title}</p>
      <p className="mt-1 max-w-64 text-xs leading-5 text-muted">{body}</p>
    </div>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="kbd">{children}</kbd>;
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`animate-pulse rounded bg-surface-2 ${className}`} />;
}
