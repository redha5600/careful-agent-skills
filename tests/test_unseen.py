"""unseen.py on a small window whose colours, buttons and answers are known. Windows only. Nothing appears on the screen."""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "unseen-window" / "scripts" / "unseen.py"
WINDOWS = sys.platform == "win32"
if WINDOWS:
    sys.path.insert(0, str(SCRIPT.parent))
    import unseen as U
try:
    import tkinter  # noqa: F401
except ImportError:
    WINDOWS = False

APP = '''
import sys, tkinter as tk
root = tk.Tk(); root.title("Known answer"); root.geometry("400x300+40+40"); root.configure(bg="#A82820")
says = open(sys.argv[1], "a", encoding="utf-8")
def tell(*what): print(*what, file=says, flush=True)
tk.Label(root, bg="#F2E9D3").place(x=20, y=20, width=360, height=60)
tk.Button(root, text="Press", command=lambda: tell("pressed")).place(x=20, y=100, width=120, height=50)
entry = tk.Entry(root); entry.place(x=160, y=100, width=200, height=50)
entry.bind("<Return>", lambda e: tell("typed", entry.get()))
root.protocol("WM_DELETE_WINDOW", lambda: (tell("closed"), root.destroy()))
root.mainloop()
'''


def dots(path: Path):
    """The size of a PNG that png() wrote, and a way to ask for a pixel."""
    data = path.read_bytes()
    w, h = struct.unpack(">II", data[16:24])
    rows = zlib.decompress(data[data.index(b"IDAT") + 4:data.rindex(b"IEND") - 8])
    return w, h, lambda x, y: tuple(rows[y * (3 * w + 1) + 1 + 3 * x + k] for k in range(3))


@unittest.skipUnless(WINDOWS, "a hidden desktop is a thing of Windows, and this needs tkinter")
class Unseen(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="un_"))
        (self.d / "app.py").write_text(APP, encoding="utf-8")
        self.command = [sys.executable, str(self.d / "app.py"), str(self.d / "said.txt")]

    def said(self):
        return (self.d / "said.txt").read_text(encoding="utf-8").split("\n")[:-1]

    def test_a_picture_of_it(self):
        r = U.run(self.command, shot=str(self.d / "a.png"))
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["seen"], r["exit_code"], [w["title"] for w in r["windows"]]), (0, 0, ["Known answer"]))
        w, h, at = dots(self.d / "a.png")
        k = (w - 2) / 400                                             # on a screen at 150 % a program that knows of it draws larger
        self.assertEqual(at(round(200 * k), h - 20), (0xA8, 0x28, 0x20))
        self.assertEqual(at(round(200 * k), h - round(250 * k)), (0xF2, 0xE9, 0xD3))
        self.assertEqual(self.said(), ["closed"], "it was asked to close, not killed")

    def test_the_hand_and_the_keyboard(self):
        U.run(self.command, shot=str(self.d / "a.png"))
        w, h, _ = dots(self.d / "a.png")
        k = (w - 2) / 400
        place = lambda x, y: [round(x * k), h - round((300 - y) * k)]
        r = U.run(self.command, steps=[{"click": place(80, 125)}, {"click": place(80, 125)}, {"click": place(260, 125)}, {"type": "abc 12 سلام"}, {"key": "enter"}, {"wait": 0.3}])
        self.assertEqual(r["seen"], 0)
        self.assertEqual(self.said()[1:], ["pressed", "pressed", "typed abc 12 سلام", "closed"])

    def test_a_program_that_ends_at_once(self):
        r = U.run([sys.executable, "-c", "raise SystemExit(5)"], shot=str(self.d / "a.png"), seconds=5)
        self.assertEqual((r["ok"], r["exit_code"]), (False, 5))
        self.assertFalse((self.d / "a.png").exists())

    def test_a_program_that_is_not_there(self):
        r = U.run(["no_such_program_here.exe"])
        self.assertIn("cannot start", r["error"])

    def test_from_the_command_line(self):
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), "--list", "--", *self.command], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(json.loads(r.stdout)["windows"][0]["class"], "TkTopLevel")


if __name__ == "__main__":
    unittest.main()
