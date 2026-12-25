"""Окно «Лего из песни»: бросил mp3, получил табы всех партий на экране (и кубики барабанов, если есть сэмплы)."""
import json, os, pathlib, subprocess, sys, threading, time, tkinter as tk
from tkinter import filedialog, messagebox
import lego, score, view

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
        self.root, self.busy, self.home, self.flp, self.d = root, False, None, None, None
        root.title("Лего из песни"); root.configure(bg=BG); root.geometry("1180x760"); root.minsize(820, 480)
        bar = tk.Frame(root, bg=CARD); bar.pack(fill="x")
        mk = lambda t, f: tk.Button(bar, text=t, command=f, bg=ACC, fg="#17181b", disabledforeground="#8a8264", activebackground=FG, relief="flat", font=("Segoe UI", 10, "bold"), padx=12, pady=5)
        self.new = mk("Новая песня", self.pick); self.new.pack(side="left", padx=(10, 4), pady=8)
        self.after = [mk("Скачать TXT", self.save), mk("Скопировать для ИИ", self.clip), mk("Папка", lambda: os.startfile(self.home)), mk("Кубики в Lemon", self.lemon)]
        for b in self.after: b.pack(side="left", padx=4, pady=8); b.config(state="disabled")
        self.card = tk.Frame(root, bg=BG, cursor="hand2"); self.card.pack(fill="both", expand=True)
        self.big = tk.Label(self.card, text="Брось сюда mp3", bg=BG, fg=FG, font=("Segoe UI", 28, "bold"), wraplength=760); self.big.pack(side="top", expand=True, anchor="s")
        self.small = tk.Label(self.card, text="или нажми, чтобы выбрать. Готовую песню можно открыть файлом .lego", bg=BG, fg=DIM, font=("Segoe UI", 12), wraplength=760); self.small.pack(side="top", expand=True, anchor="n", pady=10)
        for w in (self.card, self.big, self.small): w.bind("<Button-1>", lambda e: self.pick())
        self.tabs = view.Tabs(root)
        try:
            from tkinterdnd2 import DND_FILES
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", lambda e: self.start(root.tk.splitlist(e.data)[0]))
        except Exception:
            self.big.config(text="Нажми и выбери mp3")

    def ui(self, f): self.root.after(0, f)
    def say(self, big, small): self.ui(lambda: (self.big.config(text=big), self.small.config(text=small)))
    def lemon(self): subprocess.Popen([str(LEMON), str(self.flp)])

    def flash(self, b, t):
        old = b.cget("text"); b.config(text=t); self.root.after(1400, lambda: b.config(text=old))

    def clip(self):
        self.root.clipboard_clear(); self.root.clipboard_append(score.text(self.d)); self.flash(self.after[1], "Скопировано")

    def save(self):
        f = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=self.d["title"] + ".txt", filetypes=[("Текст", "*.txt")])
        if f:
            with open(f, "w", encoding="utf-8-sig") as o: o.write(score.text(self.d))
            self.flash(self.after[0], "Сохранено")

    def pick(self):
        if self.busy: return
        f = filedialog.askopenfilename(title="Песня", filetypes=[("Песня или готовые табы", "*.mp3 *.wav *.flac *.ogg *.lego")])
        if f: self.start(f)

    def start(self, path):
        if self.busy: return
        path = pathlib.Path(path)
        if path.suffix.lower() == ".lego":
            try: d = json.loads(path.read_text(encoding="utf-8"))
            except Exception as e: return messagebox.showerror("Не вышло", f"Файл не читается: {e}")
            flp = path.with_suffix(".flp"); return self.show(d, path.parent, flp if flp.exists() and LEMON.exists() else None)
        self.busy = True; self.new.config(state="disabled")
        for b in self.after: b.config(state="disabled")
        self.tabs.pack_forget(); self.card.pack(fill="both", expand=True)
        threading.Thread(target=self.work, args=(path,), daemon=True).start()

    def show(self, d, home, flp):
        self.d, self.home, self.flp = d, home, flp
        self.root.title(f"{d['title']} - Лего из песни")
        self.card.pack_forget(); self.tabs.pack(fill="both", expand=True); self.root.update_idletasks(); self.tabs.load(d)
        for b in self.after: b.config(state="normal")
        if not flp: self.after[3].config(state="disabled")

    def work(self, path):
        home = None
        try:
            home = free(path.stem.strip(" ."))
            hits, d = score.convert(str(path), str(home / (path.stem + ".txt")), path.stem, step=lambda s: self.say(s, f"{path.name}. На слабом компьютере это несколько минут"))
            flp, kit = None, find_kit()
            if kit and LEMON.exists():
                try: lego.convert(None, home / (path.stem + ".flp"), kit, hits=hits); flp = home / (path.stem + ".flp")
                except ValueError: pass  # барабанов нет, табы всё равно показываем
            self.ui(lambda: self.show(d, home, flp))
        except Exception as e:
            err = f"{type(e).__name__}: {e}"[:300]
            try: home.rmdir()
            except Exception: pass
            self.say("Не вышло", err + "\nНажми, чтобы выбрать другой файл")
        finally:
            self.busy = False; self.ui(lambda: self.new.config(state="normal"))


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
