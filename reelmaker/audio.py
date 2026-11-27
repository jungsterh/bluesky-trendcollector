"""Original background audio, synthesized in code (no third-party music).

A soft four-chord pad plus a short tick at the start of each section.
Output: float32 stereo at 48 kHz, peak about -9 dBFS.
"""

from __future__ import annotations

import numpy as np

SR = 48_000

# A minor - F - C - G, MIDI note numbers.
CHORDS = [
    [45, 57, 60, 64],
    [41, 57, 60, 65],
    [48, 55, 60, 64],
    [43, 55, 59, 62],
]
CHORD_SECONDS = 4.0


def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def soundtrack(duration: float, ticks: list[float], sr: int = SR) -> np.ndarray:
    n = int(duration * sr)
    t = np.arange(n) / sr
    out = np.zeros((n, 2), dtype=np.float64)

    # Pad: each chord fades in and out, overlapping its neighbours.
    for i, start in enumerate(np.arange(-1.0, duration, CHORD_SECONDS)):
        chord = CHORDS[i % len(CHORDS)]
        a, b = max(0, int(start * sr)), min(n, int((start + CHORD_SECONDS + 2.0) * sr))
        if a >= b:
            continue
        local = t[a:b] - start
        env = np.clip(local / 1.2, 0, 1) * np.clip((CHORD_SECONDS + 2.0 - local) / 2.0, 0, 1)
        env = env**1.5
        for note in chord:
            f = _hz(note)
            for ch, detune in ((0, 0.9985), (1, 1.0015)):
                wave = np.sin(2 * np.pi * f * detune * t[a:b]) + 0.18 * np.sin(2 * np.pi * 2 * f * detune * t[a:b])
                out[a:b, ch] += wave * env / len(chord)

    out *= 1 + 0.12 * np.sin(2 * np.pi * 0.18 * t)[:, None]  # slow movement

    # Ticks at section changes.
    tick_len = int(0.09 * sr)
    tt = np.arange(tick_len) / sr
    tick = np.sin(2 * np.pi * 1318.5 * tt) * np.exp(-tt * 55) * 0.9
    for s in ticks:
        a = int(s * sr)
        if 0 <= a < n:
            b = min(n, a + tick_len)
            out[a:b] += tick[: b - a, None]

    # Fade in/out and normalise.
    fade = np.ones(n)
    k_in, k_out = int(0.8 * sr), int(1.5 * sr)
    fade[:k_in] = np.linspace(0, 1, k_in)
    fade[-k_out:] = np.linspace(1, 0, k_out)
    out *= fade[:, None]
    peak = np.abs(out).max() or 1.0
    return (out / peak * 0.35).astype(np.float32)
