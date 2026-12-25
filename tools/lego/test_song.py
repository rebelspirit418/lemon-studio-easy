"""Короткая песня для проверки сборки: 120 BPM, бас A1 C2 D2 E2 по такту, бочка, малый, хэт, аккорды."""
import sys, numpy as np, soundfile as sf
sr = 44100; y = np.zeros(sr * 36); rng = np.random.default_rng(1); B = 2.0
def put(t, x, v): i = int((.5 + t) * sr); y[i:i + len(x)] += v * x[:max(0, len(y) - i)]
def tone(m, d, dec, h):
    t = np.arange(int(d * sr)) / sr; f = 440 * 2 ** ((m - 69) / 12)
    return sum(np.sin(2 * np.pi * f * k * t) / k ** 1.3 for k in range(1, h)) * np.exp(-t * dec) * np.minimum(1, (d - t) / .02)
for b in range(16):
    r = (33, 36, 38, 40)[b % 4]
    for e in range(4): put(b * B + e * .5, tone(r, .45, 2, 8), .30)
    for m in (0, 7, 12, 15 if r in (33, 38, 40) else 16): put(b * B, tone(r + 24 + m, 1.9, 1.2, 6), .07)
    t = np.arange(int(.25 * sr)) / sr
    for q in range(4):
        if q % 2: put(b * B + q * .5, (.6 * rng.normal(size=len(t)) + .7 * np.sin(2 * np.pi * 190 * t)) * np.exp(-t * 20), .35)
        else: put(b * B + q * .5, np.sin(2 * np.pi * (50 * t + 9 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14) + .3 * rng.normal(size=len(t)) * np.exp(-t * 400), .6)
    for q in range(8): h = rng.normal(size=len(t)) * np.exp(-t * 70); put(b * B + q * .25, np.diff(h, prepend=0), .10)
sf.write(sys.argv[1], np.stack([y, y], 1) / abs(y).max() * .8, sr)
