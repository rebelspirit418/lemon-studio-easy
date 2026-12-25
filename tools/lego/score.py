"""Песня -> табы всех партий по 4 такта, одна под другой.

Дорожки делит Demucs (MIT), ноты слышит Basic Pitch от Spotify (Apache 2.0), барабаны ADTOF.
"""
import math
import numpy as np
import lego

NAMES = "C C# D D# E F F# G G# A A# B".split()
RU = ("kick", "snare", "tom", "hat", "ride", "crash")
note = lambda m: f"{NAMES[m % 12]}{m // 12 - 1}"


# ---------- звук -> дорожки
def split(audio, step):
    """{'drums','bass','guitar','piano','vocals','other'}: стерео 44100."""
    import soundfile, soxr, torch
    from demucs.apply import apply_model
    y, sr = soundfile.read(audio, always_2d=True, dtype="float32")
    if sr != 44100: y = soxr.resample(y, sr, 44100).astype(np.float32)
    y = np.repeat(y, 2, 1) if y.shape[1] == 1 else y[:, :2]
    cls, args, kw, state = torch.load(lego.HERE / "stems.pt", weights_only=False)
    net = cls(*args, **kw); net.load_state_dict(state); net.eval()
    mean, dev = y.mean(), y.std() + 1e-8
    x, size, out = torch.from_numpy((y.T - mean) / dev), 44100 * 30, None
    pad, parts = 44100, math.ceil(len(y) / size)
    for i in range(parts):  # кусками, чтобы хватило памяти и было видно ход
        step(f"Делю на инструменты… {100 * i // parts}%")
        a, b = max(0, i * size - pad), min(len(y), (i + 1) * size + pad)
        with torch.no_grad():
            r = apply_model(net, x[None, :, a:b], shifts=0, overlap=.1)[0].numpy()
        if out is None: out = np.zeros((r.shape[0], len(y), 2), np.float32)
        e = min(len(y), (i + 1) * size)
        out[:, i * size:e] = r[:, :, i * size - a:e - a].transpose(0, 2, 1) * dev
    return dict(zip(net.sources, out)), y


# ---------- дорожка -> ноты
def activity(y):
    """Сила каждой ноты во времени: (кадры, начала, время кадра)"""
    import onnxruntime, soxr
    y = y.mean(1) if y.ndim > 1 else y
    if np.sqrt((y ** 2).mean()) < 1e-4: return None
    y = soxr.resample(y, 44100, 22050).astype(np.float32)
    size, hop = 43844, 43844 - 7680
    y = np.pad(y, (3840, size))
    net = listen.net = getattr(listen, "net", None) or onnxruntime.InferenceSession(str(lego.HERE / "notes.onnx"), providers=["CPUExecutionProvider"])
    name, order = net.get_inputs()[0].name, ["StatefulPartitionedCall:1", "StatefulPartitionedCall:2"]
    starts = range(0, len(y) - size, hop)
    F, O, T = [], [], []
    for n in range(0, len(starts), 16):
        idx = list(starts[n:n + 16])
        f, o = net.run(order, {name: np.stack([y[s:s + size] for s in idx])[..., None]})
        for s, ff, oo in zip(idx, f, o):
            F.append(ff[15:-15]); O.append(oo[15:-15]); T.append((s + np.arange(15, len(ff) - 15) * 256 - 3840) / 22050)
    return np.concatenate(F), np.concatenate(O), np.concatenate(T)


def listen(y, lo=28, hi=100, onset=.5, frame=.3):
    """[(начало, конец, нота, сила)]"""
    act = activity(y)
    if not act: return []
    F, O, T = act
    out = []
    for m in range(max(21, lo), min(108, hi) + 1):
        f, o = F[:, m - 21], O[:, m - 21]
        rise = np.maximum(0, f - np.concatenate([[0, 0], f[:-2]]))  # тихие начала, которые сеть не отметила
        o = np.maximum(o, rise * .9)
        pk = [i for i in range(1, len(o) - 1) if o[i] >= onset and o[i] >= o[i - 1] and o[i] > o[i + 1]]
        for j, i in enumerate(pk):
            end, quiet, stop = i + 1, 0, pk[j + 1] if j + 1 < len(pk) else len(f)
            while end < stop and quiet < 8:
                quiet = quiet + 1 if f[end] < frame else 0; end += 1
            end -= quiet
            if end - i >= 5: out.append((T[i], T[min(end, len(T) - 1)], m, float(f[i:end].mean())))
    return sorted(out)


def riff(y):
    """Тяжёлая гитара: удар медиатора по громкости, высота по ряду обертонов. [(начало, конец, [ноты], сила)]"""
    y = y.mean(1) if y.ndim > 1 else y
    if np.sqrt((y ** 2).mean()) < 1e-4: return []
    h, n = 441, 1024
    m = np.pad(y, (n // 2, n))
    S = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(m, n)[::h] * np.hanning(n).astype(np.float32), axis=1))[:, 2:190]
    L = np.log1p(S * 20 / (np.percentile(S, 99) + 1e-9))
    flux = np.maximum(L[2:] - L[:-2], 0).sum(1); flux = np.concatenate([[0], flux, [0]])
    e = np.sqrt(np.convolve(S.sum(1) ** 2, np.ones(3) / 3, "same")); loud = np.percentile(e, 95)
    base = np.convolve(flux, np.ones(41) / 41, "same")
    pk = [i for i in range(3, len(flux) - 4) if flux[i] == flux[i - 3:i + 4].max() and flux[i] > base[i] * 1.35 + .06 * np.percentile(flux, 98) and e[i:i + 6].max() > loud * .12]
    N = 16384
    fr = np.arange(N // 2 + 1) * 44100 / N
    ms = np.arange(30, 60)
    bins = [[int(round(440 * 2 ** ((k - 69) / 12) * q * N / 44100)) for q in range(1, 11)] for k in ms]
    out = []
    for j, i in enumerate(pk):
        stop = pk[j + 1] if j + 1 < len(pk) else min(len(e) - 1, i + 170)
        end = i + 2
        while end < stop and e[end] > max(loud * .06, e[i:i + 6].max() * .16): end += 1
        a = (i + 1) * h; w = y[a:a + min(8192, max(2600, (end - i) * h))]
        if len(w) < 2000: continue
        P = np.sqrt(np.abs(np.fft.rfft(w * np.hanning(len(w)), N)))
        P = np.maximum(0, P - np.convolve(P, np.ones(61) / 61, "same"))
        # квинта даёт общий ряд обертонов на октаву ниже: ищем пару основной тон + квинта
        near = lambda b: P[max(0, b - 3): b + 4].max()
        one = np.array([sum(near(b) / (1 + .12 * q) for q, b in enumerate(bb)) for bb in bins])
        fifth = np.array([one[k] + .8 * one[k + 7] if k + 7 < len(ms) else 0 for k in range(len(ms))])
        odd = np.array([near(bb[0]) + near(bb[2]) + near(bb[4]) for bb in bins])
        sc = fifth + .8 * odd
        k = int(sc.argmax())
        out.append((i / 100, end / 100, [int(ms[k])] + ([int(ms[k]) + 7] if k + 7 < len(ms) and one[k + 7] > .55 * one[k] else []), float(min(1, e[i:i + 6].max() / loud))))
    return out


def pads(y, g, bands):
    """Тянущиеся партии: что звучит в каждой доле, соседние одинаковые доли сливаются. [{шаг: (длина, [ноты])}]"""
    act = activity(y)
    if not act: return [{} for _ in bands]
    F, _, T = act
    beat = np.floor((T - g.zero) / (4 * g.s)).astype(int)
    res = []
    M = np.zeros((g.bars * 4, 88))
    for b in range(g.bars * 4):
        q = F[beat == b]
        if len(q): M[b] = np.sort(q, axis=0)[len(q) // 3:].mean(0)
    for lo, hi, n, limit in bands:
        part, prev, at = {}, None, 0
        for b in range(g.bars * 4):
            r = [(M[b, m - 21] + (.06 if prev and m in prev else 0), m) for m in range(max(21, lo), min(109, hi))]
            peak = max(r)[0] if r else 0
            now = sorted(m for v, m in sorted(r)[-n:] if v > limit and v > .5 * peak)
            if now and now == prev and b % 4: part[at] = (part[at][0] + 4, now)
            elif now: at = b * 4; part[at] = (4, now)
            prev = now
        res.append(part)
    return res


# ---------- ноты -> сетка
class Grid:
    def __init__(self, hits, seconds, bpm=None):
        self.bpm, start, self.score = lego.find_grid(hits, *((bpm * .995, bpm * 1.005) if bpm else ()))
        self.s = 15 / self.bpm
        self.zero = start - 16 * self.s * math.ceil(max(0, start) / (16 * self.s))
        self.bars = max(1, math.ceil((seconds - self.zero) / (16 * self.s)))

    def at(self, t): return max(0, round((t - self.zero) / self.s))


def steps(notes, g, keep=6):
    """Аккорды по шестнадцатым: {шаг: (длина, [ноты])}"""
    d = {}
    for a, b, m, v in notes:
        d.setdefault(g.at(a), {})
        c = d[g.at(a)]
        c[m] = max(c.get(m, (0, 0)), (v, max(1, round((b - a) / g.s))))
    keys, out = sorted(d), {}
    for i, k in enumerate(keys):
        ms = sorted(sorted(d[k], key=lambda m: -d[k][m][0])[:keep])
        n = max(d[k][m][1] for m in ms)
        nxt = keys[i + 1] if i + 1 < len(keys) else g.bars * 16
        out[k] = (max(1, min(n, nxt - k)), ms)
    return out


def lowest(notes, g):
    """Бас: в каждый момент одна нота, без обертонов."""
    out = {}
    for k, (n, ms) in steps(notes, g, 8).items(): out[k] = (n, [ms[0]])
    return out


def clean(notes):
    """Убирает обертоны: ноту на 12, 19, 24, 28 выше более сильной, если они начались вместе."""
    out = []
    for i, (a, b, m, v) in enumerate(notes):
        ghost = any(abs(a - x) < .05 and m - k in (12, 19, 24, 28, 31, 34, 36) and w > v * 1.15 for x, _, k, w in notes[max(0, i - 25): i + 25])
        if not ghost: out.append((a, b, m, v))
    return out


def same(a, b):
    if not a or not b: return 0
    hit = sum(1 for k in a if k in b and set(x % 12 for x in a[k][1]) & set(x % 12 for x in b[k][1]))
    return hit / max(len(a), len(b))


# ---------- сетка -> табы
TUNINGS = {"гитара": [("стандарт E", [40, 45, 50, 55, 59, 64]), ("drop D", [38, 45, 50, 55, 59, 64]), ("drop C", [36, 43, 48, 53, 57, 62]),
                      ("drop B", [35, 42, 47, 52, 56, 61]), ("7 струн, drop A", [33, 40, 45, 50, 55, 59, 64])],
           "бас": [("стандарт E", [28, 33, 38, 43]), ("drop D", [26, 33, 38, 43]), ("5 струн, B", [23, 28, 33, 38, 43]), ("5 струн, drop A", [21, 28, 33, 38, 43])]}


HIGH = ("по струнам гитары", [40, 45, 50, 55, 59, 64])
LOW = ("по струнам баса", [28, 33, 38, 43, 47, 52])


def fingers(ms, strings):
    """Ноты -> [(струна снизу, лад)]: каждая на своей струне, лады рядом."""
    out, prev, base = [], -1, None
    for j, m in enumerate(ms):
        c = [(abs(m - s - base) if base is not None else (m - s) + (50 if len(strings) - 1 - i < len(ms) - 1 - j else 0), i)
             for i, s in enumerate(strings) if i > prev and 0 <= m - s <= 24]
        if not c: continue
        _, prev = min(c); out.append((prev, int(m - strings[prev])))
        base = base if base is not None else out[-1][1]
    return out


def stave(name, p):
    """Партия -> строй и лады."""
    kind = "гитара" if name in ("Гитара ритм", "Гитара слева", "Гитара справа") else "бас" if name == "Бас" else None
    ms = [m for _, x in p.values() for m in x]
    if kind:
        low = np.percentile(ms, 3)
        tuning, strings = next(((n, s) for n, s in TUNINGS[kind] if s[0] <= low), TUNINGS[kind][-1])
    else: tuning, strings = LOW if np.median(ms) < 52 else HIGH
    fit = lambda m: m + 12 * max(0, math.ceil((strings[0] - m) / 12)) - 12 * max(0, math.ceil((m - strings[-1] - 24) / 12))
    notes = [[int(k), int(n), f] for k, (n, x) in sorted(p.items()) if (f := fingers(sorted({fit(m) for m in x}), strings))]
    return dict(name=name, tuning=tuning, strings=strings, notes=notes)


KIT = (("crash", "CR"), ("ride", "RD"), ("hat", "HH"), ("tom", "TM"), ("snare", "SN"), ("kick", "BD"))
FRET = "0123456789abcdefghijklmno"
MARK = dict(rise="/", hit="!", fall="\\", pause="_")


def text(d):
    """Короткий txt: блоки по 4 такта, всё строго одно под другим. Молчащие партии и пустые струны пропущены."""
    o = [f"{d['title']} | {d['bpm']:.1f} BPM | 4/4 | {d['key']} | {d['bars']} bars",
         "GRID: 1 char = 1/16 note, 16 chars = 1 bar, 4 bars per block, all lines aligned in time.",
         "TAB: number = fret, a=10 b=11 c=12 ... o=24. Left label = open string pitch. Strings with no notes are omitted.",
         "DRUMS: CR crash, RD ride, HH hi-hat, TM tom, SN snare, BD kick. X hard, x normal, o ghost.",
         "FX: / riser, ! drop (all in), \\ level falls, _ silence. VOL: loudness 0-9 per beat.",
         "TUNING (low to high): " + "; ".join(f"{p['name']} = {' '.join(map(note, p['strings']))}" for p in d["parts"]),
         "SECTIONS: " + " ".join(f"{i + 1}:{a + 1}-{b}" for i, (a, b) in enumerate(d["sections"]))]
    for b in range(0, d["bars"], 4):
        n = min(4, d["bars"] - b); at, w = b * 16, n * 16
        line = lambda label, row: f"{label:<3}|" + "|".join("".join(row[j:j + 16]) for j in range(0, w, 16)) + "|"
        o += ["", f"=== {b + 1}-{b + n} ===", "    " + "".join(f"{c or '-':<17}" for c in d["chords"][b:b + n]).rstrip()]
        for p in d["parts"]:
            grid = [["-"] * w for _ in p["strings"]]
            for k, _, f in p["notes"]:
                if at <= k < at + w:
                    for s, fret in f: grid[s][k - at] = FRET[fret]
            used = [i for i, r in enumerate(grid) if set(r) != {"-"}]
            if used: o += [f"[{p['name']}]"] + [line(note(p["strings"][i]), grid[i]) for i in reversed(used)]
        rows = []
        for key, label in KIT:
            r = ["-"] * w
            for k, v in d["drums"].get(key, []):
                if at <= k < at + w: r[k - at] = "X" if v > .8 else "x" if v > .4 else "o"
            if set(r) != {"-"}: rows.append(line(label, r))
        if rows: o += ["[Барабаны]", *rows]
        fx, vol = ["-"] * w, ["-"] * w
        for kind, k, m in d["fx"]:
            for j in range(max(k, at), min(k + m, at + w)):
                if fx[j - at] != "!": fx[j - at] = MARK[kind]
        for j in range(0, w, 4): vol[j] = str(d["vol"][(at + j) // 4])
        o += ["[Эффекты]"] + ([line("FX", fx)] if set(fx) != {"-"} else []) + [line("VOL", vol)]
    return "\n".join(o) + "\n"


MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def key_of(w):
    return max((np.corrcoef(np.roll(p, k), w)[0, 1], f"{NAMES[k]} {n}") for k in range(12) for p, n in ((MAJ, "мажор"), (MIN, "минор")))[1]


def chord_of(w, root):
    if w.sum() < 2: return ""
    best = (-9, "")
    for r in range(12):
        for name, tones in (("", (0, 4, 7)), ("m", (0, 3, 7)), ("5", (0, 7)), ("dim", (0, 3, 6)), ("7", (0, 4, 7, 10)), ("m7", (0, 3, 7, 10))):
            q = sum(w[(r + t) % 12] for t in tones) / w.sum() - .09 * len(tones) + (.12 if r == root else 0)
            best = max(best, (q, NAMES[r] + name))
    return best[1]


def effects(y, g):
    """Метки по сетке: ('rise'|'hit'|'fall'|'pause', шаг, длина) и громкость 0-9 на каждую долю."""
    n = int(g.s * 44100); off = int(g.zero * 44100)
    m = np.pad(y.mean(1), (max(0, -off), n)); m = m[max(0, off):]
    m = m[: len(m) // n * n].reshape(-1, n)
    lev = 10 * np.log10((m ** 2).mean(1) + 1e-9)
    sp = np.abs(np.fft.rfft(m * np.hanning(n), axis=1)); fr = np.fft.rfftfreq(n, 1 / 44100)
    air = 10 * np.log10((sp[:, fr > 5000] ** 2).mean(1) + 1e-9)
    size = min(len(lev), g.bars * 16); ref, out = np.percentile(lev[:size], 70), []
    on = np.flatnonzero(lev[:size] > ref - 25)
    i, last = (on[0], on[-1]) if len(on) else (0, 0)
    while i < last:
        j = i
        while j < last and lev[j] < ref - 25: j += 1
        if j - i >= 2: out.append(("pause", int(i), int(j - i)))
        i = max(j, i + 1)
    seen = -99
    for k in range(16, size, 4):
        if k - seen < 16: continue
        q = air[k - 16:k].reshape(4, 4).mean(1)
        if q[0] < q[1] < q[2] < q[3] and q[3] - q[0] > 9 and lev[k:k + 4].max() > ref - 8:
            seen = k; out.append(("rise", k - 16, 16))
    for k in range(16, size - 15, 16):
        jump = lev[k:k + 16].mean() - lev[k - 16:k].mean()
        if jump > 6: out.append(("hit", k, 1))
        if jump < -6: out.append(("fall", k, 4))
    beat = [lev[k:k + 4].mean() if len(lev[k:k + 4]) else -90 for k in range(0, g.bars * 16, 4)]
    top = np.percentile(beat, 98)
    return sorted(out, key=lambda e: e[1]), [int(np.clip(round(9 + (x - top) / 4), 0, 9)) for x in beat]


def sections(loud, parts, g):
    """Границы там, где меняется состав или громкость; куски не короче 4 тактов."""
    play = lambda b: np.array([any(b * 16 <= k < b * 16 + 16 for k in p) for p in parts], float)
    v = [np.concatenate([play(b), [np.mean(loud[b * 4:b * 4 + 4]) / 3]]) for b in range(g.bars)]
    new = {b: np.abs(np.mean(v[b:b + 4], 0) - np.mean(v[b - 4:b], 0)).sum() + (.5 if b % 4 == 0 else 0) + (.4 if b % 8 == 0 else 0) for b in range(4, g.bars - 3)}
    cuts = [0, g.bars]
    for b in sorted(new, key=lambda b: -new[b]):
        gap = min(abs(b - c) for c in cuts)
        if (new[b] > 2.4 and gap >= 4) or (gap >= 8 and b % 8 == 0): cuts.append(b)
    cuts = sorted(cuts)[:-1]
    return list(zip(cuts, cuts[1:] + [g.bars]))


def write(title, stems, y, bpm=None, step=lambda t: None):
    step("Слушаю барабаны…")
    hits = lego.detect_wave(stems["drums"].mean(1))
    raw = {}
    for name, lo, hi in (("bass", 23, 60), ("piano", 28, 100), ("vocals", 45, 88)):
        step(f"Читаю ноты: {dict(bass='бас', piano='клавиши', vocals='вокал')[name]}…")
        raw[name] = clean(listen(stems[name], lo, hi)) if name != "bass" else listen(stems[name], lo, hi)
    step("Читаю ноты: гитара…")
    gl, gr = (clean(listen(stems["guitar"][:, c], 33, 90)) for c in (0, 1))
    if len(hits) < 8: hits = [(n[0], "kick", n[3]) for v in raw.values() for n in v] + [(n[0], "kick", n[3]) for n in gl]
    if len(hits) < 8: raise ValueError("В файле не слышно ни барабанов, ни нот")
    g = Grid(hits, len(y) / 44100, bpm)
    step("Пишу текст…")
    level = {k: 10 * np.log10((v ** 2).mean() + 1e-12) for k, v in stems.items()}
    full = 10 * np.log10((y ** 2).mean() + 1e-12)
    heard = lambda k: level[k] > full - 32
    parts = []
    if heard("vocals"): parts.append(("Голос или соло", {k: (n, [ms[-1]]) for k, (n, ms) in steps(raw["vocals"], g).items()}))
    if heard("guitar"):
        a, b = ({g.at(t): (max(1, round((e - t) / g.s)), ms) for t, e, ms, v in riff(stems["guitar"][:, c])} for c in (0, 1))
        low = lowest(raw["bass"], g) if heard("bass") else {}
        for p in (a, b):  # короткие глухие ноты: высоту надёжнее взять у баса, если он играет вместе с гитарой
            for k, (n, ms) in p.items():
                if k in low and n <= 2 and 0 < abs((low[k][1][0] - ms[0] + 6) % 12 - 6) <= 4: p[k] = (n, [low[k][1][0] + (12 if low[k][1][0] < 33 else 0)])
        a, b = ({k: (min(n, min([x for x in p if x > k], default=k + 16) - k), ms) for k, (n, ms) in p.items()} for p in (a, b))
        if same(a, b) > .55: parts.append(("Гитара ритм", a if len(a) >= len(b) else b))
        else: parts += [("Гитара слева", a), ("Гитара справа", b)]
        parts.append(("Гитара верх", steps([n for n in gl + gr if n[2] >= 60], g, 2)))
    if heard("bass"): parts.append(("Бас", lowest(raw["bass"], g)))
    if heard("piano"):
        parts += [("Клавиши, правая", steps([n for n in raw["piano"] if n[2] >= 60], g, 4)), ("Клавиши, левая", steps([n for n in raw["piano"] if n[2] < 60], g, 4))]
    if heard("other"):
        parts += zip(("Синты и струнные, верх", "Синты и струнные, середина", "Синты и струнные, низ"), pads(stems["other"], g, ((72, 109, 2, .22), (55, 72, 3, .22), (28, 55, 2, .22))))
    parts = [(n, p) for n, p in parts if len(p) >= max(4, g.bars // 12)]
    drums = {}
    for t, name, v in hits: drums.setdefault(name, {}); drums[name][g.at(t)] = max(v, drums[name].get(g.at(t), 0))
    drums = {k: v for k, v in drums.items() if k in RU}
    skip = min([k for _, p in parts for k in p] + [k for d in drums.values() for k in d], default=0) // 16 * 16
    if skip:  # пустые такты до начала песни не считаем
        parts = [(n, {k - skip: v for k, v in p.items()}) for n, p in parts]
        drums = {n: {k - skip: v for k, v in d.items()} for n, d in drums.items()}
        g.zero += skip * g.s; g.bars -= skip // 16
    last = max([k for _, p in parts for k in p] + [k for d in drums.values() for k in d], default=0)
    g.bars = min(g.bars, last // 16 + 1)
    fx, loud = effects(y, g)
    W = np.zeros((g.bars, 12)); root = [None] * g.bars
    for name, p in parts:
        for k, (n, ms) in p.items():
            if k // 16 < g.bars:
                for m in ms: W[k // 16, m % 12] += n
                if name == "Бас" and (root[k // 16] is None or k % 16 == 0): root[k // 16] = ms[0] % 12
    chords = [chord_of(W[b], root[b]) for b in range(g.bars)]
    secs = sections(loud, [p for _, p in parts] + list(drums.values()), g)
    return dict(title=title, bpm=float(g.bpm), key=key_of(W.sum(0)), bars=int(g.bars), chords=chords, sections=[[int(a), int(b)] for a, b in secs],
                parts=[stave(n, p) for n, p in parts], drums={n: sorted([int(k), float(v)] for k, v in d.items() if k < g.bars * 16) for n, d in drums.items()},
                fx=fx, vol=loud), hits, g, parts, drums


def convert(audio, out, title, bpm=None, step=lambda t: None):
    import export, json
    stems, y = split(audio, step)
    d, hits, g, parts, drums = write(title, stems, y, bpm, step)
    base = str(out).rsplit(".", 1)[0]
    with open(base + ".lego", "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False)
    with open(out, "w", encoding="utf-8-sig") as f: f.write(text(d))
    for save in (lambda: export.midi(base + ".mid", parts, drums, g), lambda: export.tabs(base + ".gp5", d)):
        try: save()
        except Exception as e: step(f"Файл не сохранился: {e}")  # из-за табов текст не пропадёт
    return hits, d


if __name__ == "__main__":
    import pathlib, sys
    src = pathlib.Path(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else src.stem + ".txt"
    convert(str(src), out, src.stem, step=lambda t: print(t, flush=True))
