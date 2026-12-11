// Fake agent: replays contracts/fixtures/demo_events.json over /ws/session, so the
// technician app (E) and the eval runner (G) can be built without the real agent.
//
//   npm run fake-server                 # ws://localhost:8090/ws/session
//   node fake-server.mjs --port 8090 --speed 2 --tone-ms 3000 --loop --drop-at 12
//
// - Waits for session_start, then sends each event `after_ms` after the previous one.
// - Items with "audio_out": true also send a tone (24 kHz PCM16 mono) as binary frames,
//   all at once, so the app has queued audio to flush when `interrupted` arrives.
// - Reconnect: session_start with a resume_handle we issued continues where it stopped.
// - control: pause / resume / end. Mic frames are counted and size-checked (1280 bytes).
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { WebSocketServer } from "ws";

const here = dirname(fileURLToPath(import.meta.url));
const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, all) => {
    if (a.startsWith("--")) acc.push([a.slice(2), all[i + 1] && !all[i + 1].startsWith("--") ? all[i + 1] : "true"]);
    return acc;
  }, []),
);
const PORT = Number(args.port ?? 8090);
const SPEED = Number(args.speed ?? 1);
const TONE_MS = Number(args["tone-ms"] ?? 3000);
const LOOP = args.loop === "true";
const DROP_AT = args["drop-at"] ? Number(args["drop-at"]) : null; // simulate a network drop once, after this event index
let dropped = false;
const FIXTURE = resolve(here, args.fixture ?? "../../contracts/fixtures/demo_events.json");
const EVENTS = JSON.parse(readFileSync(FIXTURE, "utf8")).events;

function tone(ms, hz = 440) {
  const rate = 24000;
  const n = Math.round((rate * ms) / 1000);
  const pcm = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const fade = Math.min(1, i / 480, (n - i) / 480);
    pcm[i] = Math.round(Math.sin((2 * Math.PI * hz * i) / rate) * 0.25 * 0x7fff * fade);
  }
  const chunks = [];
  const per = rate / 10; // 100 ms chunks
  for (let i = 0; i < n; i += per) chunks.push(Buffer.from(pcm.slice(i, i + per).buffer));
  return chunks;
}
const TONE = tone(TONE_MS);

const progress = new Map(); // resume_handle -> next event index
let handleCounter = 0;

const wss = new WebSocketServer({ port: PORT, path: "/ws/session" });
console.log(`fake agent on ws://localhost:${PORT}/ws/session  (${EVENTS.length} events, speed x${SPEED})`);

wss.on("connection", (ws) => {
  let index = 0;
  let timer = null;
  let paused = false;
  let started = false;
  let handle = null;
  let micFrames = 0;
  let badFrames = 0;
  const send = (obj) => ws.readyState === ws.OPEN && ws.send(JSON.stringify(obj));

  const newHandle = () => {
    handle = `h_fake_${++handleCounter}`;
    progress.set(handle, index);
    return handle;
  };

  const next = () => {
    if (paused || ws.readyState !== ws.OPEN) return;
    if (index >= EVENTS.length) {
      if (LOOP) index = 1; else return;
    }
    const item = EVENTS[index];
    timer = setTimeout(() => {
      timer = null;
      let ev = item.event;
      if (ev.type === "session_ready") ev = { ...ev, resume_handle: handle, resumed: false };
      send(ev);
      if (item.audio_out) for (const c of TONE) ws.send(c);
      index++;
      progress.set(handle, index);
      if (DROP_AT !== null && !dropped && index > DROP_AT) {
        dropped = true;
        console.log(`simulating a network drop after event ${index - 1}`);
        ws.terminate();
        return;
      }
      next();
    }, item.after_ms / SPEED);
  };

  ws.on("message", (data, isBinary) => {
    if (isBinary) {
      micFrames++;
      if (data.length !== 1280) badFrames++;
      if (micFrames % 250 === 0) console.log(`mic frames: ${micFrames} (${badFrames} not 1280 bytes)`);
      return;
    }
    let msg;
    try { msg = JSON.parse(data.toString()); } catch { return; }
    if (msg.type === "session_start" && !started) {
      started = true;
      const resumed = msg.resume_handle && progress.has(msg.resume_handle);
      index = resumed ? progress.get(msg.resume_handle) : 0;
      newHandle();
      console.log(`session_start job=${msg.job_id} resume=${msg.resume_handle ?? "-"} -> ${resumed ? `resumed at event ${index}` : "new"}`);
      if (resumed) {
        const job = EVENTS[0].event.job;
        send({ type: "session_ready", session_id: "s_demo", resume_handle: handle, resumed: true, job });
        send({ type: "status", state: "listening" });
      }
      next();
    } else if (msg.type === "control") {
      if (msg.action === "pause") { paused = true; clearTimeout(timer); timer = null; send({ type: "status", state: "paused" }); }
      if (msg.action === "resume" && paused) { paused = false; send({ type: "status", state: "listening" }); next(); }
      if (msg.action === "end") { clearTimeout(timer); send({ type: "status", state: "ended" }); ws.close(); }
    }
  });

  ws.on("close", () => {
    clearTimeout(timer);
    console.log(`closed at event ${index}/${EVENTS.length}; mic frames ${micFrames} (${badFrames} wrong size)`);
  });
});
