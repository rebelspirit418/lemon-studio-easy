"""Окно «Лего из песни»: бросил mp3, получил кубики в Lemon Studio."""
import json, os, pathlib, subprocess, sys, threading, tkinter as tk
from tkinter import filedialog, messagebox
import lego

BG, CARD, FG, DIM, ACC = "#17181b", "#22242a", "#f2f2f2", "#9a9da6", "#ffe066"
OUT = pathlib.Path.home() / "Music" / "Lego"
CFG = OUT / "папка сэмплов.txt"
LEMON = pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Lemon Studio Easy" / "lemonstudio.exe"


def kit(ask=None):
    k = json.loads((lego.HERE / "kit.json").read_text(encoding="utf-8"))
    probe = k["parts"]["kick"]["hit"][0]["file"]
    places = [CFG.read_text(encoding="utf-8").strip()] if CFG.exists() else []
    places += [k["root"], str(pathlib.Path.home() / "Desktop" / "samples final")]
    for p in places:
        if (pathlib.Path(p) / probe).exists():
            return dict(k, root=p)
    p = ask() if ask else None
    if p and (pathlib.Path(p) / probe).exists():
        OUT.mkdir(parents=True, exist_ok=True); CFG.write_text(p, encoding="utf-8")
        return dict(k, root=os.path.normpath(p))
    raise ValueError("Не нашёл папку samples final")


class App:
    def __init__(self, root):
        self.root, self.busy = root, False
        root.title("Лего из песни"); root.configure(bg=BG); root.geometry("520x330"); root.resizable(False, False)
        self.card = tk.Frame(root, bg=CARD, highlightbackground=ACC, highlightthickness=2, cursor="hand2")
        self.card.pack(fill="both", expand=True, padx=22, pady=22)
        self.big = tk.Label(self.card, text="Брось сюда mp3", bg=CARD, fg=FG, font=("Segoe UI", 24, "bold"))
        self.big.pack(expand=True, side="top", pady=(60, 0))
        self.small = tk.Label(self.card, text="или нажми, чтобы выбрать", bg=CARD, fg=DIM, font=("Segoe UI", 12), wraplength=440)
        self.small.pack(expand=True, side="top", pady=(0, 60))
        for w in (self.card, self.big, self.small):
            w.bind("<Button-1>", lambda e: self.pick())
        try:
            from tkinterdnd2 import DND_FILES
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", lambda e: self.start(root.tk.splitlist(e.data)[0]))
        except Exception:
            self.big.config(text="Выбери mp3")

    def say(self, big, small=""):
        self.root.after(0, lambda: (self.big.config(text=big), self.small.config(text=small)))

    def pick(self):
        if self.busy: return
        f = filedialog.askopenfilename(title="Песня", filetypes=[("Музыка", "*.mp3 *.wav *.flac *.ogg")])
        if f: self.start(f)

    def start(self, path):
        if self.busy: return
        try:
            k = kit(lambda: messagebox.showinfo("Сэмплы", "Покажи папку samples final") and filedialog.askdirectory())
        except ValueError as e:
            return self.say("Не вышло", str(e))
        self.busy = True
        threading.Thread(target=self.work, args=(path, k), daemon=True).start()

    def work(self, path, k):
        try:
            OUT.mkdir(parents=True, exist_ok=True)
            out = OUT / (pathlib.Path(path).stem + ".flp")
            n = 2
            while out.exists():  # старый проект не затираем: в нём могут быть правки
                out = OUT / f"{pathlib.Path(path).stem} {n}.flp"; n += 1
            r = lego.convert(path, out, k, step=lambda t: self.say(t, pathlib.Path(path).name))
            self.say("Готово", f"{r['bricks']} кубиков, темп {r['bpm']}\n{out}")
            if LEMON.exists(): subprocess.Popen([str(LEMON), str(out)])
        except Exception as e:
            self.say("Не вышло", f"{type(e).__name__}: {e}"[:200])
        finally:
            self.busy = False


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--test":  # проверка сборки без окна
        k = json.loads((lego.HERE / "kit.json").read_text(encoding="utf-8"))
        import tkinterdnd2  # noqa: F401
        pathlib.Path(sys.argv[3]).write_text(json.dumps(lego.convert(sys.argv[2], sys.argv[3] + ".flp", k)))
        return
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception:
        root = tk.Tk()
    app = App(root)
    if len(sys.argv) > 1: root.after(200, lambda: app.start(sys.argv[1]))
    root.mainloop()


if __name__ == "__main__":
    main()
