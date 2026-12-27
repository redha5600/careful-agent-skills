"""What goes wrong with Arabic in a file, found before a person opens it.

    python check_arabic.py FILE or FOLDER ...        .html .svg .md .pptx .docx .py .cmd .bat .ps1 .vbs .csv .txt .json .zip
    ... --json                                       the same for a program

For text it works out what the eye will see (bidi.py) and compares it with what was written: «0.662 MeV» that is drawn as «MeV 0.662», «-5» as «5-»,
«--check» as «check--». For files it looks at how they are saved. Only Python's own library is needed. Nothing is changed.

A page that is built by JavaScript holds no text to look at: save it from the browser first, and check that."""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import warnings
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bidi import order, seen  # noqa: E402

ARABIC = re.compile("[\u0620-\u064a\u066e-\u06d3\u06fa-\u06ff]")
LETTER = re.compile(r"[^\W\d_]")
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "site-packages", "vendor", "dist"}
RLI, LRI, FSI, PDI = "\u2067", "\u2066", "\u2068", "\u2069"
ANY_ARABIC = "\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufefc"
UNIT = re.compile(r"(?<![A-Za-z0-9_.,/])([-+\u2212]?\d[\d.,\u066b]*)([ \u00a0\u202f]?)((?:[kMGTcmn\u00b5\u03bcpf]?(?:eV|Hz|Bq|Gy|Sv|Pa|bar|rad|mol|Wh|[VAWJNFTCKLsmg]|B|b)|\u00c5|\u00b0[CF]|\u03a9|k\u03a9|M\u03a9|barn|cps|rpm|dpi|px|pt|fps|dB|min|kg|km|cm|mm|nm)"
                  r"(?:[\u00b2\u00b3]|\^-?\d|/[a-z]{1,3}\u00b2?)?)(?![\w\u00b0])")
SIGN = re.compile(r"(?:(?<=[\s(\u2066-\u2069])|^)([-+\u2212\u00b1])(\d[\d.,]*)")
SWITCH = re.compile(r"(?:(?<=[\s(`\u2066-\u2069])|^)(--?[A-Za-z][\w-]*)|(?<![\w])([A-Z]\+\+|[CF]#)")
POINT = re.compile(r"\(\s*([-+\u2212]?\d[\d.]*)(?:\s*,\s*[-+\u2212]?[\w.]+)*\s*,\s*([-+\u2212]?\d[\d.]*)\s*\)")      # (2, -1, 3)
CHUNK = re.compile("[^%s\n\t|]+" % ANY_ARABIC)
OPERATOR = re.compile(r"[=<>\u2264\u2265\u2248\u221d\u2192\u00d7/^\u2212\u221a\u222b\u2211\u00b1]")

FIX = {
    "unit": "A number and its Latin unit change places. HTML: <bdi dir=\"ltr\">0.662 MeV</bdi>. On GitHub: <span dir=\"ltr\">, for it takes <bdi> out. Elsewhere: put U+2066 before it and U+2069 after it, or write the unit in Arabic.",
    "point": "The numbers of a point stand in the opposite order: (0, 4, -2) is seen as (2-, 4, 0), and a reader takes it for another point. Isolate the whole of it, brackets too: <bdi dir=\"ltr\">(0, 4, -2)</bdi>.",
    "sign": "The sign ends up on the wrong side of its number. Isolate the number with its sign (<bdi dir=\"ltr\">, or U+2066 … U+2069).",
    "switch": "The leading dashes (or the ending ++ and #) jump to the other side of the word. Isolate it: <bdi dir=\"ltr\">, or CSS code{direction:ltr;unicode-bidi:isolate}.",
    "formula": "The formula is drawn in another order than it was written. Isolate it. In PowerPoint isolates do not help: say it in words, and put the formula in a box of its own from the left.",
    "dir": "Arabic text that is laid out from the left: its full stop and its brackets stand at the wrong end, and mixed lines change order. HTML: dir=\"rtl\". PowerPoint: rtl=\"1\" in a:pPr. Word: w:bidi in w:pPr. SVG: direction=\"rtl\".",
    "start": "GitHub takes the direction of a paragraph from its first letter, and these Arabic ones begin with a Latin one, so they are laid out from the left. Begin with an Arabic word, or wrap the text in <div dir=\"rtl\">.",
    "svg": "This drawing takes the direction of the Arabic page around it, so text-anchor start and end change sides and the labels leave their places. Put direction=\"ltr\" on <svg>.",
    "katex": "The parts of a KaTeX formula change places in an Arabic paragraph: r ≤ a comes out as a ≥ r, or as «a r ≤» if it was only given direction:ltr. Both are needed: .katex{direction:ltr;unicode-bidi:isolate}.",
    "run": "Word orders spaces, marks and numbers by the flag of each run, and picks the Arabic font by it: these Arabic runs have no w:rtl.",
    "cmd": "cmd.exe reads a batch file in an old code page: letters beyond English break its lines, sometimes the ones after them. Keep .cmd in English letters, and let it call a .ps1 that speaks Arabic.",
    "bom": "Without the mark of UTF-8 at its beginning (BOM) this program reads the file in the old code page, and every Arabic word comes out broken. Save it as UTF-8 with BOM.",
    "vbs": "Windows Script Host does not read UTF-8. Save it as UTF-16, or build the Arabic text from ChrW() numbers.",
    "encoding": "Text is opened without encoding=\"utf-8\". On Windows that means the old code page (until Python 3.15): it fails, or writes something no one can read.",
    "console": "Arabic is printed, and nothing sets the encoding: on Windows it stops with UnicodeEncodeError as soon as the output is read by another program. Add sys.stdout.reconfigure(encoding=\"utf-8\") at the start.",
    "figure": "matplotlib joins Arabic letters by itself only from 3.11 on. Before it: arabic_reshaper and python-bidi. With 3.11 these two must be left out, or the word comes out backwards. Look at the picture.",
    "names": "The archive does not say that its names are UTF-8, so Arabic names come out broken on another computer. Make it with Python's zipfile, or with -mcu=on in 7-Zip.",
    "broken": "Letters are lost (\ufffd) or were read once in the wrong code page (Ø§Ù„). Go back to the source: what became \ufffd cannot be brought back.",
    "shapes": "Arabic is kept as drawn shapes (U+FB50 to U+FEFC), usually copied out of a PDF. It cannot be searched, and is often backwards. unicodedata.normalize(\"NFKC\", text), then read it.",
    "codepage": "The file is saved in the old Arabic code page (Windows-1256), not in UTF-8. Read it with encoding=\"cp1256\" and save it again.",
}
SURE = {"unit", "point", "sign", "switch", "formula", "dir", "svg", "katex", "cmd", "bom", "vbs", "names", "broken", "codepage"}


class Found:
    """What was found in one file: {kind: [(where, what is written, what is seen)]}."""

    def __init__(self):
        self.all: dict[str, list[tuple]] = defaultdict(list)

    def add(self, kind: str, where: str, text: str = "", as_seen: str = "") -> None:
        clean = lambda s: re.sub("[\u202a-\u202e\u2066-\u2069]", "", " ".join(s.split())).replace("\ufffc", "▢")
        self.all[kind].append((where, clean(text)[:90], clean(as_seen)[:90]))


# ------------------------------------------------------------------ what the eye sees
def mostly_arabic(text: str) -> bool:
    a = len(ARABIC.findall(text))
    return a >= 6 and a > 0.66 * len(LETTER.findall(text))            # less than that is a line in two languages, and may go either way


def look_at_line(text: str, rtl: bool, found: Found, where: str, powerpoint: bool = False) -> None:
    """One paragraph: does each number with its unit, each sign, switch and formula stand as it was written?"""
    if not rtl or not ARABIC.search(text):
        return
    units, points, signs, switches = (list(rx.finditer(text)) for rx in (UNIT, POINT, SIGN, SWITCH))
    formulas = [q for q in (formula(text, *m.span(), powerpoint) for m in CHUNK.finditer(text)) if q]
    if not (units or points or signs or switches or formulas):
        return
    place = {i: n for n, i in enumerate(order(text, True))}
    told: list[tuple[int, int]] = []

    def tell(kind: str, a: int, b: int) -> None:
        if not any(a < d and c < b for c, d in told):
            told.append((a, b))
            found.add(kind, where, text[a:b], "".join(seen(text, True)[n] for n in sorted(place[i] for i in range(a, b) if i in place)))
    for m in points:
        if place[m.start(1)] > place[m.start(2)]:
            tell("point", *m.span())
    for m in units:
        if place[m.start(1)] > place[m.start(3)]:
            tell("unit", m.start(1), m.end(3))
    for m in signs:
        if place[m.start(1)] > place[m.start(2)]:
            tell("sign", m.start(1), m.end(2))
    for m in switches:
        a, b = m.span(1) if m.group(1) else m.span(2)
        if place[a] > place[a + 1] or place[b - 2] > place[b - 1]:
            tell("switch", a, b)
    for a, b in formulas:
        seats = [place[i] for i in range(a, b) if i in place and not text[i].isspace()]
        if seats != sorted(seats) or powerpoint and "/" in text[a:b] and re.search(r"[\d\u00b2\u00b3]", text[a:b]):
            tell("formula", a, b)      # PowerPoint parts the digits from the letters at a «/», whatever the rules say


def formula(text: str, a: int, b: int, powerpoint: bool) -> tuple[int, int] | None:
    """The formula in a piece without Arabic letters, or None: without the marks of the sentence around it, and not a path or an address."""
    edge = ".,;:!?\"'«»*`- \u00a0" + RLI + LRI + FSI + PDI
    while a < b:
        part = text[a:b]
        if part[0] in edge or part[0] in "([{" and part.count(part[0]) > part.count(")]}"["([{".index(part[0])]) or part[0] in ")]}":
            a += 1
        elif part[-1] in edge or part[-1] in ")]}" and part.count(part[-1]) > part.count("([{"[")]}".index(part[-1])]) or part[-1] in "([{":
            b -= 1
        elif part[0] == "(" and part[-1] == ")" and part.count("(") == 1:
            a, b = a + 1, b - 1
        else:
            break
    part = text[a:b]
    if not OPERATOR.search(part) or not re.search("[A-Za-z\u0370-\u03ff]", part) or re.search(r"\w://|\w\\\w|[A-Za-z_]{2,}[\w.-]*/|/[A-Za-z_]{3,}|\w\.\w{2,4}\b(?<!\d)", part):
        return None
    return a, b


# ------------------------------------------------------------------ pages
BLOCKS = set("html body p div li ul ol dl dt dd h1 h2 h3 h4 h5 h6 td th tr table caption section article header footer main aside nav figure figcaption blockquote pre details summary form fieldset legend label button option template title text tspan svg hr".split()) - {"label", "button", "tspan"}
EMPTY = set("br img hr input meta link source wbr area base col embed track path line rect circle ellipse polygon polyline use stop image".split())
INHERITED = ("direction", "text-anchor")


def _flat(css: str) -> str:
    """A long picture written inside a rule would only slow the reading."""
    return re.sub(r"url\([^)]*\)", "url()", css)


class Page(HTMLParser):
    """The paragraphs of an HTML or SVG file, each with the direction it is laid out in. CSS is read as far as tags, classes, ids and what stands above decide it."""

    def __init__(self, found: Found, folder: Path):
        super().__init__(convert_charrefs=True)
        self.found, self.folder, self.rules, self.count = found, folder, defaultdict(list), 0
        self.stack: list[dict] = [{"tag": "", "direction": "ltr", "text-anchor": "start", "closes": "", "block": True, "names": set(), "attrs": {}}]
        self.text, self.line = "", 1
        self.way = "ltr"                                              # of the page as a whole: the last word on it before its text began
        self.wrong_way: list[tuple[int, str]] = []
        self.quiet = 0                                                # inside what is not shown
        self.style = False

    def css(self, text: str) -> None:
        """Keep the rules that decide a direction or a box, in the order in which they win."""
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        skip = 0                                                      # inside @media print, or a width that this page may not have
        for head, mark, body in re.findall(r"([^{};]*)([{}])(?:([^{}]*)\})?", _flat(text)):
            head = head.strip()
            if mark == "}":
                skip = max(0, skip - 1)
            elif head.startswith("@media"):
                skip += 1
            elif not skip and head and not head.startswith("@"):
                says = {k.strip().lower(): v.replace("!important", "").strip().lower() for k, _, v in (x.partition(":") for x in body.split(";"))
                        if k.strip().lower() in INHERITED + ("unicode-bidi", "display")}
                for one in re.split(r",(?![^(]*\))", head) if says else ():
                    self.rule(one.strip(), says)

    def rule(self, selector: str, says: dict) -> None:
        if re.search(r"[+~]|:(not|has|is|where|nth|hover|focus|active|before|after|checked|empty|first|last|open|target|marker|placeholder)|::", selector):
            return
        steps = []
        for joined, one in re.findall(r"(>?)\s*([^\s>]+)", selector):
            m = re.fullmatch(r"([\w-]+|\*)?((?:[.#][\w-]+)*)((?:\[[^\]]*\])*)(:root)?", one)
            if not m:
                return
            steps.append((bool(joined), "html" if m.group(4) else m.group(1) or "*", set(re.findall(r"[.#][\w-]+", m.group(2))), re.findall(r"\[\s*([\w-]+)\s*(?:=\s*[\"']?([^\"'\]]*)[\"']?\s*)?\]", m.group(3))))
        if steps:
            self.count += 1
            weight = (sum(n[0] == "#" for s in steps for n in s[2]), sum(n[0] == "." for s in steps for n in s[2]) + sum(len(s[3]) for s in steps), sum(s[1] != "*" for s in steps))
            last = steps[-1]
            self.rules[min(last[2]) if last[2] else last[1]].append((weight, self.count, steps, says))

    @staticmethod
    def fits(step: tuple, me: dict) -> bool:
        return step[1] in ("*", me["tag"]) and step[2] <= me["names"] and all(k in me["attrs"] and (not v or me["attrs"][k] == v) for k, v in step[3])

    def matches(self, steps: list, me: dict) -> bool:
        """Does the whole of «.a > b .c» lead to this element?"""
        def above(n: int, at: int) -> bool:                           # step n must stand at self.stack[at], or somewhere above it
            if n < 0:
                return True
            direct = steps[n + 1][0]
            return any(self.fits(steps[n], self.stack[q]) and above(n - 1, q - 1) for q in ([at] if direct else range(at, 0, -1)) if q > 0)
        return self.fits(steps[-1], me) and above(len(steps) - 2, len(self.stack) - 1)

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "style":
            self.style = True
        if tag == "link" and "stylesheet" in a.get("rel", "") and a.get("href") and "://" not in a["href"]:
            p = self.folder / a["href"].split("?")[0]
            if p.is_file():
                self.css(p.read_text(encoding="utf-8", errors="replace"))
        if tag in EMPTY:
            if tag in ("br", "hr"):
                self.flush()
            elif tag in ("img", "input"):
                self.text += "\ufffc"
            return
        up = self.stack[-1]
        if tag == "template" and len(self.stack) < 4:                 # text that a script puts into the page later: it goes the way the page goes
            up = {**up, "direction": self.way}
        me = {"tag": tag, "attrs": a, "names": {"." + c for c in a.get("class", "").split()} | ({"#" + a["id"]} if a.get("id") else set()),
              **{k: up[k] for k in INHERITED}, "closes": "", "block": tag in BLOCKS}
        says: dict = {"direction": "ltr"} if tag == "math" else {}
        for _, _, steps, what in sorted((r for key in {"*", tag, *me["names"]} for r in self.rules.get(key, ())), key=lambda r: r[:2]):
            if self.matches(steps, me):
                says.update(what)
        for k, _, v in (x.partition(":") for x in a.get("style", "").split(";")):
            says[k.strip().lower()] = v.strip().lower()
        for k in INHERITED:
            if k in a and tag in ("svg", "text", "tspan", "g"):
                says.setdefault(k, a[k].lower())
        own = a.get("dir", "").lower()
        if own in ("rtl", "ltr"):
            says.setdefault("direction", own)
        me.update({k: v for k, v in says.items() if k in INHERITED})
        me["display"] = says.get("display", "")
        if me["display"].startswith(("block", "flex", "grid", "table", "list-item", "inline-")) or up.get("display", "").endswith(("flex", "grid")):
            me["block"] = True                                        # what stands in a flex or a grid box is a box too
        elif me["display"] in ("inline", "contents"):
            me["block"] = False
        if tag == "svg" and up["direction"] == "rtl" and "direction" not in says and up["tag"] != "svg":
            me["svg"] = True                                          # it was not asked which way it goes
        me["svg"] = me.get("svg", up.get("svg", False))
        if ".katex" in me["names"]:                                   # it must stand from the left, and alone
            near = next(x for x in reversed(self.stack) if x["block"] or x["closes"] == PDI)
            if not (me["direction"] == "ltr" and (me["block"] or says.get("unicode-bidi", "").startswith("isolate")) or near["closes"] == PDI and near["direction"] == "ltr" or near["block"] and near["direction"] == "ltr"):
                self.found.add("katex", "line %d" % self.getpos()[0], "a formula in a paragraph from the right")
        if tag in ("script", "style", "noscript", "head", "title", "math", "textarea") or "katex" in a.get("class", "").split():
            me["quiet"] = True
            self.quiet += 1
        if self.quiet:
            if self.quiet == me.get("quiet", 0):                      # the first of them: a formula is one picture in the line
                self.text += "\ufffc" if tag not in ("script", "style", "title") else ""
        elif me["block"]:
            self.flush()
        else:
            isolates = tag == "bdi" or bool(own) or says.get("unicode-bidi", "").startswith("isolate")
            if isolates:
                self.text += FSI if own == "auto" or tag == "bdi" and "direction" not in says else RLI if me["direction"] == "rtl" else LRI
                me["closes"] = PDI
            elif says.get("unicode-bidi") in ("embed", "bidi-override") and "direction" in says:
                self.text += "\u202b" if me["direction"] == "rtl" else "\u202a"
                me["closes"] = "\u202c"
        if me["direction"] == "rtl" and me["block"]:
            self.way = "rtl"
        self.stack.append(me)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in EMPTY:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "style":
            self.style = False
        if not any(x["tag"] == tag for x in self.stack[1:]):
            return
        while len(self.stack) > 1:
            me = self.stack[-1]
            if me["block"] and not self.quiet:
                self.flush()
            self.stack.pop()
            self.quiet -= bool(me.get("quiet"))
            self.text += me["closes"]
            if me["tag"] == tag:
                break

    def handle_data(self, data):
        if self.style:
            self.css(data)
        elif not self.quiet:
            if not self.text.strip():
                self.line = self.getpos()[0] + len(data) - len(data.lstrip("\n"))
            self.text += data

    def flush(self) -> None:
        """The end of a paragraph."""
        text, self.text = " ".join(self.text.split()), ""
        if not text.strip(RLI + LRI + FSI + PDI + " "):
            return
        me, where = self.stack[-1], "line %d" % self.line
        rtl = me["direction"] == "rtl"
        if me.get("svg") and me["tag"] in ("text", "tspan", "svg") and me["text-anchor"] in ("start", "end"):
            self.found.add("svg", where, text)
        if ARABIC.search(text):
            if not rtl and mostly_arabic(text) and seen(text, True) != seen(text, False):
                self.found.add("dir", where, text, seen(text, False))
            look_at_line(text, rtl, self.found, where)


TEX = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]|\$\$.*?\$\$", re.S)      # it is drawn by KaTeX or MathJax later: one picture in the line


def check_page(p: Path, text: str, found: Found) -> None:
    page = Page(found, p.parent)
    text = TEX.sub(lambda m: "\ufffc" + "\n" * m.group().count("\n"), text)
    if p.suffix.lower() != ".svg" and not re.search(r"<(html|body)\b", text, re.I) and mostly_arabic(re.sub(r"<[^>]*>", " ", text)):
        page.stack[0]["direction"] = "rtl"                            # a piece of a page: the page it goes into says which way it is laid out
    for css in re.findall(r"<style[^>]*>(.*?)</style>", text, re.S | re.I):       # a rule may stand after what it decides
        page.css(css)
    page.feed(text)
    page.close()
    page.flush()


# ------------------------------------------------------------------ Markdown, as GitHub lays it out
def check_markdown(text: str, found: Found) -> None:
    text = re.sub(r"(?ms)^(```|~~~).*?^\1", lambda m: "\n" * m.group().count("\n"), text)
    inside = 0
    for n, line in enumerate(text.split("\n"), 1):
        inside += len(re.findall(r"<div[^>]*dir=[\"']?rtl", line, re.I)) - (len(re.findall(r"</div>", line, re.I)) if inside else 0)
        if re.match(r"\s*\|?[\s:|-]+\|?\s*$", line):
            continue
        line = re.sub(r"<(\w+)[^>]*\bdir=[\"']?ltr\b[^>]*>(.*?)</\1>", lambda m: m.group() if m.group(1) == "bdi" else LRI + m.group(2) + PDI, line)      # GitHub takes <bdi> out
        shown = re.sub(r"<[^>]+>", "", re.sub(r"!\[[^\]]*\]\([^)]*\)|(?<=\])\([^)]*\)|\]\[[^\]]*\]", "", re.sub(r"^\s*(?:>\s*)*(?:#+\s+|[-*+]\s+(?:\[[ xX]\]\s*)?|\d+[.)]\s+)?", "", line)))
        for cell in shown.split("|") if line.strip().startswith("|") else [shown]:
            cell = re.sub(r"\*\*|__|`|(?<!\w)[*_]|[*_](?!\w)|[\[\]]", "", cell).strip()
            if not mostly_arabic(cell):
                continue
            first = LETTER.search(cell)
            if not inside and first and not ARABIC.match(first.group()):
                found.add("start", "line %d" % n, cell, seen(cell, False))
            else:
                look_at_line(cell, True, found, "line %d" % n)


# ------------------------------------------------------------------ PowerPoint and Word
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
PP = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
WW = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ON = ("1", "true", "on")


def check_pptx(z: zipfile.ZipFile, found: Found) -> None:
    names = set(z.namelist())
    trees: dict[str, ET.Element] = {}

    def tree(name: str) -> ET.Element | None:
        if name not in trees and name in names:
            trees[name] = ET.fromstring(z.read(name))
        return trees.get(name)

    def leads(name: str, to: str) -> str:
        rel = "%s/_rels/%s.rels" % tuple(name.rsplit("/", 1))
        r = tree(rel)
        got = next((x.get("Target", "") for x in r if x.get("Type", "").endswith("/" + to)), "") if r is not None else ""
        return "ppt/" + got.replace("../", "") if got and not got.startswith("/") else got.lstrip("/")

    def style_says(shape: ET.Element | None, lvl: int) -> str | None:
        for s in shape.iter(A + "lstStyle") if shape is not None else ():
            p = s.find(A + "lvl%dpPr" % (lvl + 1))
            if p is not None and p.get("rtl"):
                return p.get("rtl")
        return None

    def placeholder(t: ET.Element | None, ph: ET.Element) -> ET.Element | None:
        """The same place in the layout or the master: by its number, or by its kind."""
        found_here = [(s, s.find(".//%sph" % PP)) for s in t.iter(PP + "sp")] if t is not None else []
        kind = lambda q: {"ctrTitle": "title", "subTitle": "body", None: "body", "obj": "body"}.get(q.get("type"), q.get("type"))
        return next((s for s, q in found_here if q is not None and ph.get("idx") and q.get("idx") == ph.get("idx")), None) or next((s for s, q in found_here if q is not None and kind(q) == kind(ph)), None)

    for name in sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[0])):
        t, where = tree(name), "slide " + re.findall(r"\d+", name)[0]
        layout = leads(name, "slideLayout")
        master = leads(layout, "slideMaster") if layout else ""
        shapes = {p: s for s in t.iter(PP + "sp") for p in s.iter(A + "p")}
        for p in t.iter(A + "p"):
            text = "".join(x.text or "" for x in p.iter(A + "t"))
            if not ARABIC.search(text):
                continue
            pr, shape = p.find(A + "pPr"), shapes.get(p)
            lvl = int(pr.get("lvl", 0)) if pr is not None else 0
            rtl = (pr.get("rtl") if pr is not None else None) or style_says(shape, lvl)
            ph = shape.find(".//%sph" % PP) if shape is not None else None
            if rtl is None and ph is not None:
                rtl = style_says(placeholder(tree(layout), ph), lvl) or style_says(placeholder(tree(master), ph), lvl)
                styles = tree(master).find(PP + "txStyles") if rtl is None and tree(master) is not None else None
                if styles is not None:
                    s = styles.find(PP + ("titleStyle" if ph.get("type") in ("title", "ctrTitle") else "bodyStyle"))
                    q = s.find(A + "lvl%dpPr" % (lvl + 1)) if s is not None else None
                    rtl = q.get("rtl") if q is not None else None
            right = rtl in ON
            if not right and mostly_arabic(text) and seen(text, True) != seen(text, False):
                found.add("dir", where, text, seen(text, False))
            look_at_line(text, right, found, where, powerpoint=True)


def check_docx(z: zipfile.ZipFile, found: Found) -> None:
    flag = lambda e, tag: None if e is None or e.find(WW + tag) is None else e.find(WW + tag).get(WW + "val", "1") in ON
    styles = {}
    if "word/styles.xml" in z.namelist():
        for s in ET.fromstring(z.read("word/styles.xml")).iter(WW + "style"):
            on = s.find(WW + "basedOn")
            styles[s.get(WW + "styleId")] = (flag(s.find(WW + "pPr"), "bidi"), flag(s.find(WW + "rPr"), "rtl"), on.get(WW + "val") if on is not None else None, s.get(WW + "default") == "1" and s.get(WW + "type") == "paragraph")
    usual = next((k for k, v in styles.items() if v[3]), None)

    def by_style(name: str | None, which: int) -> bool | None:
        for _ in range(12):
            if name not in styles:
                return None
            if styles[name][which] is not None:
                return styles[name][which]
            name = styles[name][2]
        return None
    for n, p in enumerate(ET.fromstring(z.read("word/document.xml")).iter(WW + "p"), 1):
        text = "".join(x.text or "" for x in p.iter(WW + "t"))
        if not ARABIC.search(text):
            continue
        pr = p.find(WW + "pPr")
        name = pr.find(WW + "pStyle").get(WW + "val") if pr is not None and pr.find(WW + "pStyle") is not None else usual
        right = flag(pr, "bidi")
        right = by_style(name, 0) if right is None else right
        if not right and mostly_arabic(text) and seen(text, True) != seen(text, False):
            found.add("dir", "paragraph %d" % n, text, seen(text, False))
        for r in p.iter(WW + "r"):
            words = "".join(x.text or "" for x in r.iter(WW + "t"))
            if ARABIC.search(words) and not (flag(r.find(WW + "rPr"), "rtl") or by_style(name, 1)):
                found.add("run", "paragraph %d" % n, words)


# ------------------------------------------------------------------ programs
def check_python(text: str, found: Found) -> None:
    if not ARABIC.search(text):
        return
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return
    says = lambda x: any(isinstance(y, ast.Constant) and isinstance(y.value, str) and ARABIC.search(y.value) for y in ast.walk(x))
    drawn = re.search(r"(?m)^\s*(?:import|from)\s+matplotlib", text)
    shaped = "arabic_reshaper" in text or "get_display" in text
    ready = re.search(r"reconfigure\(|PYTHONIOENCODING|PYTHONUTF8|TextIOWrapper", text)
    for x in ast.walk(tree):
        if not isinstance(x, ast.Call):
            continue
        name = x.func.attr if isinstance(x.func, ast.Attribute) else x.func.id if isinstance(x.func, ast.Name) else ""
        keys = {k.arg: k.value for k in x.keywords}
        where = "line %d" % x.lineno
        if None not in keys and "encoding" not in keys:
            mode = keys.get("mode") or (x.args[1] if len(x.args) > 1 else None)
            if name == "open" and isinstance(x.func, ast.Name) and len(x.args) < 4 and not (isinstance(mode, ast.Constant) and "b" in str(mode.value)) or name == "read_text" and not x.args or name == "write_text" and len(x.args) == 1:
                found.add("encoding", where, ast.unparse(x)[:80])
            elif name in ("run", "Popen", "check_output") and ("text" in keys or "universal_newlines" in keys):
                found.add("encoding", where, ast.unparse(x)[:80])
        if name == "print" and says(x) and not ready:
            found.add("console", where, ast.unparse(x)[:80])
        if drawn and says(x) and re.fullmatch(r"(set_)?(title|suptitle|[xyz]label|text|legend|annotate|[xyz]ticklabels)", name):
            found.add("figure", where, ast.unparse(x)[:80] + ("  (with arabic_reshaper or get_display)" if shaped else ""))


def check_text(text: str, found: Found) -> None:
    line = lambda i: "line %d" % (text.count("\n", 0, i) + 1)
    if "\ufffd" in text:
        for n, row in enumerate(text.split("\n"), 1):
            if "\ufffd" in row:
                at = row.index("\ufffd")
                found.add("broken", "line %d" % n, row[max(0, at - 40):at + 40])
    for m in re.finditer("(?:[\u00d8-\u00db][\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013-\u203a\u20ac\u2122]){3,}", text):
        found.add("broken", line(m.start()), m.group())
    for m in re.finditer("(?:[\ufb50-\ufd3d\ufd50-\ufdef\ufe70-\ufefc] ?){3,}", text):
        found.add("shapes", line(m.start()), m.group())


def check_zip(z: zipfile.ZipFile, found: Found) -> None:
    for i in z.infolist():
        if not i.flag_bits & 0x800 and any(ord(c) > 126 for c in i.filename):
            raw = i.filename.encode("cp437", "replace")
            try:
                name = raw.decode("utf-8")
            except UnicodeDecodeError:
                name = raw.decode("cp1256", "replace")
            found.add("names", "in the archive", name, i.filename)


def check(p: Path) -> dict[str, list[tuple]]:
    """{kind: [(where, what is written, what is seen)]} for one file."""
    found, end = Found(), p.suffix.lower()
    if end in (".pptx", ".docx", ".zip"):
        with zipfile.ZipFile(p) as z:
            {".pptx": check_pptx, ".docx": check_docx, ".zip": check_zip}[end](z, found)
        return dict(found.all)
    data = p.read_bytes()
    marked = data.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff"))
    try:
        text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        old = data.decode("cp1256", "replace")
        if len(re.findall("[%s]{3,}" % ANY_ARABIC, old)) > 2:
            found.add("codepage", "the file", old[:300])
        return dict(found.all)
    other = re.search(r"[^\x00-\x7f]", text)
    if end in (".cmd", ".bat") and other:
        found.add("cmd", "line %d" % (text.count("\n", 0, other.start()) + 1), text[max(0, text.rfind("\n", 0, other.start())):].strip().split("\n")[0])
    if other and not marked and (end in (".ps1", ".psm1") or end == ".csv" and ARABIC.search(text)):
        found.add("bom", "the file", "PowerShell 5.1, the one in Windows" if end != ".csv" else "Excel")
    if end == ".vbs" and other and data[:2] != b"\xff\xfe":
        found.add("vbs", "the file")
    check_text(text, found)
    if end in (".html", ".htm", ".svg", ".xhtml"):
        check_page(p, text, found)
    elif end == ".md":
        check_markdown(text, found)
    elif end in (".py", ".pyw"):
        check_python(text, found)
    return dict(found.all)


KNOWN = {".html", ".htm", ".xhtml", ".svg", ".md", ".pptx", ".docx", ".py", ".pyw", ".cmd", ".bat", ".ps1", ".psm1", ".vbs", ".csv", ".txt", ".json", ".zip"}


def files_of(paths: list[str]) -> list[Path]:
    out = []
    for a in map(Path, paths):
        out += [a] if a.is_file() else sorted(q for q in a.rglob("*") if q.suffix.lower() in KNOWN and not SKIP & set(q.relative_to(a).parts) and q.is_file()
                                              and (q.suffix.lower() != ".md" or q.name.upper().startswith("README")))      # other notes are for the one who wrote them
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("paths", nargs="+")
    a.add_argument("--json", action="store_true")
    a.add_argument("--all", action="store_true", help="every place, not the first three of each kind")
    o = a.parse_args()
    out, failed, files = {}, {}, files_of(o.paths)
    for p in files:
        try:
            got = check(p)
        except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError, RecursionError) as e:
            failed[str(p)] = "%s: %s" % (type(e).__name__, e)
            continue
        if got:
            out[str(p)] = got
    if o.json:
        print(json.dumps({"files": len(files), "found": {f: {k: [dict(zip(("where", "written", "seen"), x)) for x in v] for k, v in g.items()} for f, g in out.items()}, "not_read": failed}, ensure_ascii=False))
        return 1 if any(k in SURE for g in out.values() for k in g) else 0
    told = set()
    for f, got in out.items():
        print("\n" + f)
        for kind, rows in sorted(got.items(), key=lambda q: q[0] not in SURE):
            print("  %s %s (%d)%s" % ("✗" if kind in SURE else "!", kind, len(rows), "" if kind in told else ": " + FIX[kind]))
            told.add(kind)
            for where, text, eye in rows if o.all else rows[:3]:
                print("      %s: %s%s" % (where, text, "   → seen from the left as: " + eye if eye else ""))
    for f, why in failed.items():
        print("\n%s\n  not read: %s" % (f, why))
    kinds = defaultdict(int)
    for g in out.values():
        for k, v in g.items():
            kinds[k] += len(v)
    print("\n%d files looked at, %d with something: %s" % (len(files), len(out), ", ".join("%s %d" % q for q in sorted(kinds.items(), key=lambda q: -q[1])) or "nothing found"))
    return 1 if any(k in SURE for k in kinds) else 0


if __name__ == "__main__":
    sys.exit(main())
