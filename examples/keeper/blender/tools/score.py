"""The Keeper - code-made soundtrack (numpy only), synced to the shot times.

Run with Blender's bundled Python (it has numpy):
  python3 tools/score.py out/score.wav   (any Python 3 with numpy; Blender's bundled Python works)
Writes 48 kHz stereo 16-bit, 14.0 s, peak-normalised to -1 dBFS (the encode loudnorms to -14 LUFS).
"""
import sys
import wave
import numpy as np

SR = 48000
DUR = 14.0
N = int(SR * DUR)
t = np.arange(N) / SR
rng = np.random.default_rng(7)

# key times (seconds) - keep in step with film.py
FLASHES = [1.25, 4.62, 7.05]
T_WAKE = 5.2           # the lamp catches
T_FOUND = 8.4          # the beam lands on the lantern
T_BREAK = 9.0          # time-lapse begins
T_DAWN = 11.5          # the poster shot


def env(x0, x1, y0=0.0, y1=1.0):
    """Smooth ramp from y0 (before x0) to y1 (after x1)."""
    s = np.clip((t - x0) / max(x1 - x0, 1e-6), 0, 1)
    s = s * s * (3 - 2 * s)
    return y0 + (y1 - y0) * s


def filt(x, lo=None, hi=None, order=2.0):
    """FFT band filter with soft (Butterworth-like) edges."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if lo:
        g *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    if hi:
        g *= 1 / np.sqrt(1 + (f / hi) ** (2 * order))
    return np.fft.irfft(X * g, n=len(x))


def noise():
    return rng.standard_normal(N)


def slow(seed, rate=0.5):
    """Slow random modulation 0..1."""
    r = np.random.default_rng(seed)
    k = int(DUR * rate * 4) + 4
    pts = r.uniform(0, 1, k)
    xs = np.linspace(0, DUR, k)
    return np.interp(t, xs, pts)


def stereo(l, r=None, width=0.0):
    if r is None:
        r = l
    return np.stack([l, r], 1)


out = np.zeros((N, 2))
storm = env(T_BREAK + 0.3, T_BREAK + 2.2, 1.0, 0.0)          # storm sounds thin through shot 5
dawn = env(T_BREAK + 1.2, T_DAWN, 0.0, 1.0)

# --- wind: band noise with gusts, stereo decorrelated
for ch in (0, 1):
    w = filt(noise(), 150, 900, 1.5)
    gust = 0.35 + 0.65 * slow(10 + ch, 0.7) ** 1.5
    howl = filt(noise(), 500, 700, 4.0) * 0.6 * slow(20 + ch, 0.4)
    out[:, ch] += (w * gust + howl) * 0.09 * (storm + 0.18 * dawn)

# --- rain: bright hiss plus random drop ticks
for ch in (0, 1):
    hiss = filt(noise(), 2500, 9000, 1.5) * 0.05
    ticks = np.zeros(N)
    idx = rng.integers(0, N, 9000)
    ticks[idx] = rng.uniform(0.2, 1.0, len(idx))
    ticks = filt(ticks, 1800, 7000, 1.0) * 0.6
    out[:, ch] += (hiss + ticks * 0.08) * env(T_BREAK + 0.2, T_BREAK + 1.7, 1.0, 0.0)

# --- sea: heavy low swell in the storm, gentle lapping at dawn
for ch in (0, 1):
    body = filt(noise(), 40, 400, 2.0)
    swell = 0.4 + 0.6 * (0.5 + 0.5 * np.sin(2 * np.pi * t / 4.7 + ch)) ** 2
    out[:, ch] += body * swell * 0.12 * storm
    lap = filt(noise(), 300, 2500, 1.5)
    lapenv = (0.5 + 0.5 * np.sin(2 * np.pi * t / 3.1 + 0.7 * ch)) ** 4
    out[:, ch] += lap * lapenv * 0.05 * dawn

# --- thunder on each flash: crack, then a long rolling rumble
for k, tf in enumerate(FLASHES):
    d = t - (tf + 0.15 + 0.25 * k)
    on = d > 0
    crack = filt(noise(), 400, 5000, 1.0) * np.exp(-np.maximum(d, 0) / 0.07) * on
    roll = filt(noise(), 25, 180, 2.0) * np.exp(-np.maximum(d, 0) / 1.6) * on
    roll *= 0.6 + 0.4 * np.sin(2 * np.pi * np.maximum(d, 0) * 1.3) ** 2
    amp = [1.0, 0.8, 0.7][k]
    out[:, 0] += (crack * 0.35 + roll * 0.9) * amp
    out[:, 1] += (crack * 0.3 + roll * 0.95) * amp

# --- low tense drone under the storm
dr = (np.sin(2 * np.pi * 55.0 * t) + 0.6 * np.sin(2 * np.pi * 55.4 * t + 1)
      + 0.4 * np.sin(2 * np.pi * 82.6 * t) + 0.25 * np.sin(2 * np.pi * 110.3 * t + 2))
drenv = env(0.0, 1.5, 0.0, 1.0) * env(T_FOUND - 0.2, T_FOUND + 1.4, 1.0, 0.0)
out += stereo(dr * 0.05 * drenv)


def bell(t0, f0=196.0, amp=0.5, decay=3.5):
    """Struck bell: inharmonic partials with their own decays."""
    ratios = [0.5, 1.0, 1.183, 1.506, 2.0, 2.514, 2.662, 3.011, 4.166]
    amps = [0.6, 1.0, 0.5, 0.45, 0.35, 0.25, 0.2, 0.15, 0.08]
    d = t - t0
    on = d >= 0
    s = np.zeros(N)
    for r, a in zip(ratios, amps):
        s += a * np.sin(2 * np.pi * f0 * r * d) * np.exp(-np.maximum(d, 0) / (decay / (0.6 + r * 0.4)))
    attack = np.clip(d / 0.004, 0, 1)
    return s * on * attack * amp


# --- the lamp wakes: struck bell + a swelling hum
out += stereo(bell(T_WAKE, 146.8, 0.35, 4.0))
hum = (np.sin(2 * np.pi * 73.4 * t) + 0.5 * np.sin(2 * np.pi * 146.8 * t) + 0.3 * np.sin(2 * np.pi * 220.2 * t))
out += stereo(hum * 0.05 * env(T_WAKE, T_WAKE + 0.8) * env(T_FOUND, T_BREAK + 1.0, 1.0, 0.3))


def pad(freqs, t0, t1, rise=1.2, amp=0.05, bright=0.3):
    s = np.zeros(N)
    for i, fq in enumerate(freqs):
        for det in (-0.15, 0.0, 0.17):
            s += np.sin(2 * np.pi * (fq + det) * t + i) + bright * np.sin(2 * np.pi * 2 * (fq + det) * t + i * 2)
    return s * amp / len(freqs) * env(t0, t0 + rise) * env(t1, t1 + 0.8, 1.0, 0.0)


# --- the beam finds the boat: a rising warm chord (D major), carrying into the break
out += stereo(pad([146.8, 185.0, 220.0, 293.7], T_FOUND - 0.4, T_DAWN - 0.4, rise=1.4, amp=0.16))
# --- dawn: soft major pad (D major add9, higher, airy)
out += stereo(pad([293.7, 370.0, 440.0, 329.6, 587.3], T_BREAK + 1.6, 14.5, rise=1.8, amp=0.13, bright=0.15))


def gull(t0, amp=0.08, pan=0.5):
    d = t - t0
    on = (d >= 0) & (d < 0.45)
    fq = 1700 - 900 * np.clip(d / 0.45, 0, 1) ** 0.7 + 60 * np.sin(2 * np.pi * 18 * d)
    ph = 2 * np.pi * np.cumsum(fq) / SR
    s = (np.sin(ph) + 0.4 * np.sin(2 * ph) + 0.2 * np.sin(3 * ph)) * on
    s *= np.sin(np.pi * np.clip(d / 0.45, 0, 1)) ** 0.6
    return np.stack([s * amp * (1 - pan), s * amp * pan], 1)


for tg, pn in ((12.1, 0.3), (12.45, 0.35), (13.05, 0.7), (13.6, 0.6)):
    out += gull(tg, 0.05, pn)
# --- a last soft bell as the lamp goes out
out += stereo(bell(13.1, 293.7, 0.12, 3.0))

# fade in/out, normalise
out *= np.minimum(1, t / 0.15)[:, None] * np.minimum(1, (DUR - t) / 0.4)[:, None]
peak = np.max(np.abs(out))
out = out / peak * 10 ** (-1 / 20)
pcm = (out * 32767).astype(np.int16)
path = sys.argv[1] if len(sys.argv) > 1 else "out/score.wav"
with wave.open(path, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("wrote", path, f"{DUR}s peak was {peak:.3f}")
