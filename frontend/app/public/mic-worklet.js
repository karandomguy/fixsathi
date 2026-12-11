// AudioWorklet: microphone at the device rate (usually 48 kHz) -> 16 kHz PCM16 mono,
// posted to the page as 40 ms frames (640 samples = 1280 bytes), per contracts/ws_events.md.
// Downsampling averages the input samples that fall in each output sample's window
// (a simple low-pass), which is enough for speech.
const OUT_RATE = 16000;
const FRAME_SAMPLES = 640;

class MicProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / OUT_RATE; // input samples per output sample
    this.pos = 0;                      // fractional read position into `carry`
    this.carry = new Float32Array(0);
    this.out = new Int16Array(FRAME_SAMPLES);
    this.outLen = 0;
    this.enabled = true;
    this.port.onmessage = (e) => { if (e.data && typeof e.data.enabled === "boolean") this.enabled = e.data.enabled; };
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch || !this.enabled) return true;
    const buf = new Float32Array(this.carry.length + ch.length);
    buf.set(this.carry, 0);
    buf.set(ch, this.carry.length);

    let pos = this.pos;
    while (pos + this.step <= buf.length) {
      const start = Math.floor(pos);
      const end = Math.min(buf.length, Math.floor(pos + this.step));
      let sum = 0;
      for (let i = start; i < end; i++) sum += buf[i];
      const v = Math.max(-1, Math.min(1, sum / Math.max(1, end - start)));
      this.out[this.outLen++] = v < 0 ? v * 0x8000 : v * 0x7fff;
      if (this.outLen === FRAME_SAMPLES) {
        const frame = this.out.slice(0);
        this.port.postMessage(frame.buffer, [frame.buffer]);
        this.outLen = 0;
      }
      pos += this.step;
    }
    const keep = Math.floor(pos);
    this.carry = buf.slice(keep);
    this.pos = pos - keep;
    return true;
  }
}

registerProcessor("mic-processor", MicProcessor);
