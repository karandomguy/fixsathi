// One WebSocket session per job, with reconnect + resume_handle (contracts/ws_events.md).
import { parseEvent, type AgentEvent } from "./events";

export type Connection = "connecting" | "open" | "reconnecting" | "ended";

export function defaultWsUrl(): string {
  const fromEnv = import.meta.env.VITE_WS_URL as string | undefined;
  if (fromEnv) return fromEnv;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${location.host}/ws/session`; // proxied by Vite in dev
}

type Handlers = {
  onEvent: (e: AgentEvent) => void;
  onAudio: (chunk: ArrayBuffer) => void;
  onConnection: (c: Connection) => void;
};

export class Session {
  private ws: WebSocket | null = null;
  private resumeHandle: string | null = null;
  private retry = 0;
  private timer: number | undefined;
  private ended = false;

  constructor(
    private url: string,
    private jobId: string,
    private languageHint: string | null,
    private h: Handlers,
  ) {}

  connect(): void {
    this.ended = false;
    this.h.onConnection(this.retry === 0 && !this.resumeHandle ? "connecting" : "reconnecting");
    const ws = new WebSocket(this.url);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    ws.onopen = () => {
      this.retry = 0;
      ws.send(JSON.stringify({
        type: "session_start",
        job_id: this.jobId,
        language_hint: this.languageHint,
        resume_handle: this.resumeHandle,
      }));
    };
    ws.onmessage = (m) => {
      if (typeof m.data === "string") {
        const e = parseEvent(m.data);
        if (!e) return;
        if (e.type === "session_ready") {
          if (e.resume_handle) this.resumeHandle = e.resume_handle;
          this.h.onConnection("open");
        }
        if (e.type === "status" && e.state === "ended") this.ended = true;
        this.h.onEvent(e);
      } else {
        this.h.onAudio(m.data as ArrayBuffer);
      }
    };
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.ws = null;
      if (this.ended) {
        this.h.onConnection("ended");
        return;
      }
      this.h.onConnection("reconnecting");
      const delay = Math.min(5000, 500 * 2 ** this.retry++);
      this.timer = window.setTimeout(() => this.connect(), delay);
    };
    ws.onerror = () => ws.close();
  }

  /** Reconnect at once when the phone gets its network back. */
  nudge(): void {
    if (!this.ws && !this.ended) {
      window.clearTimeout(this.timer);
      this.connect();
    }
  }

  sendAudio(frame: ArrayBuffer): void {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(frame);
  }

  control(action: "pause" | "resume" | "end"): void {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type: "control", action }));
    if (action === "end") {
      this.ended = true;
      window.setTimeout(() => this.ws?.close(), 300);
    }
  }

  /** Hindi | English switch: the agent replies in this language from its next answer on. */
  setLanguage(lang: "hi-IN" | "en-IN"): void {
    this.languageHint = lang;     // a reconnect starts in the new language too
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type: "control", action: "language", lang }));
  }

  close(): void {
    this.ended = true;
    window.clearTimeout(this.timer);
    this.ws?.close();
  }
}
