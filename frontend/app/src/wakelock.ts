// Keep the screen on while the session runs, so the mic doesn't stop in his pocket.
type Sentinel = { release: () => Promise<void>; released: boolean };

export class ScreenAwake {
  private sentinel: Sentinel | null = null;
  private wanted = false;
  supported = typeof navigator !== "undefined" && "wakeLock" in navigator;

  constructor(private onChange: (on: boolean) => void) {
    document.addEventListener("visibilitychange", () => {
      if (this.wanted && document.visibilityState === "visible") void this.acquire();
    });
  }

  async on(): Promise<void> {
    this.wanted = true;
    await this.acquire();
  }

  async off(): Promise<void> {
    this.wanted = false;
    await this.sentinel?.release();
    this.sentinel = null;
    this.onChange(false);
  }

  private async acquire(): Promise<void> {
    if (!this.supported || (this.sentinel && !this.sentinel.released)) return;
    try {
      const s = await (navigator as any).wakeLock.request("screen");
      this.sentinel = s;
      this.onChange(true);
      s.addEventListener("release", () => this.onChange(false));
    } catch {
      this.onChange(false);
    }
  }
}
