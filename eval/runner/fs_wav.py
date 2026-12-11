"""Small WAV helpers for the eval (16 kHz mono PCM16). Owner: Bodke. Uses only numpy + wave."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE = 16_000


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    """Return (float32 mono samples in -1..1, sample rate). Accepts 8/16/32-bit PCM, any channels."""
    with wave.open(str(path), "rb") as w:
        n, ch, width, rate = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"{path}: unsupported sample width {width}")
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, rate


def resample(x: np.ndarray, rate: int, target: int = RATE) -> np.ndarray:
    """Linear-interpolation resample (fine for speech/noise at these rates)."""
    if rate == target or len(x) == 0:
        return x.astype(np.float32)
    n_out = int(round(len(x) * target / rate))
    t = np.linspace(0, len(x) - 1, n_out)
    return np.interp(t, np.arange(len(x)), x).astype(np.float32)


def load_16k(path: str | Path) -> np.ndarray:
    x, rate = read_wav(path)
    return resample(x, rate, RATE)


def write_wav(path: str | Path, x: np.ndarray, rate: int = RATE) -> None:
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def to_pcm16(x: np.ndarray) -> bytes:
    return (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
