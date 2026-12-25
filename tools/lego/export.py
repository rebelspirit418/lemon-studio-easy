"""Те же партии для других программ: .gp5 (TuxGuitar, Songsterr, Guitar Pro) и .mid (Lemon Studio, MuseScore)."""
import struct
import guitarpro as gp
import score

GM = dict(kick=36, snare=38, tom=45, hat=42, ride=51, crash=49)
VOICE = (("Голос", 53), ("Гитара", 30), ("Бас", 34), ("Клавиши", 0), ("Синты", 48))
LATIN = {"Голос или соло": "Vocal or solo", "Гитара ритм": "Rhythm guitar", "Гитара слева": "Guitar left", "Гитара справа": "Guitar right", "Гитара верх": "Lead guitar",
         "Бас": "Bass", "Клавиши, правая": "Keys right hand", "Клавиши, левая": "Keys left hand", "Синты и струнные, верх": "Strings high",
         "Синты и струнные, середина": "Strings mid", "Синты и струнные, низ": "Strings low", "Барабаны": "Drums"}  # формат gp5 не знает кириллицы
WIDE = [21, 33, 45, 50, 55, 64, 76]
voice = lambda name: next(v for k, v in VOICE if name.startswith(k))


def midi(path, parts, drums, g):
    def var(n):
        o = bytes([n & 127]); n >>= 7
        while n: o = bytes([n & 127 | 128]) + o; n >>= 7
        return o
    def track(name, events):
        name = name.encode("utf-8"); o, last = b"\0\xff\x03" + var(len(name)) + name, 0
        for t, order, data in sorted(events): o += var(t - last) + data; last = t
        o += b"\0\xff\x2f\0"; return b"MTrk" + struct.pack(">I", len(o)) + o
    out = [track("Темп", [(0, 0, b"\xff\x51\x03" + round(6e7 / g.bpm).to_bytes(3, "big"))])]
    free = [c for c in range(16) if c != 9]
    for i, (name, p) in enumerate(parts):
        c = free[i % 15]; ev = [(0, 0, bytes([0xC0 | c, voice(name)]))]
        for k, (n, ms) in p.items():
            for m in ms: ev += [(k * 24, 2, bytes([0x90 | c, m, 96])), ((k + n) * 24 - 1, 1, bytes([0x80 | c, m, 0]))]
        out.append(track(name, ev))
    ev = [e for d, hits in drums.items() for k, v in hits.items() for e in ((k * 24, 2, bytes([0x99, GM[d], int(40 + 85 * v)])), (k * 24 + 12, 1, bytes([0x89, GM[d], 0])))]
    if ev: out.append(track("Барабаны", ev))
    with open(path, "wb") as f: f.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(out), 96) + b"".join(out))


def place(ms, strings):
    """Ноты по струнам (номер струны, лад), каждая на своей."""
    used, out = set(), []
    for m in sorted(ms):
        for i, s in enumerate(strings):
            if i not in used and 0 <= m - s <= 24:
                used.add(i); out.append((len(strings) - i, m - s)); break
    return out


def tabs(path, title, parts, drums, g):
    song = gp.Song(title=title.encode("cp1252", "ignore").decode("cp1252").strip() or "Song", tempo=round(g.bpm)); song.tracks = []; song.measureHeaders = []
    for b in range(g.bars): song.measureHeaders.append(gp.MeasureHeader(number=b + 1, start=960 + b * 3840))
    todo = []
    for name, p in parts:
        kind = "гитара" if name.startswith("Гитара") else "бас" if name == "Бас" else None
        strings = next((s for n, s in score.TUNINGS[kind] if n == score.tab(p, kind, g)[0]), WIDE) if kind else WIDE
        todo.append((name, strings, voice(name), {k: (n, place(ms, strings)) for k, (n, ms) in p.items()}, False))
    d = {}
    for name, hits in drums.items():
        for k in hits: d.setdefault(k, []).append(GM[name])
    if d: todo.append(("Барабаны", [0] * 6, 0, {k: (1, [(i + 1, m) for i, m in enumerate(v[:6])]) for k, v in d.items()}, True))
    names = {16: (1, 0), 12: (2, 1), 8: (2, 0), 6: (4, 1), 4: (4, 0), 3: (8, 1), 2: (8, 0), 1: (16, 0)}
    free = [c for c in range(16) if c != 9]
    for i, (name, strings, prog, p, perc) in enumerate(todo):
        c = 9 if perc else free[i % 15]
        t = gp.Track(song, number=i + 1, name=LATIN[name], isPercussionTrack=perc, fretCount=24, measures=[],
                     strings=[gp.GuitarString(j + 1, s) for j, s in enumerate(reversed(strings))],
                     channel=gp.MidiChannel(channel=c, effectChannel=c, instrument=prog))
        for b, head in enumerate(song.measureHeaders):
            bar = gp.Measure(t, head); v = bar.voices[0]
            keys = [k for k in sorted(p) if b * 16 <= k < b * 16 + 16]
            line, at = [], b * 16
            for j, k in enumerate(keys):
                if k > at: line.append((k - at, []))
                end = min(keys[j + 1] if j + 1 < len(keys) else b * 16 + 16, k + p[k][0]); line.append((end - k, p[k][1])); at = end
            if at < b * 16 + 16: line.append((b * 16 + 16 - at, []))
            for n, notes in line:
                first = True
                while n:
                    size = next(x for x in names if x <= n); n -= size; val, dot = names[size]
                    beat = gp.Beat(v, duration=gp.Duration(value=val, isDotted=bool(dot)), status=gp.BeatStatus.normal if notes else gp.BeatStatus.rest)
                    for s, fret in notes:
                        beat.notes.append(gp.Note(beat, value=fret, string=s, type=gp.NoteType.normal if first else gp.NoteType.tie))
                    v.beats.append(beat); first = False
            t.measures.append(bar)
        song.tracks.append(t)
    gp.write(song, str(path), version=(5, 1, 0))
