"""check_public.py on files with a leak put in by hand, and on the same files without it."""
import io
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "before-public" / "scripts"))
import check_public as C  # noqa: E402

FAKE = "ghp_" + "a1B2" * 9                                            # the form of a token, put together here so that no scanner takes this file for a leak


def folder(files: dict) -> Path:
    root = Path(tempfile.mkdtemp(prefix="cp_"))
    for name, data in {"README.md": "Read me", "LICENSE": "MIT", **files}.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return root


def office(**parts) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for name, text in {"docProps/core.xml": "<dc:title>A talk</dc:title>", **{k.replace("__", "/") + ".xml": v for k, v in parts.items()}}.items():
            z.writestr(name, text)
    return b.getvalue()


def photo(gps: bool) -> bytes:
    """The smallest JPEG head with an EXIF table: a camera model, and a place."""
    place = b"".join(struct.pack("<II", v, 1) for v in (33, 18, 0, 44, 21, 0))
    tables = struct.pack("<2sHI", b"II", 42, 8) + struct.pack("<H", 1 + gps) + struct.pack("<HHI4s", 0x0110, 2, 4, b"Cam\0")
    if gps:
        at = len(tables) + 12 + 4
        tables += struct.pack("<HHII", 0x8825, 4, 1, at) + b"\0" * 4 + struct.pack("<H", 2) + struct.pack("<HHII", 2, 5, 3, at + 2 + 24 + 4) + struct.pack("<HHII", 4, 5, 3, at + 2 + 24 + 4 + 24) + b"\0" * 4 + place
    else:
        tables += b"\0" * 4
    return b"\xff\xd8\xff\xe1" + struct.pack(">H", len(tables) + 8) + b"Exif\0\0" + tables + b"\xff\xd9"


class Check(unittest.TestCase):
    def of(self, files, words=(), me="zaynab_pc"):
        r = C.Report(list(words))
        r.me = [me]
        real, C.Report = C.Report, lambda w: r
        try:
            C.check([folder(files) if isinstance(files, dict) else files], [])
        finally:
            C.Report = real
        return {level: sorted(what for (lv, what) in r.rows if lv == level) for level in ("stop", "look")}

    def one(self, files, level, begins, **more):
        got = self.of(files, **more)
        self.assertTrue(any(begins in x for x in got[level]), got)

    def test_nothing_to_find(self):
        self.assertEqual(self.of({"a.py": "import os\nTOKEN = os.environ['TOKEN']\npassword = 'your-password'\n# write to me@example.com\n", "p.jpg": photo(False)[:2] + b"\xff\xd9"}), {"stop": [], "look": []})

    def test_secrets(self):
        self.one({"a.py": "t = '%s'" % FAKE}, "stop", "GitHub token")
        self.one({"a.json": '{"pin_code": "4821"}'}, "stop", "«pin_code»")
        self.one({"a.py": "api_key = 'k3jd82nx91ab'"}, "stop", "«api_key»")
        self.one({".env": "X=1"}, "stop", "a file for keys")

    def test_a_secret_is_never_printed(self):
        r = C.check([folder({"a.py": "t = '%s'" % FAKE})], [])
        self.assertNotIn(FAKE, str(dict(r.rows)))

    def test_the_account_name(self):
        self.one({"a.md": "see C:\\Users\\Zaynab_PC\\x"}, "stop", "your account name")
        self.one({"a.bin": b"\0\1" + "zaynab_pc".encode("utf-16-le")}, "stop", "your account name")
        self.one({"a.md": "see /home/omar/x"}, "look", "a path of one computer")

    def test_an_account_name_that_is_a_word(self):
        self.assertEqual(self.of({"a.md": "A standard device, in development"}, me="dev"), {"stop": [], "look": []})
        self.one({"a.md": "see C:\\Users\\Dev\\x"}, "stop", "your account name", me="dev")
        self.one({"a.bin": b"\0\1" + "C:\\Users\\dev\\x".encode("utf-16-le")}, "stop", "your account name", me="dev")
        got = self.of({"a.md": "push it to dev"}, me="dev")
        self.assertEqual(got, {"stop": [], "look": ["«dev», which is also your account name"]})
        self.one({"a.md": "thanks to zaynab7"}, "stop", "your account name", me="zaynab7")

    def test_words_of_ones_own(self):
        self.one({"a.md": "Written in Basra"}, "stop", "«basra»", words=["basra"])

    def test_powerpoint(self):
        deck = office(ppt__slides__slide1='<p:sld show="0"><p:cNvPr descr="C:\\Users\\zaynab_pc\\fig.png"/></p:sld>',
                      ppt__notesSlides__notesSlide1='<p:sp><p:ph type="body"/><a:t>Do not say this</a:t></p:sp>')
        got = self.of({"talk.pptx": deck})
        self.assertTrue(got["stop"][0].startswith("your account name"))
        self.assertEqual([x.split(".")[0] for x in got["look"]], ["1 hidden slides", "notes under 1 slides"])

    def test_word(self):
        doc = office(docProps__app="<Company>Home</Company>", word__document='<w:ins w:id="1"/><w:vanish/>', word__comments="<w:comment/>")
        self.assertEqual(self.of({"a.docx": doc})["look"], ["comments, with the names of those who wrote them", "hidden text", "the document says who made it: Home", "tracked changes: what was deleted can still be read"])

    def test_a_photo(self):
        self.one({"a.jpg": photo(True)}, "stop", "the place where the photo was taken")
        self.assertEqual(self.of({"a.jpg": photo(False)})["stop"], [])

    def test_pdf(self):
        inside = zlib.compress(b"<< /F (C:\\Users\\zaynab_pc\\a.png) >>")
        pdf = b"%PDF-1.5\n1 0 obj << /Author (Z. Ali) /Title (T) >>\n2 0 obj << /Length 9 >> stream\n" + inside + b"\nendstream\n"
        got = self.of({"a.pdf": pdf})
        self.assertTrue(got["stop"][0].startswith("your account name"))
        self.assertEqual(got["look"], ["the document says who made it: Z. Ali"])

    def test_the_history_of_git(self):
        root = folder({"a.txt": "one"})
        git = lambda *a: subprocess.run(["git", "-C", str(root), "-c", "user.name=Zaynab", "-c", "user.email=zaynab@mail.org", *a], capture_output=True, check=True)
        git("init", "-q")
        (root / "b.txt").write_text(FAKE, encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "One\n\nCo-authored-by: Somebody <s@else.org>")
        (root / "b.txt").unlink()
        git("add", "-A")
        git("commit", "-qm", "Two")
        got = self.of(root)
        self.assertEqual([x.split(".")[0].split(":")[0] for x in got["stop"]], ["GitHub token in the history", "a real address in the history of Git"])
        self.assertEqual(got["look"], ["GitHub will show a second contributor: Somebody <s@else.org>"])


if __name__ == "__main__":
    unittest.main()
