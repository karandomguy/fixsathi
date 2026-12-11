// Mic capture (16 kHz PCM16 frames out) and agent playback (24 kHz PCM16 in).
// Served from public/ so the build copies it as-is (AudioWorklet modules must be real files).
const workletUrl = `${import.meta.env.BASE_URL}mic-worklet.js`;

export const AGENT_RATE = 24000;

export class Audio {
  ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private nextTime = 0;
  private sources = new Set<AudioBufferSourceNode>();

  /** Must be called from a tap (browsers need a user gesture for mic + audio). */
  async start(onFrame: (pcm16: ArrayBuffer) => void, opts: { mic: boolean } = { mic: true }): Promise<void> {
    this.ctx = new AudioContext({ latencyHint: "interactive" });
    await this.ctx.resume();
    if (!opts.mic) return; // ?nomic=1: playback only, for testing on a laptop without a mic
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    await this.ctx.audioWorklet.addModule(workletUrl);
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, "mic-processor");
    this.node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => onFrame(e.data);
    src.connect(this.node);
    // Keep the graph pulling without sending mic audio to the speaker.
    const mute = this.ctx.createGain();
    mute.gain.value = 0;
    this.node.connect(mute).connect(this.ctx.destination);
  }

  setMicEnabled(enabled: boolean): void {
    this.node?.port.postMessage({ enabled });
  }

  /** Queue one chunk of agent voice (PCM16 LE mono 24 kHz) right after the previous one. */
  play(chunk: ArrayBuffer): void {
    const ctx = this.ctx;
    if (!ctx || chunk.byteLength < 2) return;
    const pcm = new Int16Array(chunk, 0, Math.floor(chunk.byteLength / 2));
    const buf = ctx.createBuffer(1, pcm.length, AGENT_RATE);
    const data = buf.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) data[i] = pcm[i] / 0x8000;
    const node = ctx.createBufferSource();
    node.buffer = buf;
    node.connect(ctx.destination);
    const at = Math.max(ctx.currentTime + 0.02, this.nextTime);
    node.start(at);
    this.nextTime = at + buf.duration;
    this.sources.add(node);
    node.onended = () => this.sources.delete(node);
  }

  get playing(): boolean {
    return this.sources.size > 0;
  }

  /** Barge-in: stop what is playing AND drop everything queued. Returns how many chunks were dropped. */
  flush(): number {
    const n = this.sources.size;
    for (const s of this.sources) {
      try { s.stop(); } catch { /* already stopped */ }
      s.disconnect();
    }
    this.sources.clear();
    this.nextTime = 0;
    return n;
  }

  async stop(): Promise<void> {
    this.flush();
    this.stream?.getTracks().forEach((t) => t.stop());
    await this.ctx?.close();
    this.ctx = null;
  }
}
