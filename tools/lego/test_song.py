"""Делает короткую песню из синусов и шума для проверки сборки: 120 BPM, бочка на 1 и 3, малый на 2 и 4."""
import sys, numpy as np, soundfile as sf
sr = 44100; y = np.zeros(sr * 18); rng = np.random.default_rng(1)
for b in range(32):
    i = int((.5 + b * .5) * sr); t = np.arange(int(.25 * sr)) / sr
    kick = np.sin(2 * np.pi * (50 * t + 9 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14) + .3 * rng.normal(size=len(t)) * np.exp(-t * 400)
    snare = (.6 * rng.normal(size=len(t)) + .7 * np.sin(2 * np.pi * 190 * t)) * np.exp(-t * 20)
    y[i:i + len(t)] += .8 * (snare if b % 2 else kick)
sf.write(sys.argv[1], y / abs(y).max() * .8, sr)
