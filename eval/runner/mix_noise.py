"""Prepare eval recordings: convert raw recordings, then mix outdoor noise at 10 dB and 5 dB SNR.

Owner: Bodke (data pack + Feature G). Formats: contracts/data_formats.md.

    # 1. raw phone recordings (WAV, any rate/channels) named <qid>.wav in eval/questions/raw/
    python eval/runner/mix_noise.py convert
    #    -> eval/questions/<qid>_clean.wav (16 kHz mono PCM16, leading/trailing silence trimmed)

    # 2. mix noise into every *_clean.wav
    python eval/runner/mix_noise.py mix --noise eval/noise/traffic.wav
    #    -> <qid>_snr10.wav and <qid>_snr5.wav next to each clean file

Use a REAL outdoor/traffic recording for --noise (record 2 minutes of street noise on the
phone). Without --noise a synthetic traffic-like noise is used and the script says so:
fine for testing the pipeline, not for the numbers we report to the judges.
Phone apps often save .m4a: convert to WAV first (e.g. `ffmpeg -i in.m4a out.wav`).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fs_wav import RATE, load_16k, write_wav  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
QDIR = ROOT / "eval" / "questions"


def active_rms(x: np.ndarray, frame: int = 320) -> float:
    """RMS over the frames that contain speech (within 30 dB of the loudest frame)."""
    n = len(x) // frame
    if n == 0:
        return float(np.sqrt(np.mean(x**2)) + 1e-12)
    frames = x[: n * frame].reshape(n, frame)
    rms = np.sqrt(np.mean(frames**2, axis=1)) + 1e-12
    keep = rms > rms.max() * 10 ** (-30 / 20)
    return float(np.sqrt(np.mean(rms[keep] ** 2)))


def trim_silence(x: np.ndarray, pad_ms: int = 150) -> np.ndarray:
    frame = 320
    n = len(x) // frame
    if n == 0:
        return x
    rms = np.sqrt(np.mean(x[: n * frame].reshape(n, frame) ** 2, axis=1))
    loud = np.where(rms > rms.max() * 10 ** (-35 / 20))[0]
    if len(loud) == 0:
        return x
    pad = int(RATE * pad_ms / 1000)
    return x[max(0, loud[0] * frame - pad): min(len(x), (loud[-1] + 1) * frame + pad)]


def synthetic_traffic(n: int, seed: int = 7) -> np.ndarray:
    """Brown-ish rumble + passing-vehicle swells + a few horn beeps. For pipeline tests only."""
    rng = np.random.default_rng(seed)
    white = rng.standard_normal(n).astype(np.float32)
    brown = np.cumsum(white)
    brown -= np.convolve(brown, np.ones(4000) / 4000, mode="same")  # remove drift
    brown /= np.abs(brown).max() + 1e-9
    t = np.arange(n) / RATE
    swell = 0.6 + 0.4 * np.sin(2 * np.pi * t / 4.5) ** 2
    noise = brown * swell + 0.15 * white
    for start in rng.uniform(0, max(1, t[-1] - 0.5), size=max(1, int(t[-1] // 6))):
        i, j = int(start * RATE), int((start + 0.35) * RATE)
        noise[i:j] += 0.5 * np.sign(np.sin(2 * np.pi * 420 * t[i:j]))
    return (noise / (np.abs(noise).max() + 1e-9)).astype(np.float32)


def mix_at_snr(speech: np.ndarray, noise: np.ndarray, snr_db: float, offset: int = 0) -> np.ndarray:
    if len(noise) < len(speech):
        noise = np.tile(noise, int(np.ceil(len(speech) / len(noise))) + 1)
    seg = noise[offset % max(1, len(noise) - len(speech)):][: len(speech)]
    s_rms, n_rms = active_rms(speech), float(np.sqrt(np.mean(seg**2)) + 1e-12)
    gain = s_rms / (n_rms * 10 ** (snr_db / 20))
    out = speech + seg * gain
    peak = np.abs(out).max()
    return out / peak * 0.98 if peak > 0.98 else out


def cmd_convert(raw_dir: Path, out_dir: Path) -> int:
    files = sorted(raw_dir.glob("*.wav"))
    for f in files:
        x = trim_silence(load_16k(f))
        write_wav(out_dir / f"{f.stem}_clean.wav", x)
        print(f"{f.name} -> {f.stem}_clean.wav ({len(x) / RATE:.1f} s)")
    if not files:
        print(f"no .wav files in {raw_dir}")
    return len(files)


def cmd_mix(out_dir: Path, noise_path: Path | None, snrs: list[int]) -> int:
    if noise_path:
        noise = load_16k(noise_path)
    else:
        print("WARNING: no --noise given, using SYNTHETIC traffic noise (pipeline test only).")
        noise = synthetic_traffic(RATE * 120)
    clean = sorted(out_dir.glob("*_clean.wav"))
    for k, f in enumerate(clean):
        speech = load_16k(f)
        qid = f.name[: -len("_clean.wav")]
        for snr in snrs:
            write_wav(out_dir / f"{qid}_snr{snr}.wav", mix_at_snr(speech, noise, snr, offset=k * RATE * 3))
        print(f"{qid}: " + ", ".join(f"snr{s}" for s in snrs))
    if not clean:
        print(f"no *_clean.wav files in {out_dir}")
    return len(clean)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("convert", help="raw WAVs -> <qid>_clean.wav (16 kHz mono, trimmed)")
    c.add_argument("--raw-dir", type=Path, default=QDIR / "raw")
    c.add_argument("--out-dir", type=Path, default=QDIR)
    m = sub.add_parser("mix", help="<qid>_clean.wav -> <qid>_snr10.wav, <qid>_snr5.wav")
    m.add_argument("--noise", type=Path, default=None, help="real outdoor/traffic noise WAV")
    m.add_argument("--out-dir", type=Path, default=QDIR)
    m.add_argument("--snr", type=int, nargs="+", default=[10, 5])
    a = p.parse_args(argv)
    if a.cmd == "convert":
        cmd_convert(a.raw_dir, a.out_dir)
    else:
        cmd_mix(a.out_dir, a.noise, a.snr)


if __name__ == "__main__":
    main()
