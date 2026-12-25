"""Окно «Лего из песни»: бросил mp3, получил все партии текстом (и кубики барабанов, если есть сэмплы)."""
import json, os, pathlib, subprocess, sys, threading, time, tkinter as tk
from tkinter import filedialog
import lego, score

BG, CARD, FG, DIM, ACC = "#17181b", "#22242a", "#f2f2f2", "#9a9da6", "#ffe066"
OUT = pathlib.Path.home() / "Music" / "Lego"
LEMON = pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Lemon Studio Easy" / "lemonstudio.exe"


def find_kit():
    """Сэмплы не обязательны: без них просто не будет кнопки с кубиками."""
    k = json.loads((lego.HERE / "kit.json").read_text(encoding="utf-8"))
    probe = k["parts"]["kick"]["hit"][0]["file"]
    for p in (k["root"], str(pathlib.Path.home() / "Desktop" / "samples final")):
        if (pathlib.Path(p) / probe).exists(): return dict(k, root=p)
    return None


def free(stem):
    out, n = OUT / stem, 2
    while out.exists():  # старое не затираем
        out = OUT / f"{stem} {n}"; n += 1
    out.mkdir(parents=True); return out


class App:
    def __init__(self, root):
        self.root, self.busy, self.text, self.flp = root, False, None, None
        root.title("Лего из песни"); root.configure(bg=BG); root.geometry("560x390"); root.resizable(False, False)
        card = tk.Frame(root, bg=CARD, highlightbackground=ACC, highlightthickness=2, cursor="hand2")
        card.pack(fill="both", expand=True, padx=22, pady=(22, 12))
        self.big = tk.Label(card, text="Брось сюда mp3", bg=CARD, fg=FG, font=("Segoe UI", 22, "bold"), wraplength=480)
        self.big.pack(expand=True, side="top", pady=(50, 0))
        self.small = tk.Label(card, text="или нажми, чтобы выбрать", bg=CARD, fg=DIM, font=("Segoe UI", 12), wraplength=480)
        self.small.pack(expand=True, side="top", pady=(0, 50))
        for w in (card, self.big, self.small): w.bind("<Button-1>", lambda e: self.pick())
        bar = tk.Frame(root, bg=BG); bar.pack(fill="x", padx=22, pady=(0, 18))
        mk = lambda t, f: tk.Button(bar, text=t, command=f, state="disabled", bg=ACC, fg="#17181b", disabledforeground="#8a8264", activebackground=FG,
                                    relief="flat", font=("Segoe UI", 11, "bold"), padx=12, pady=6)
        self.open, self.copy, self.cubes = mk("Открыть текст", self.show), mk("Скопировать", self.clip), mk("Кубики в Lemon", self.lemon)
        for b in (self.open, self.copy, self.cubes): b.pack(side="left", expand=True, fill="x", padx=3)
        try:
            from tkinterdnd2 import DND_FILES
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", lambda e: self.start(root.tk.splitlist(e.data)[0]))
        except Exception:
            self.big.config(text="Выбери mp3"); self.small.config(text="нажми сюда")

    def ui(self, f): self.root.after(0, f)
    def say(self, big, small): self.ui(lambda: (self.big.config(text=big), self.small.config(text=small)))
    def show(self): os.startfile(self.text)
    def lemon(self): subprocess.Popen([str(LEMON), str(self.flp)])

    def clip(self):
        self.root.clipboard_clear(); self.root.clipboard_append(self.body)
        self.copy.config(text="Скопировано"); self.root.after(1500, lambda: self.copy.config(text="Скопировать"))

    def pick(self):
        if self.busy: return
        f = filedialog.askopenfilename(title="Песня", filetypes=[("Музыка", "*.mp3 *.wav *.flac *.ogg")])
        if f: self.start(f)

    def start(self, path):
        if self.busy: return
        self.busy = True
        for b in (self.open, self.copy, self.cubes): b.config(state="disabled")
        threading.Thread(target=self.work, args=(pathlib.Path(path),), daemon=True).start()

    def work(self, path):
        t = time.time()
        try:
            home = free(path.stem.strip(" ."))
            out = home / (path.stem + ".txt")
            hits, g, self.body = score.convert(str(path), str(out), path.stem, step=lambda s: self.say(s, f"{path.name}\nНа слабом компьютере это несколько минут"))
            self.text, self.flp, kit = out, None, find_kit()
            if kit and LEMON.exists():
                self.flp = home / (path.stem + ".flp")
                lego.convert(None, self.flp, kit, hits=hits)
            m, s = divmod(int(time.time() - t), 60)
            self.say("Готово", f"Тактов {g.bars}, темп {g.bpm:.1f}. Заняло {m}:{s:02d}\n{home}")
            self.ui(lambda: (self.open.config(state="normal"), self.copy.config(state="normal"), self.cubes.config(state="normal" if self.flp else "disabled")))
        except Exception as e:
            try: home.rmdir()
            except Exception: pass
            err = f"{type(e).__name__}: {e}"[:220]
            self.say("Не вышло", err)
        finally:
            self.busy = False


def main():
    if len(sys.argv) > 3 and sys.argv[1] == "--test":  # проверка сборки без окна
        import tkinterdnd2  # noqa: F401
        log = open(sys.argv[3] + ".log", "w", encoding="utf-8")
        try:
            t = time.time(); score.convert(sys.argv[2], sys.argv[3], "test", step=lambda s: print(f"{time.time() - t:.0f}s {s}", file=log, flush=True))
            print(f"done {time.time() - t:.0f}s", file=log)
        except Exception:
            import traceback; traceback.print_exc(file=log); sys.exit(1)
        return
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception:
        root = tk.Tk()
    app = App(root)
    if len(sys.argv) > 1: root.after(300, lambda: app.start(sys.argv[1]))
    root.mainloop()


if __name__ == "__main__":
    main()
