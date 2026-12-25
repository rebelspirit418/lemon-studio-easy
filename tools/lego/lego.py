#!/usr/bin/env python3
"""Лего из песни: mp3/wav -> проект .flp для Lemon Studio.

Из песни берётся только рисунок барабанов (где и что ударили). Звук песни в проект
не попадает: на каждый удар ставится отдельный кубик с ВАШИМ сэмплом с диска.

    python lego.py песня.mp3 -o песня.flp
    python lego.py --hits hits.json -o проверка.flp     # без нейросети

Слушает нейросеть ADTOF (Zehren и др., CC BY-NC-SA 4.0, некоммерческая): drums.onnx, bands.npz.
"""
import argparse, json, math, pathlib, struct

PPQ = 96
HERE = pathlib.Path(__file__).parent
CLASSES = {35: "kick", 38: "snare", 47: "tom", 42: "hat", 49: "cymbal"}


def load(audio):
    import numpy as np, soundfile, soxr
    y, sr = soundfile.read(audio, always_2d=True, dtype="float32")
    y = y.mean(1)
    return y if sr == 44100 else soxr.resample(y, sr, 44100).astype(np.float32)


def detect(audio, step=lambda text: None):
    step("Читаю песню…")
    y = load(audio)
    step("Слушаю барабаны…")
    return detect_wave(y)


def detect_wave(y):
    """[(секунда, 'kick', сила 0..1)], моно 44100."""
    import numpy as np, onnxruntime
    y = np.pad(y, 1024)
    bands = np.load(HERE / "bands.npz")["f"]
    win = np.hanning(2048).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(y, 2048)[::441]
    x = np.concatenate([np.log10(1 + np.abs(np.fft.rfft(frames[i:i + 2000] * win, axis=1))[:, :1024].astype(np.float32) @ bands.T)
                        for i in range(0, len(frames), 2000)]).astype(np.float32)
    net = onnxruntime.InferenceSession(str(HERE / "drums.onnx"), providers=["CPUExecutionProvider"])
    act = net.run(None, {"x": x[None, :, :, None]})[0][0]
    flux = np.concatenate([[0], np.maximum(np.diff(x, axis=0), 0).sum(1)])
    hits = []
    for c, (label, limit) in enumerate(((35, .22), (38, .24), (47, .32), (42, .22), (49, .30))):
        a = act[:, c]
        p = np.pad(a, (10, 1), mode="edge")
        a = np.maximum(0, a - np.convolve(p, np.ones(12) / 12, "valid"))
        q = np.pad(a, (2, 1), mode="edge")
        top = np.max([q[k:k + len(a)] for k in range(4)], axis=0)
        peaks = []
        for i in np.flatnonzero((a >= top) & (a >= limit)):
            if peaks and i - peaks[-1] <= 2:
                if a[i] > a[peaks[-1]]: peaks[-1] = int(i)
            else:
                peaks.append(int(i))
        e = np.array([flux[max(0, i - 2): i + 3].max() for i in peaks])
        ref = np.percentile(e, 90) if len(e) else 1
        hits += [(i / 100, CLASSES[label], float(min(1, v / ref))) for i, v in zip(peaks, e)]
    return split_cymbals(sorted(hits))


def split_cymbals(hits):
    """Нейросеть не различает крэш и райд: редкий сильный удар считаем крэшем, частые ровные райдом."""
    out, last = [], -99
    for t, name, v in hits:
        if name == "cymbal":
            name = "crash" if v >= .7 and t - last > 1.4 else "ride"
            if name == "crash": last = t
        out.append((t, name, v))
    return out


def find_grid(hits, lo=70, hi=190):
    """Темп и сдвиг, при которых удары лучше всего ложатся на шестнадцатые."""
    t = [h[0] for h in hits if h[1] in ("kick", "snare", "hat", "ride")]
    best = (0, 120.0, 0.0)
    coarse = [lo + n * .02 for n in range(int((hi - lo) / .02) + 1)]
    fine = lambda: [best[1] + n * .001 for n in range(-25, 26)]
    for bpm in (b for part in (lambda: coarse, fine) for b in part()):
        s = 15 / bpm
        x = sum(math.cos(2 * math.pi * a / s) for a in t) / len(t)
        y = sum(math.sin(2 * math.pi * a / s) for a in t) / len(t)
        r = math.hypot(x, y)
        if r > best[0] + 1e-9:
            best = (r, bpm, (math.atan2(y, x) / (2 * math.pi) * s) % s)
    score, bpm, phase = best
    # начало такта: малый чаще всего стоит на 2 и 4, бочка на 1
    s = 15 / bpm
    votes = [0.0] * 16
    for a, name, v in hits:
        k = round((a - phase) / s)
        for d in range(16):
            p = (k - d) % 16
            if name == "kick" and p == 0: votes[d] += v
            if name == "crash" and p == 0: votes[d] += 2 * v
            if name == "snare" and p in (4, 8, 12): votes[d] += v
            if name == "snare" and p == 0: votes[d] -= v
    d = max(range(16), key=lambda i: votes[i])
    return bpm, phase + d * s, score


def to_clips(hits, bpm, start, kit, snap=0.6):
    """Кубики: (тик, сэмпл, длина в тиках, дорожка). Близкие к сетке удары ставим ровно."""
    tick = bpm * PPQ / 60
    shift = PPQ * 4 * math.ceil(max(0, start) / (240 / bpm)) - start * tick
    seen, count, last, out = set(), {}, {}, []
    for t, name, v in hits:
        raw = t * tick + shift
        grid = min((round(raw / q) * q for q in (24, 16)), key=lambda g: abs(g - raw) + (0 if g % 24 == 0 else 3))
        pos = round(grid if abs(grid - raw) < 24 * snap / 2 else raw)
        if pos < 0 or (pos, name) in seen:
            continue
        seen.add((pos, name))
        part = kit[name]
        soft = v < 0.45 and "soft" in part
        pool = part["soft" if soft else "hit"]
        run = pos - last.get(name, -999) <= 48
        count[name] = count.get(name, -1) + 1 if run or name != "tom" else 0
        last[name] = pos
        smp = pool[min(count[name] // 2, len(pool) - 1)] if name == "tom" else pool[count[name] % len(pool)]
        out.append((pos, smp["file"], smp["volume"], max(6, round(smp["seconds"] * tick)), part["track"], part["color"]))
        for extra in ([] if soft else part.get("layer", [])):
            out.append((pos, extra["file"], extra["volume"], max(6, round(extra["seconds"] * tick)), part["track"] + " 2", part["color"]))
    # новый удар обрезает хвост предыдущего на той же дорожке, чтобы не было каши
    out.sort(key=lambda c: (c[4], c[0]))
    for i in range(len(out) - 1):
        a, b = out[i], out[i + 1]
        if a[4] == b[4] and a[0] + a[3] > b[0]:
            out[i] = a[:3] + (max(1, b[0] - a[0]),) + a[4:]
    return out


def write_flp(path, title, bpm, clips, root):
    def var(n):
        o = b""
        while True:
            o += bytes([(n & 127) | (128 if n > 127 else 0)]); n >>= 7
            if not n: return o
    B = lambda i, v: bytes([i, v])
    H = lambda i, v: bytes([i]) + struct.pack("<H", v)
    D = lambda i, v: bytes([i]) + struct.pack("<I", v)
    X = lambda i, d: bytes([i]) + var(len(d)) + d
    U = lambda i, s: X(i, (s + "\0").encode("utf-16-le"))
    tracks, chans = [], {}
    for _, f, vol, _, tr, col in clips:
        if tr not in tracks: tracks.append(tr)
        chans.setdefault((f, vol), (len(chans), tr, col))
    e = X(199, b"20.8.4.2576\0") + D(159, 2576) + B(28, 1) + D(156, round(bpm * 1000)) + B(17, 4) + B(18, 4) + B(9, 1) + H(80, 0) + U(194, title)
    for (f, vol), (i, tr, col) in chans.items():
        e += H(64, i) + B(21, 4) + B(0, 1) + U(203, f.rsplit("\\", 1)[-1].rsplit(".", 1)[0].replace("Ghosthack-HS_", ""))
        e += D(128, col) + X(219, struct.pack("<6I", 6400, vol, 0, 256, 0, 0)) + B(22, tracks.index(tr) + 1)
        e += D(135, 60) + D(143, 3) + U(196, root.rstrip("\\") + "\\" + f)
    ms = 60000 / bpm / PPQ
    items = b"".join(
        struct.pack("<IHHIHHHHIff", p, 20480, chans[(f, vol)][0], n, 499 - tracks.index(tr), 0, 120, 64, 0x80806440, 0.0, n * ms)
        for p, f, vol, n, tr, _ in sorted(clips))
    e += H(99, 0) + U(241, "Arrangement") + X(233, items)
    for i, tr in enumerate(tracks):
        e += X(238, struct.pack("<IIIBfiB", i + 1, 0x565148, 0, 1, 1.0, -1, 0) + struct.pack("<IIIIII", 0, 0, 5, 0, 1, 0) + b"\0" * 6) + U(239, tr)
    pathlib.Path(path).write_bytes(b"FLhd" + struct.pack("<IhHH", 6, 0, len(chans), PPQ) + b"FLdt" + struct.pack("<I", len(e)) + e)
    return len(chans), len(items) // 32


def convert(audio, out, kit, bpm=None, step=lambda text: None, hits=None):
    hits = hits or detect(audio, step)
    if len(hits) < 8:
        raise ValueError("Барабаны не найдены")
    step("Раскладываю кубики…")
    tempo, start, score = find_grid(hits, *((bpm * .995, bpm * 1.005) if bpm else ()))
    n, k = write_flp(out, pathlib.Path(out).stem, tempo, to_clips(hits, tempo, start, kit["parts"]), kit["root"])
    return dict(bpm=round(tempo, 2), score=round(score, 2), samples=n, bricks=k)


def main():
    a = argparse.ArgumentParser(description="Песня -> кубики для Lemon Studio")
    a.add_argument("audio", nargs="?"); a.add_argument("-o", "--out")
    a.add_argument("--hits", help="готовый список ударов вместо нейросети")
    a.add_argument("--save-hits"); a.add_argument("--bpm", type=float, help="если темп определился неверно")
    a.add_argument("--kit", default=str(HERE / "kit.json"))
    o = a.parse_args()
    if not (o.audio or o.hits): a.error("нужна песня или --hits")
    kit = json.loads(pathlib.Path(o.kit).read_text(encoding="utf-8"))
    hits = [tuple(h) for h in json.loads(pathlib.Path(o.hits).read_text())] if o.hits else detect(o.audio)
    if o.save_hits: pathlib.Path(o.save_hits).write_text(json.dumps(hits))
    print(convert(o.audio, o.out or pathlib.Path(o.audio or o.hits).stem + ".flp", kit, o.bpm, hits=hits))


if __name__ == "__main__":
    main()
