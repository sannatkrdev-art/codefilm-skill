"""Code-made sound for a film: a small toolkit of layers driven by a cue list. numpy only.

    python tools/score.py cues.json out/score.wav        (use the Python in .python, it has numpy)

cues.json:
{
  "duration": 6.0,                 seconds (match the film)
  "seed": 7,
  "fade_in": 0.15, "fade_out": 0.5,
  "cues": [
    {"type": "wind",    "from": 0, "to": 6, "level": 0.5, "gusts": 0.7},
    {"type": "rain",    "from": 0, "to": 4, "level": 0.4},
    {"type": "sea",     "from": 0, "to": 6, "level": 0.5, "calm": false},
    {"type": "drone",   "from": 0, "to": 3, "pitch": 55, "level": 0.3},
    {"type": "pad",     "from": 2, "to": 6, "notes": [146.8, 185.0, 220.0, 293.7], "level": 0.3, "rise": 1.5},
    {"type": "thunder", "at": 1.25, "level": 1.0},
    {"type": "bell",    "at": 3.0, "pitch": 196, "level": 0.4, "decay": 3.5},
    {"type": "hit",     "at": 3.0, "level": 0.6, "kind": "boom"},       kind: boom | thud | tick | swell
    {"type": "bird",    "at": 4.0, "level": 0.3, "pan": 0.3}
  ]
}
Every layer with "from"/"to" fades in and out over "fade" seconds (default 0.8). "pan" is 0 left .. 1 right.
Writes 48 kHz stereo 16-bit WAV, peak-normalised to -1 dBFS. The encode then sets -14 LUFS.
The levels are a starting point: the result needs a listen on headphones and on a phone speaker.
"""
import json
import sys
import wave

import numpy as np

SR = 48000


class Score:
    def __init__(self, duration, seed=7):
        self.dur = float(duration)
        self.n = int(SR * self.dur)
        self.t = np.arange(self.n) / SR
        self.rng = np.random.default_rng(seed)
        self.out = np.zeros((self.n, 2))

    # ------------------------------------------------------------ building blocks
    def env(self, x0, x1, y0=0.0, y1=1.0):
        s = np.clip((self.t - x0) / max(x1 - x0, 1e-6), 0, 1)
        s = s * s * (3 - 2 * s)
        return y0 + (y1 - y0) * s

    def window(self, a, b, fade=0.8):
        """1 between a and b with smooth fades at both ends."""
        return self.env(a - fade * 0.5, a + fade * 0.5) * self.env(b - fade * 0.5, b + fade * 0.5, 1.0, 0.0)

    def filt(self, x, lo=None, hi=None, order=2.0):
        """FFT band filter with soft (Butterworth-like) edges."""
        X = np.fft.rfft(x)
        f = np.fft.rfftfreq(len(x), 1 / SR)
        g = np.ones_like(f)
        if lo:
            g *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
        if hi:
            g *= 1 / np.sqrt(1 + (f / hi) ** (2 * order))
        return np.fft.irfft(X * g, n=len(x))

    def noise(self):
        return self.rng.standard_normal(self.n)

    def slow(self, rate=0.5):
        """Slow random modulation 0..1."""
        k = int(self.dur * rate * 4) + 4
        return np.interp(self.t, np.linspace(0, self.dur, k), self.rng.uniform(0, 1, k))

    def add(self, mono_or_lr, pan=0.5, gain=1.0):
        x = np.asarray(mono_or_lr)
        if x.ndim == 1:
            x = np.stack([x * np.sqrt(1 - pan), x * np.sqrt(pan)], 1) * np.sqrt(2)
        self.out += x * gain

    # ------------------------------------------------------------ layers
    def wind(self, a, b, level=0.5, gusts=0.7, fade=0.8, **_):
        w = self.window(a, b, fade)
        for ch in (0, 1):
            band = self.filt(self.noise(), 150, 900, 1.5)
            g = (1 - gusts) + gusts * self.slow(0.7) ** 1.5
            howl = self.filt(self.noise(), 480, 720, 4.0) * 0.6 * self.slow(0.4)
            self.out[:, ch] += (band * g + howl) * 0.09 * level * w

    def rain(self, a, b, level=0.4, fade=0.8, **_):
        w = self.window(a, b, fade)
        for ch in (0, 1):
            hiss = self.filt(self.noise(), 2500, 9000, 1.5) * 0.05
            ticks = np.zeros(self.n)
            idx = self.rng.integers(0, self.n, int(650 * self.dur))
            ticks[idx] = self.rng.uniform(0.2, 1.0, len(idx))
            ticks = self.filt(ticks, 1800, 7000, 1.0) * 0.6
            self.out[:, ch] += (hiss + ticks * 0.08) * level * w

    def sea(self, a, b, level=0.5, calm=False, period=4.7, fade=0.8, **_):
        w = self.window(a, b, fade)
        for ch in (0, 1):
            if calm:
                lap = self.filt(self.noise(), 300, 2500, 1.5)
                e = (0.5 + 0.5 * np.sin(2 * np.pi * self.t / (period * 0.66) + 0.7 * ch)) ** 4
                self.out[:, ch] += lap * e * 0.05 * level * w
            else:
                body = self.filt(self.noise(), 40, 400, 2.0)
                swell = 0.4 + 0.6 * (0.5 + 0.5 * np.sin(2 * np.pi * self.t / period + ch)) ** 2
                self.out[:, ch] += body * swell * 0.12 * level * w

    def drone(self, a, b, pitch=55.0, level=0.3, fade=1.5, **_):
        t = self.t
        d = (np.sin(2 * np.pi * pitch * t) + 0.6 * np.sin(2 * np.pi * pitch * 1.007 * t + 1)
             + 0.4 * np.sin(2 * np.pi * pitch * 1.502 * t) + 0.25 * np.sin(2 * np.pi * pitch * 2.005 * t + 2))
        self.add(d * 0.05 * level * self.window(a, b, fade))

    def pad(self, a, b, notes=(146.8, 185.0, 220.0), level=0.3, rise=1.2, bright=0.3, **_):
        s = np.zeros(self.n)
        for i, fq in enumerate(notes):
            for det in (-0.15, 0.0, 0.17):
                s += np.sin(2 * np.pi * (fq + det) * self.t + i) + bright * np.sin(2 * np.pi * 2 * (fq + det) * self.t + i * 2)
        s *= 0.4 * level / len(notes) * self.env(a, a + rise) * self.env(b - 0.8, b, 1.0, 0.0)
        self.add(s)

    def thunder(self, at, level=1.0, pan=0.5, **_):
        d = self.t - at
        on = d > 0
        dp = np.maximum(d, 0)
        crack = self.filt(self.noise(), 400, 5000, 1.0) * np.exp(-dp / 0.07) * on
        roll = self.filt(self.noise(), 25, 180, 2.0) * np.exp(-dp / 1.6) * on
        roll *= 0.6 + 0.4 * np.sin(2 * np.pi * dp * 1.3) ** 2
        self.add(crack * 0.35 + roll * 0.9, pan, level)

    def bell(self, at, pitch=196.0, level=0.4, decay=3.5, pan=0.5, **_):
        ratios = [0.5, 1.0, 1.183, 1.506, 2.0, 2.514, 2.662, 3.011, 4.166]
        amps = [0.6, 1.0, 0.5, 0.45, 0.35, 0.25, 0.2, 0.15, 0.08]
        d = self.t - at
        dp = np.maximum(d, 0)
        s = np.zeros(self.n)
        for r, a in zip(ratios, amps):
            s += a * np.sin(2 * np.pi * pitch * r * d) * np.exp(-dp / (decay / (0.6 + r * 0.4)))
        self.add(s * (d >= 0) * np.clip(d / 0.004, 0, 1) * level, pan)

    def hit(self, at, level=0.6, kind="boom", pan=0.5, **_):
        d = self.t - at
        dp = np.maximum(d, 0)
        on = d >= 0
        if kind == "boom":       # low cinematic impact
            f = 55 * np.exp(-dp / 0.25) + 32
            s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-dp / 0.9) + self.filt(self.noise(), 30, 300) * np.exp(-dp / 0.12) * 0.6
        elif kind == "thud":
            s = np.sin(2 * np.pi * 70 * d) * np.exp(-dp / 0.12) + self.filt(self.noise(), 60, 600) * np.exp(-dp / 0.04) * 0.4
        elif kind == "tick":
            s = self.filt(self.noise(), 2000, 8000) * np.exp(-dp / 0.015)
        else:                    # swell: reversed-noise rise INTO the time `at`
            u = np.clip((self.t - (at - 1.5)) / 1.5, 0, 1)
            s = self.filt(self.noise(), 200, 6000) * u ** 3 * (self.t < at)
            on = np.ones(self.n, bool)
        self.add(s * on * level, pan)

    def bird(self, at, level=0.3, pan=0.5, **_):
        d = self.t - at
        on = (d >= 0) & (d < 0.45)
        fq = 1700 - 900 * np.clip(d / 0.45, 0, 1) ** 0.7 + 60 * np.sin(2 * np.pi * 18 * d)
        ph = 2 * np.pi * np.cumsum(fq) / SR
        s = (np.sin(ph) + 0.4 * np.sin(2 * ph) + 0.2 * np.sin(3 * ph)) * on
        s *= np.sin(np.pi * np.clip(d / 0.45, 0, 1)) ** 0.6
        self.add(s * 0.2 * level, pan)

    # ------------------------------------------------------------ output
    def write(self, path, fade_in=0.15, fade_out=0.5):
        out = self.out * np.minimum(1, self.t / max(fade_in, 1e-3))[:, None] \
            * np.minimum(1, (self.dur - self.t) / max(fade_out, 1e-3))[:, None]
        peak = float(np.max(np.abs(out))) or 1.0
        out = out / peak * 10 ** (-1 / 20)
        pcm = (np.clip(out, -1, 1) * 32767).astype(np.int16)
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        return peak


SPAN = ("wind", "rain", "sea", "drone", "pad")
POINT = ("thunder", "bell", "hit", "bird")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    spec = json.load(open(sys.argv[1]))
    sc = Score(spec["duration"], spec.get("seed", 7))
    for c in spec["cues"]:
        c = dict(c)
        kind = c.pop("type")
        if kind in SPAN:
            a, b = float(c.pop("from", 0.0)), float(c.pop("to", sc.dur))
            getattr(sc, kind)(a, b, **c)
        elif kind in POINT:
            getattr(sc, kind)(float(c.pop("at")), **c)
        else:
            raise SystemExit(f"unknown cue type: {kind} (use one of {SPAN + POINT})")
    peak = sc.write(sys.argv[2], spec.get("fade_in", 0.15), spec.get("fade_out", 0.5))
    print(f"wrote {sys.argv[2]}: {sc.dur:.2f} s, {len(spec['cues'])} cues, raw peak {peak:.3f}")


if __name__ == "__main__":
    main()
