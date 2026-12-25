"""Экран с табами, как в Songsterr: ряды по 4 такта, партии одна под другой. Рисует только то, что видно."""
import tkinter as tk
import score

BG, PANEL, FG, DIM, LINE, ACC = "#17181b", "#22242a", "#f2f2f2", "#8b8f99", "#3d414b", "#ffe066"
COLORS = {"Голос": "#ff9ecb", "Гитара": "#ff7b72", "Бас": "#6cb6ff", "Клавиши": "#c9a7ff", "Синты": "#7ee0b8", "Барабаны": "#ffc36b", "Эффекты": "#ffe066"}
color = lambda n: next((c for k, c in COLORS.items() if n.startswith(k)), FG)
LEFT, STEP, GAP, HEAD = 64, 14, 30, 64


class Tabs(tk.Frame):
    def __init__(self, root):
        super().__init__(root, bg=BG)
        self.side = tk.Frame(self, bg=PANEL, width=245); self.side.pack(side="left", fill="y"); self.side.pack_propagate(False)
        self.cv = tk.Canvas(self, bg=BG, highlightthickness=0)
        bar = tk.Scrollbar(self, command=self.scroll); bar.pack(side="right", fill="y"); self.bar = bar
        self.cv.pack(side="left", fill="both", expand=True)
        self.y, self.d, self.rows, self.high = 0, None, [], 1
        self.cv.bind("<Configure>", lambda e: self.layout())
        self.cv.bind("<MouseWheel>", lambda e: self.move(-e.delta / 120 * 90))
        self.cv.bind("<Button-4>", lambda e: self.move(-90)); self.cv.bind("<Button-5>", lambda e: self.move(90))
        for k, v in (("<Next>", .9), ("<Prior>", -.9), ("<Down>", .15), ("<Up>", -.15)):
            root.bind(k, lambda e, v=v: self.move(v * self.cv.winfo_height()))
        root.bind("<Home>", lambda e: self.move(-1e9)); root.bind("<End>", lambda e: self.move(1e9))

    def load(self, d):
        self.d, self.y, self.on = d, 0, {}
        for w in self.side.winfo_children(): w.destroy()
        tk.Label(self.side, text=d["title"], bg=PANEL, fg=FG, font=("Segoe UI", 13, "bold"), wraplength=220, justify="left").pack(anchor="w", padx=12, pady=(14, 2))
        tk.Label(self.side, text=f"{d['bpm']:.0f} BPM · {d['key']}\n{d['bars']} тактов", bg=PANEL, fg=DIM, font=("Segoe UI", 10), justify="left").pack(anchor="w", padx=12, pady=(0, 10))
        for n in [p["name"] for p in d["parts"]] + (["Барабаны"] if d["drums"] else []) + ["Эффекты"]:
            self.on[n] = tk.BooleanVar(self, True)
            tk.Checkbutton(self.side, text=n, variable=self.on[n], command=self.layout, bg=PANEL, fg=color(n), selectcolor=BG, activebackground=PANEL, activeforeground=color(n),
                           font=("Segoe UI", 10), anchor="w", bd=0, highlightthickness=0).pack(fill="x", padx=8)
        f = tk.Frame(self.side, bg=PANEL); f.pack(fill="x", padx=8, pady=10)
        for t, v in (("Все", True), ("Ничего", False)):
            tk.Button(f, text=t, command=lambda v=v: ([x.set(v) for x in self.on.values()], self.layout()), bg=LINE, fg=FG, relief="flat", font=("Segoe UI", 9)).pack(side="left", expand=True, fill="x", padx=2)
        self.layout()

    def layout(self):
        """Высота каждого ряда из 4 тактов: молчащие в нём партии не занимают места."""
        if not self.d: return
        d, y, self.rows = self.d, 0, []
        kit = [k for k, _ in score.KIT if d["drums"].get(k)]
        for b in range(0, d["bars"], 4):
            at, end, items, top = b * 16, b * 16 + 64, [], y + HEAD
            for p in d["parts"]:
                if self.on[p["name"]].get():
                    ns = [n for n in p["notes"] if at <= n[0] < end]
                    if ns: items.append((top, p["name"], p["strings"], ns)); top += (len(p["strings"]) - 1) * STEP + GAP
            if "Барабаны" in self.on and self.on["Барабаны"].get():
                items.append((top, "Барабаны", kit, None)); top += (len(kit) - 1) * STEP + GAP
            if self.on["Эффекты"].get(): items.append((top, "Эффекты", None, None)); top += GAP + 14
            self.rows.append((y, top + 12, b, items)); y = top + 12
        self.high = max(1, y); self.move(0)

    def scroll(self, kind, v, unit=None):
        h = self.cv.winfo_height()
        if kind == "moveto": self.y = float(v) * self.high; self.move(0)
        else: self.move(int(v) * (h * .9 if unit == "pages" else 60))

    def move(self, dy):
        if not self.d: return
        h = self.cv.winfo_height()
        self.y = max(0, min(self.y + dy, self.high - h)); self.y = max(0, self.y)
        self.bar.set(self.y / self.high, min(1, (self.y + h) / self.high)); self.paint()

    def paint(self):
        c, d, W, H = self.cv, self.d, self.cv.winfo_width(), self.cv.winfo_height()
        c.delete("all"); w = (W - LEFT - 18) / 64
        small, num = ("Segoe UI", 9), ("Consolas", 10, "bold")
        starts = {a: i + 1 for i, (a, _) in enumerate(d["sections"])}
        for y0, y1, b, items in self.rows:
            if y1 < self.y or y0 > self.y + H: continue
            oy, bars = y0 - self.y, min(4, d["bars"] - b); X = lambda k: LEFT + (k - b * 16) * w
            for i in range(bars):
                x = X((b + i) * 16)
                c.create_text(x + 2, oy + 32, text=f"{b + i + 1}", anchor="w", fill=DIM, font=small)
                c.create_text(x + 28, oy + 32, text=d["chords"][b + i], anchor="w", fill=FG, font=("Segoe UI", 11, "bold"))
                if b + i in starts: c.create_text(x + 2, oy + 14, text=f"ЧАСТЬ {starts[b + i]}", anchor="w", fill=ACC, font=("Segoe UI", 9, "bold"))
            for top, name, lines, notes in items:
                t, col = top - self.y, color(name)
                c.create_text(LEFT, t - 12, text=name, anchor="w", fill=col, font=("Segoe UI", 8))
                if name == "Эффекты": self.effects(t, b, bars, X); continue
                n = len(lines); Y = lambda s: t + (n - 1 - s) * STEP
                for i, s in enumerate(lines):
                    yy = Y(i) if notes is not None else t + i * STEP
                    c.create_line(LEFT, yy, X((b + bars) * 16), yy, fill=LINE)
                    c.create_text(LEFT - 8, yy, text=score.note(s) if notes is not None else dict(score.KIT)[s], anchor="e", fill=DIM, font=("Consolas", 9))
                for i in range(bars + 1): c.create_line(X((b + i) * 16), t, X((b + i) * 16), t + (n - 1) * STEP, fill=DIM)
                if notes is not None:
                    for k, long, f in notes:
                        for s, fret in f:
                            x, yy = X(k) + w / 2, Y(s)
                            if long > 1: c.create_line(x, yy, min(X(k + long), X((b + bars) * 16)) - 3, yy, fill=col, width=2)
                            r = 5 if fret < 10 else 9
                            c.create_rectangle(x - r, yy - 6, x + r, yy + 6, fill=BG, outline="")
                            c.create_text(x, yy, text=str(fret), fill=FG, font=num)
                else:
                    for i, s in enumerate(lines):
                        for k, v in d["drums"][s]:
                            if b * 16 <= k < (b + bars) * 16:
                                x, yy, r = X(k) + w / 2, t + i * STEP, 5 if v > .8 else 4 if v > .4 else 2.5
                                c.create_oval(x - r, yy - r, x + r, yy + r, fill=col, outline="")

    def effects(self, t, b, bars, X):
        c, d, end = self.cv, self.d, (b + bars) * 16
        for q in range(b * 4, (b + bars) * 4):  # громкость столбиками
            h = d["vol"][q] * 1.7
            c.create_rectangle(X(q * 4) + 1, t + 16 - h, X(q * 4 + 4) - 1, t + 16, fill=LINE, outline="")
        for kind, k, n in d["fx"]:
            a, z = max(k, b * 16), min(k + n, end)
            if a >= z: continue
            if kind == "rise": c.create_polygon(X(a), t + 16, X(z), t + 16 - 18 * (z - k) / n, X(z), t + 16, X(a), t + 16 - 18 * (a - k) / n, fill="", outline=ACC); c.create_text(X(a) + 4, t - 1, text="нарастание", anchor="w", fill=ACC, font=("Segoe UI", 8))
            if kind == "hit": c.create_line(X(a), t - 6, X(a), t + 16, fill="#ff5555", width=4); c.create_text(X(a) + 6, t - 1, text="обвал", anchor="w", fill="#ff8080", font=("Segoe UI", 8))
            if kind == "fall": c.create_line(X(a), t, X(z), t + 14, fill="#6cb6ff", width=2, arrow="last")
            if kind == "pause": c.create_rectangle(X(a), t, X(z), t + 16, fill="", outline=DIM, dash=(3, 3)); c.create_text(X(a) + 4, t + 8, text="тишина", anchor="w", fill=DIM, font=("Segoe UI", 8))
