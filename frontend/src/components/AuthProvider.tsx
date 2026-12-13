"use client";
import { Eye, EyeOff, Network } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError } from "@/lib/api";
import type { AppConfig, Me } from "@/lib/types";
import { Button, Skeleton } from "./ui";

interface AuthCtx {
  me: Me;
  config: AppConfig | null;
  can: (perm: string) => boolean;
  logout: () => Promise<void>;
}
const Ctx = createContext<AuthCtx | null>(null);

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [offline, setOffline] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setMe(await api.get<Me>("/api/auth/me"));
      setConfig(await api.get<AppConfig>("/api/config"));
      setOffline(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 0) setOffline(e.message);
      setMe(null);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial auth probe
    void refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    await api.post("/api/auth/logout").catch(() => undefined);
    setMe(null);
  }, []);

  if (me === undefined) {
    return (
      <div className="grid h-full place-items-center" aria-busy="true">
        <Skeleton className="h-8 w-48" />
      </div>
    );
  }
  if (!me) return <Login onDone={refresh} offline={offline} />;
  return (
    <Ctx.Provider value={{ me, config, can: (p) => me.permissions.includes(p), logout }}>{children}</Ctx.Provider>
  );
}

function Login({ onDone, offline }: { onDone: () => Promise<void>; offline: string | null }) {
  const [username, setUsername] = useState("editor");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/auth/login", { username, password });
      await onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-full place-items-center px-4">
      <form onSubmit={submit} className="elev w-full max-w-sm rounded-xl border border-line bg-surface p-6">
        <div className="mb-6 flex items-center gap-2.5">
          <Network className="h-5 w-5 text-concept" aria-hidden />
          <div>
            <h1 className="text-base font-semibold">Knowledge Graph Builder</h1>
            <p className="text-xs text-muted">Live meetings, mapped as you talk</p>
          </div>
        </div>
        {offline && <p role="alert" className="mb-4 rounded border border-conflict/40 px-3 py-2 text-xs text-conflict">{offline}</p>}
        <label htmlFor="u" className="mb-1 block text-xs font-medium text-muted">Username</label>
        <select id="u" value={username} onChange={(e) => setUsername(e.target.value)}
          className="mb-4 h-9 w-full rounded-md border border-line bg-surface-2 px-2 text-sm">
          <option value="editor">editor (run sessions)</option>
          <option value="admin">admin (everything incl. delete)</option>
          <option value="viewer">viewer (read only)</option>
          <option value="reviewer">reviewer (redactions + audit)</option>
          <option value="partner">partner (other workspace)</option>
        </select>
        <label htmlFor="p" className="mb-1 block text-xs font-medium text-muted">Password</label>
        <div className="relative mb-1">
          <input id="p" type={show ? "text" : "password"} autoComplete="current-password" required value={password}
            onChange={(e) => setPassword(e.target.value)} autoFocus
            className="h-9 w-full rounded-md border border-line bg-surface-2 pl-2 pr-9 text-sm" />
          <button type="button" onClick={() => setShow((v) => !v)} aria-label={show ? "Hide password" : "Show password"}
            aria-pressed={show} className="absolute right-1 top-1 grid h-7 w-7 place-items-center rounded text-muted hover:bg-surface-3 hover:text-fg">
            {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        </div>
        <p className="mb-4 text-xs text-faint">The password is SEED_PASSWORD in backend/.env</p>
        {error && <p role="alert" className="mb-3 text-xs text-conflict">{error}</p>}
        <Button type="submit" variant="primary" disabled={busy} className="w-full">{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
    </main>
  );
}
