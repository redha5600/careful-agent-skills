"""What must not leave your computer: looks through a folder, a repository or a document before you publish or send it.

    python check_public.py FOLDER or FILE ...
    ... --words private.txt        words that must not appear, one a line (names, a city, a project); keep this file out of the folder
    ... --json                     the same for a program

STOP   passwords and tokens (named by kind and place, never printed), your account name and the paths of your computer, also inside pictures, PDF, Word
       and PowerPoint, the place where a photo was taken, a real address in the history of Git, keys and settings with secrets
LOOK   who a document says wrote it, notes under the slides, comments and tracked changes, hidden slides, mail addresses and telephone numbers, who
       GitHub will show as a contributor, large files, recordings, what programs left behind, no README or LICENSE

Only Python's own library is needed. Nothing is changed, and nothing is sent anywhere."""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import struct
import subprocess
import sys
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

TOKENS = {
    "GitHub token": rb"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{22,}",
    "Anthropic key": rb"\bsk-ant-[A-Za-z0-9_\-]{20,}",
    "OpenAI key": rb"\bsk-(?!ant-)(?:proj-)?[A-Za-z0-9_\-]{32,}",
    "Google key": rb"\bAIza[0-9A-Za-z_\-]{35}\b",
    "AWS key": rb"\bAKIA[0-9A-Z]{16}\b",
    "Telegram bot token": rb"\b\d{8,10}:AA[0-9A-Za-z_\-]{33}\b",
    "Slack token": rb"\bxox[baprs]-[0-9A-Za-z\-]{10,}",
    "Hugging Face token": rb"\bhf_[A-Za-z0-9]{30,}\b",
    "private key": rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----",
}
TOKENS = {k: re.compile(v) for k, v in TOKENS.items()}
WRITTEN = re.compile(rb"""(?i)["']?\b(pin(?:_?code)?|passcode|password|passwd|secret(?:_?key)?|api_?key|(?:access_?|auth_?)?token)\b["']?\s*[:=]\s*["']([^"'\s]{4,})["']""")
NOTHING = re.compile(rb"(?i)^(none|null|true|false|test.*|example.*|changeme|your.*|x+|\*+|\.+|<.*>|\{.*\}|\$.*|%.*%|.*(?:_|\b)(?:here|password|token|secret|key))$")
MAIL = re.compile(rb"(?<![\w.+-])[A-Za-z0-9][\w.+-]{0,63}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})*\.[A-Za-z]{2,12}\b")
FINE_MAIL = re.compile(r"(?i)no-?reply|example\.(com|org|net)$|@localhost|\.(png|jpe?g|gif|svg|webp|test|invalid|local)$|^git@|@[23]x\.")
PHONE = re.compile(rb"(?<![\w.+-])(?:\+|00)\d{1,3}[ -]?\d{2,4}[ -]?\d{3}[ -]?\d{3,4}(?![\w.-])")
HOME = re.compile(rb"(?i)(?:[A-Z]:(?:\\\\|\\|/|%5C|%2F)Users(?:\\\\|\\|/|%5C|%2F)|/Users/|/home/)([^\\/\"'\s<>|*?%)\]}`,;:]+)")
ANYONE = {"public", "default", "you", "user", "username", "name", "me", "runner", "runneradmin", "root", "<user>", "$user", "alice", "bob", "shared"}
KEYS = {".pfx", ".p12", ".key", ".pem", ".keystore", ".jks", ".kdbx", ".ppk"}
KEY_NAMES = {".env", "id_rsa", "id_ed25519", "credentials.json", "token.json", ".netrc", ".pypirc", ".npmrc", "secrets.json", "client_secret.json"}
HEAVY = {".exe", ".dll", ".pyd", ".so", ".msi", ".lnk", ".zip", ".7z", ".rar", ".wav", ".mp3", ".m4a", ".ogg", ".flac", ".mp4", ".mkv", ".mov", ".avi", ".sqlite", ".db", ".log", ".bak", ".tmp"}
LEFT = {"__pycache__", "node_modules", ".venv", "venv", ".idea", ".vscode", ".pytest_cache", ".ipynb_checkpoints", "desktop.ini", "thumbs.db", ".ds_store"}


def alone(name: str) -> re.Pattern:
    """An account name as a word of its own, in bytes: «dev» is not in «device». As Windows writes it too, two bytes a letter."""
    n8, n16 = re.escape(name.encode("utf-8")), re.escape(name.encode("utf-16-le"))
    return re.compile(rb"(?<![a-z0-9])%b(?![a-z0-9])|(?<![a-z0-9]\x00)%b(?![a-z0-9]\x00)" % (n8, n16))


class Report:
    def __init__(self, words: list[str]):
        self.rows: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.words = [(w, w.encode("utf-8").lower(), w.encode("utf-16-le").lower()) for w in words]
        me = {getpass.getuser(), Path.home().name}
        self.me = [w.lower() for w in me if len(w) >= 3 and w.lower() not in ANYONE | {"admin", "administrator"}]

    def names(self, low: bytes) -> dict[tuple[str, str], int]:
        """{(level, what): its first place} of the account name in small letters. One of letters alone may be an ordinary word, and is certain only
        in a path; one with a digit or a sign in it is nobody else's."""
        out: dict[tuple[str, str], int] = {}
        for name in self.me:
            for m in alone(name).finditer(low):
                path = re.search(rb"(?:users|home)(?:\\\\|\\|/|%5c|%2f)$", low[max(0, m.start() - 24):m.start()].replace(b"\0", b""))
                out.setdefault(("stop", "your account name «%s». Write paths relative, or with ~" % name) if path or not name.isalpha() else ("look", "«%s», which is also your account name" % name), m.start())
        return out

    def add(self, level: str, what: str, where: str) -> None:
        if where not in self.rows[level, what]:
            self.rows[level, what].append(where)


# ------------------------------------------------------------------ any bytes
def look(data: bytes, where: str, r: Report, test: bool = False, text: bool = True) -> None:
    """One file, or one part of a document."""
    low = data.lower()

    def at(i: int) -> str:
        return "%s:%d" % (where, data.count(b"\n", 0, i) + 1) if text else where
    for name, rx in TOKENS.items():
        m = rx.search(data)
        if m:
            r.add("stop", "%s. Delete it here and revoke it where it was made: whoever has seen it can use it" % name, at(m.start()))
    for m in WRITTEN.finditer(data):
        value = m.group(2)
        if NOTHING.match(value) or value.count(b"(") or value.count(b"."):
            continue
        real = not test and (re.search(rb"\d", value) and len(value) >= 8 or value.isdigit() and m.group(1).lower().startswith((b"pin", b"passcode")))
        r.add("stop" if real else "look", "«%s» is written with its value. Read it from a file that is not published" % m.group(1).decode().lower(), at(m.start()))
    for (level, what), i in r.names(low).items():
        r.add(level, what, at(i))
    for m in HOME.finditer(data):
        who = m.group(1).decode("utf-8", "replace")
        if who.lower() not in ANYONE | set(r.me) and len(who) > 1:
            r.add("look", "a path of one computer (…/%s/…)" % who, at(m.start()))
            break
    for word, w8, w16 in r.words:
        i = low.find(w8)
        i = low.find(w16) if i < 0 else i
        if i >= 0:
            r.add("stop", "«%s», from your own list" % word, at(i))
    mails = {}
    for m in MAIL.finditer(data):
        mails.setdefault(m.group().decode("ascii"), m.start())
    for mail, i in [q for q in mails.items() if not FINE_MAIL.search(q[0])][:3]:
        r.add("look", "a mail address: %s" % mail, at(i))
    m = PHONE.search(data) if text else None
    if m:
        r.add("look", "a telephone number", at(m.start()))


# ------------------------------------------------------------------ pictures
def exif(data: bytes) -> dict[int, object]:
    """{number of the tag: value} of what a camera wrote into a picture: 0x010F maker, 0x0110 model, 0x9003 time, 0xA431 serial number, 0x8825 → "gps"."""
    i = data.find(b"Exif\0\0")
    t = data[i + 6:] if i >= 0 else data[data.find(b"eXIf") + 4:] if data[:4] == b"\x89PNG" and b"eXIf" in data else b""
    if t[:2] not in (b"II", b"MM"):
        return {}
    e, out = "<" if t[:2] == b"II" else ">", {}

    def table(at: int, gps: bool = False) -> None:
        for n in range(struct.unpack_from(e + "H", t, at)[0]):
            tag, kind, count, value = struct.unpack_from(e + "HHII", t, at + 2 + 12 * n)
            if tag == 0x8825 and not gps:
                table(value, True)
            elif tag == 0x8769:
                table(value)
            elif gps:
                if tag in (2, 4):                                     # degrees, minutes, seconds
                    d = [struct.unpack_from(e + "II", t, value + 8 * k) for k in range(3)]
                    out.setdefault("gps", []).append(sum(a / max(1, b) / 60 ** k for k, (a, b) in enumerate(d)))
            elif kind == 2:
                out[tag] = (t[value:value + count] if count > 4 else t[at + 10 + 12 * n:at + 10 + 12 * n + count]).rstrip(b"\0 ").decode("latin-1")
    try:
        table(struct.unpack_from(e + "I", t, 4)[0])
    except struct.error:
        pass
    return out


def look_at_picture(data: bytes, where: str, r: Report) -> None:
    x = exif(data)
    if len(x.get("gps", ())) == 2 and any(x["gps"]):
        r.add("stop", "the place where the photo was taken (GPS). Save it again without EXIF", where)
    if x.get(0xA431):
        r.add("look", "the serial number of the camera", where)
    if x.get(0x9003) or x.get(0x0110):
        r.add("look", "the camera and the moment of the photo", where)


# ------------------------------------------------------------------ documents
OUTSIDE = re.compile(rb'Target="((?:file:|[A-Za-z]:[\\/]|\\\\)[^"]*)"')


def look_at_office(p: Path, where: str, r: Report) -> None:
    """Word, PowerPoint and Excel are archives: their parts, their properties, and what is not seen at first."""
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        for n in names:
            data = z.read(n)
            inside = "%s → %s" % (where, n)
            if n.endswith((".xml", ".rels", ".txt", ".json")):
                look(data, inside, r, text=False)
                for t in OUTSIDE.findall(data):
                    r.add("stop", "a link to a file on your computer", inside)
            elif n.lower().endswith((".jpg", ".jpeg", ".png")):
                look_at_picture(data, inside, r)
        core = z.read("docProps/core.xml").decode("utf-8", "replace") if "docProps/core.xml" in names else ""
        app = z.read("docProps/app.xml").decode("utf-8", "replace") if "docProps/app.xml" in names else ""
        who = dict.fromkeys(x.strip() for x in re.findall(r"<(?:dc:creator|cp:lastModifiedBy)>([^<]+)<", core) + re.findall(r"<(?:Company|Manager)>([^<]+)<", app) if x.strip())
        if who:
            r.add("look", "the document says who made it: %s" % ", ".join(w + (" (not you: the library python-pptx writes this)" if w == "Steve Canny" else "") for w in who), where)
        title = re.search(r"<dc:title>([^<]*)<", core)
        if not title or not title.group(1).strip() or re.match(r"(?i)(pptxgenjs|powerpoint presentation|document\d*$|untitled)", title.group(1)):
            r.add("look", "no title in its properties: search engines and archives show this field", where)
        notes = 0
        for n in names:
            if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n):
                said = re.findall(r'type="body".*?</p:sp>', z.read(n).decode("utf-8", "replace"), re.S)
                notes += bool("".join(re.findall(r"<a:t>([^<]*)<", "".join(said))).strip())
        if notes:
            r.add("look", "notes under %d slides. Read them, or remove them" % notes, where)
        hidden = sum(b'show="0"' in z.read(n)[:2000] for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
        if hidden:
            r.add("look", "%d hidden slides" % hidden, where)
        if any(re.search(r"(^|/)comments?(/|\d*\.xml|Authors)", n) for n in names):
            r.add("look", "comments, with the names of those who wrote them", where)
        body = z.read("word/document.xml") if "word/document.xml" in names else b""
        if re.search(rb"<w:(ins|del) ", body):
            r.add("look", "tracked changes: what was deleted can still be read", where)
        if re.search(rb"<w:vanish/>", body):
            r.add("look", "hidden text", where)


def look_at_pdf(data: bytes, where: str, r: Report) -> None:
    parts, bare, at = [], [], 0
    for m in re.finditer(rb"stream\r?\n", data):                      # most of a PDF is compressed: opened, and what is text in it is read
        end = data.find(b"endstream", m.end())
        if m.start() < at or end < 0:
            continue
        bare.append(data[at:m.end()])
        at = end
        if end - m.end() < 3_000_000:
            try:
                part = zlib.decompressobj().decompress(data[m.end():end], 4_000_000)
            except zlib.error:
                part = data[m.end():end]
            if sum(c in b"\t\r\n" or 32 <= c < 127 for c in part[:4000]) > 0.9 * len(part[:4000]) and not re.search(rb"\bTf\b|\bBT\b|begincmap", part[:3000]):
                parts.append(part)                                    # not a font, a picture, or the drawing of a page
    parts.insert(0, b"".join(bare) + data[at:])
    for part in parts:
        look(part, where, r, text=False)
        if re.search(rb"/Launch\b|file:///", part):
            r.add("stop", "a link to a file on your computer", where)

    def says(key: bytes) -> str:
        for part in parts:
            m = re.search(rb"/" + key + rb"\s*(?:\(((?:\\.|[^\\)])*)\)|<([0-9A-Fa-f\s]+)>)", part)
            if m:
                raw = re.sub(rb"\\([()\\])", rb"\1", m.group(1)) if m.group(1) is not None else bytes.fromhex(re.sub(rb"\s", b"", m.group(2)).decode() + "0" * (len(re.sub(rb"\s", b"", m.group(2))) % 2))
                return raw.decode("utf-16-be" if raw[:2] == b"\xfe\xff" else "latin-1", "replace").lstrip("\ufeff").strip()
        return ""
    if says(b"Author"):
        r.add("look", "the document says who made it: %s" % says(b"Author"), where)
    if not says(b"Title") or says(b"Title").lower() in ("untitled", "nullobject"):
        r.add("look", "no title in its properties: search engines and archives show this field", where)
    if re.search(rb"/Subtype\s*/(?:Text|Popup|FreeText)\b", data):
        r.add("look", "comments", where)
    if b"/EmbeddedFile" in data:
        r.add("look", "files inside the file", where)


# ------------------------------------------------------------------ a folder
def files_of(folder: Path) -> list[Path]:
    """What would go out: Git's own list if it is a repository (its .gitignore respected), else everything."""
    if (folder / ".git").exists():
        g = subprocess.run(["git", "-C", str(folder), "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard"], capture_output=True)
        if g.returncode == 0:
            return [folder / x for x in g.stdout.decode("utf-8", "replace").splitlines() if x and (folder / x).is_file()]
    return [Path(d) / n for d, dirs, names in os.walk(folder) for n in names if ".git" not in Path(d).relative_to(folder).parts]


def look_at_file(p: Path, where: str, r: Report) -> None:
    low, end = p.name.lower(), p.suffix.lower()
    if low in KEY_NAMES or end in KEYS or low.startswith(".env."):
        r.add("stop", "a file for keys and secrets", where)
    elif end in HEAVY:
        r.add("look", "a program, recording, archive or left-over: does it belong here?", where)
    size = p.stat().st_size
    if size > 100_000_000:
        r.add("stop", "over 100 MB: GitHub refuses it", where)
    elif size > 10_000_000:
        r.add("look", "a large file (%d MB)" % (size / 1e6), where)
    if size > 60_000_000:
        return
    data = p.read_bytes()
    if end in (".docx", ".pptx", ".xlsx", ".dotx", ".potx"):
        try:
            return look_at_office(p, where, r)
        except (zipfile.BadZipFile, KeyError):
            r.add("look", "cannot be opened as a document", where)
    if end == ".pdf":
        return look_at_pdf(data, where, r)
    if end in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".heic"):
        look_at_picture(data, where, r)
    test = bool(re.search(r"(^|/)(tests?|examples?)/|(^|/)test_|_test\.", where))
    look(data, where, r, test, text=b"\0" not in data[:4000])


def look_at_history(folder: Path, r: Report) -> None:
    """GitHub shows all of it: every version of every file, and the name and address in every commit."""
    git = lambda *a: subprocess.run(["git", "-C", str(folder), *a], capture_output=True).stdout
    people = {tuple(x.split("\t")) for x in git("log", "--all", "--format=%an\t%ae%n%cn\t%ce").decode("utf-8", "replace").splitlines() if x}
    for name, mail in sorted(people):
        if not FINE_MAIL.search(mail):
            r.add("stop", "a real address in the history of Git: %s. Use the noreply address that GitHub gives you" % mail, "git log")
    if len({n for n, _ in people}) > 1:
        r.add("look", "more than one name in the history: %s" % ", ".join(sorted({n for n, _ in people})), "git log")
    said = git("log", "--all", "--format=%B").decode("utf-8", "replace")
    for who in dict.fromkeys(re.findall(r"(?im)^co-authored-by:\s*(.+)$", said)):
        r.add("look", "GitHub will show a second contributor: %s" % who, "git log")
    old = git("log", "--all", "-p", "--no-color", "--no-ext-diff", "--no-textconv", "--format=commit %h")
    for name, rx in TOKENS.items():
        m = rx.search(old)
        if m:
            j = old.rfind(b"commit ", 0, m.start())
            r.add("stop", "%s in the history. To delete it from the file is not enough" % name, "commit " + old[j + 7:j + 14].decode())
    low = old.lower()
    found = [("stop", w, low.find(w8)) for w, w8, _ in r.words] + [(*k, i) for k, i in r.names(low).items()]
    for level, what, i in found:
        if i >= 0:
            j = old.rfind(b"commit ", 0, i)
            r.add(level, "%s in the history" % what.split(". ")[0], "commit " + old[j + 7:j + 14].decode("ascii", "replace"))


def check(paths: list[Path], words: list[str]) -> Report:
    r = Report(words)
    for p in paths:
        p = p.resolve()
        if p.is_file():
            look_at_file(p, p.name, r)
            continue
        made = defaultdict(int)
        for f in files_of(p):
            rel = f.relative_to(p).as_posix()
            left = next((x for x in rel.lower().split("/") if x in LEFT), None)
            if left:
                made[left] += 1
                if f.stat().st_size < 2_000_000 and any(n.encode() in f.read_bytes().lower() for n in r.me):
                    r.add("stop", "«%s» holds the paths of your computer, with your account name. Put it in .gitignore" % left, p.name)
                continue
            look_at_file(f, rel, r)
        for name, n in made.items():
            r.add("look", "left behind by a program: put it in .gitignore", "%s (%d)" % (name, n))
        if not list(p.glob("README*")):
            r.add("look", "no README", p.name)
        if not list(p.glob("LICEN[CS]E*")):
            r.add("look", "no LICENSE: nobody may use it, whatever you meant", p.name)
        if (p / ".git").exists():
            look_at_history(p, r)
    return r


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("paths", nargs="+", type=Path)
    a.add_argument("--words", type=Path, metavar="FILE")
    a.add_argument("--json", action="store_true")
    o = a.parse_args()
    gone = [str(p) for p in o.paths if not p.exists()]
    if gone:
        print("Not found: " + ", ".join(gone), file=sys.stderr)
        return 2
    lines = o.words.read_text(encoding="utf-8-sig").splitlines() if o.words else []
    r = check(o.paths, [w for w in (x.split("#", 1)[0].strip() for x in lines) if len(w) >= 3])
    stop = [(what, where) for (level, what), where in r.rows.items() if level == "stop"]
    more = [(what, where) for (level, what), where in r.rows.items() if level == "look"]
    if o.json:
        print(json.dumps({"stop": [{"what": a, "where": b} for a, b in stop], "look": [{"what": a, "where": b} for a, b in more]}, ensure_ascii=False))
        return 1 if stop else 0
    for title, rows in (("STOP: this must not go out", stop), ("LOOK: is this meant to be public?", more)):
        if rows:
            print(title)
            for what, where in rows:
                print("  %s %s\n      %s" % ("✗" if rows is stop else "!", what, ", ".join(where[:4]) + (" and %d more" % (len(where) - 4) if len(where) > 4 else "")))
            print()
    print("%d to stop for, %d to look at" % (len(stop), len(more)) if stop or more else "Nothing found that should not go out.")
    return 1 if stop else 0


if __name__ == "__main__":
    sys.exit(main())
