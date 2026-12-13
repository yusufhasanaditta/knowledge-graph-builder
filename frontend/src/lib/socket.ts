import { WS_URL } from "./api";
import type { ServerMessage } from "./types";

export type ConnState = "connecting" | "open" | "reconnecting" | "closed" | "unauthorized";

/**
 * Resilient session socket: exponential backoff with jitter, bounded outgoing queue
 * while disconnected (nothing spoken is lost during a blip), heartbeat to detect dead links.
 */
export class SessionSocket {
  private ws: WebSocket | null = null;
  private queue: string[] = [];
  private attempt = 0;
  private stopped = false;
  private heartbeat: ReturnType<typeof setInterval> | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(
    private sessionId: string,
    private onMessage: (m: ServerMessage) => void,
    private onState: (s: ConnState, queued: number) => void,
  ) {}

  connect() {
    this.stopped = false;
    this.onState(this.attempt ? "reconnecting" : "connecting", this.queue.length);
    const ws = new WebSocket(`${WS_URL}/ws/sessions/${this.sessionId}`);
    this.ws = ws;
    ws.onopen = () => {
      this.attempt = 0;
      this.onState("open", this.queue.length);
      while (this.queue.length && ws.readyState === WebSocket.OPEN) ws.send(this.queue.shift()!);
      this.onState("open", 0);
      this.heartbeat = setInterval(() => this.send({ type: "ping", ts: Date.now() }), 15000);
    };
    ws.onmessage = (ev) => {
      try {
        this.onMessage(JSON.parse(ev.data));
      } catch {
        /* ignore malformed frames */
      }
    };
    ws.onclose = (ev) => {
      if (this.heartbeat) clearInterval(this.heartbeat);
      if (this.stopped) return this.onState("closed", this.queue.length);
      if (ev.code === 4401 || ev.code === 4404) return this.onState("unauthorized", this.queue.length);
      const delay = Math.min(15000, 500 * 2 ** this.attempt) * (0.7 + Math.random() * 0.6);
      this.attempt++;
      this.onState("reconnecting", this.queue.length);
      this.retryTimer = setTimeout(() => this.connect(), delay);
    };
  }

  send(msg: object) {
    const data = JSON.stringify(msg);
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(data);
    else if ((msg as { type?: string }).type !== "ping") {
      this.queue.push(data);
      if (this.queue.length > 500) this.queue.shift();
      this.onState(this.attempt ? "reconnecting" : "connecting", this.queue.length);
    }
  }

  close() {
    this.stopped = true;
    if (this.retryTimer) clearTimeout(this.retryTimer);
    if (this.heartbeat) clearInterval(this.heartbeat);
    this.ws?.close();
  }
}
