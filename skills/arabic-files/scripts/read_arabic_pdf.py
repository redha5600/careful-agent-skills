"""The text of a PDF that holds Arabic, in the order in which it is read.

    python read_arabic_pdf.py FILE.pdf                       all of it, page after page
    python read_arabic_pdf.py FILE.pdf --pages 3-7,12        some of it
    python read_arabic_pdf.py FILE.pdf --find "قانون غاوس"    where it stands: the page and the words around it (أ and ا, ة and ه are one)
    ... --out text.txt    ... --json                         into a file; or every word with its place on the page, in points

A PDF keeps drawn letters, not sentences. In one printed from a browser (Chrome, Edge) an Arabic line is drawn in pieces from the left, and a letter
with its mark has no width at all: taken as they come, «صافٍ أصلًا» is «ٍف أصل ًا … صا», and the lines change places. Here the letters are put back by
where they stand. A page that is only a picture has no letters: it is named at the end, and needs OCR.

Needs PyMuPDF (pip install pymupdf). The PDF is only read."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from bisect import bisect_right
from collections import Counter

ARABIC = re.compile("[\u0620-\u064a\u066e-\u06d3\u06fa-\u06ff\ufb50-\ufdff\ufe70-\ufefc]")
MARK = re.compile("[\u064b-\u065f\u0670\u06d6-\u06ed]")
MATH = re.compile("katex|math|cmr|cmmi|cmsy|cmex|symbol|stix", re.I)
JOINS = ".,:/+-%\u066b\u066c"                                         # between two digits they are part of the number
UNIT = re.compile("[kMGTmnpµμ]?(eV|V|A|W|J|Hz|Bq|Ci|Gy|Sv|m|s|g|K|N|F|C|T|Pa|Ω|rad|mol)|cm|mm|Å|°C|fm|barn|MeV/c²?|cps|counts/s", re.I)
NUMBER = re.compile(r"[\d٠-٩]+([.,٫][\d٠-٩]+)?[.,،)]?")
MARKER = re.compile(r"\(?(\d{1,2}|[A-Za-z]|[ivx]{1,4})[.)]|\([\divx]{1,4}\)|[•▪◦●■\-–*]")
CLOSING = set(".,;:!?،؛؟)]}%»…")
AIR = "\u200b\u200c\u200d\u200e\u200f\ufeff\u2060\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u00ad"
_NO_AIR = {ord(c): None for c in AIR}


# ------------------------------------------------------------------ the letters, by where they stand
def _kind(ch: str, math: bool = False) -> str:
    if ARABIC.match(ch) or MARK.match(ch):
        return "R"
    if ch.isspace():
        return " "
    if math:
        return "L"
    if ch.isdigit():
        return "N"
    return "L" if ch.isalpha() else "S"


def _glyphs(page) -> list[list]:
    """[x0, x1, top, bottom, base, size, text, kind, order, knot before it] of every letter drawn. x1 is None where it has no width of its own."""
    import pymupdf
    raw = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP | pymupdf.TEXT_IGNORE_ACTUALTEXT)
    out, order = [], 0                                                # «ActualText» would hide the places of the letters, and MuPDF loses some of them
    for b in raw["blocks"]:
        for l in b.get("lines", ()):
            level = abs(l["dir"][0]) > 0.9
            for s in l["spans"]:
                size, math, knot = s["size"], bool(MATH.search(s["font"])), None
                for c in s["chars"]:
                    ch, (x0, y0, x1, y1), order = c["c"], c["bbox"], order + 1
                    if c.get("synthetic"):                            # a space that is not in the file: true between English words, not in Arabic
                        out.append([x0, x1, y0, y1, c["origin"][1], size, " ", "?", order, None])
                        continue
                    if ch in AIR or ch < " ":
                        knot = None
                        continue
                    if x1 - x0 < 0.02 * size and level:               # no width of its own
                        if MARK.match(ch):
                            out.append([x0, None, y0, y1, c["origin"][1], size, ch, "M", order, None])
                        elif knot and abs(knot[0] - x0) < 0.05 * size:
                            knot[6] = ch + knot[6]                    # two or three letters in one drawing come from the last to the first
                        else:
                            knot = [x0, None, y0, y1, c["origin"][1], size, ch, "", order, None]
                            out.append(knot)
                        continue
                    out.append([x0, x1, y0, y1, c["origin"][1], size, ch, _kind(ch, math), order, knot if knot and abs(knot[0] - x1) < 0.06 * size else None])
                    knot = None
    return out


def _untie(line: list[list]) -> list[list]:
    """Letters without a width of their own go to the one they are drawn with; and a mark to its letter."""
    for g in line:
        if g[9] is not None and g[9][6]:
            g[6], g[9][6] = g[6] + g[9][6], ""
    wide = [g for g in line if g[1] is not None and g[7] == "R"]
    for m in line:
        if m[7] == "M":
            near = [g for g in wide if g[0] - (0.35 if abs(g[8] - m[8]) == 1 else 0.12) * g[5] <= m[0] <= g[1] + (0.05 if abs(g[8] - m[8]) == 1 else -0.05) * g[5]]
            if near:                                                  # it is drawn from the left edge of its letter
                max(near, key=lambda g: g[0])[6] += m[6]
            m[6] = ""
    line = [g for g in line if g[6]]
    for i, g in enumerate(line):
        if g[1] is None:                                              # what is left of them reaches to the letter at its right
            nxt = next((q[0] for q in line[i + 1:] if q[0] > g[0] + 0.05 * g[5] and q[7] != "?"), None)
            g[1] = min(nxt if nxt is not None else g[0] + 0.5 * g[5], g[0] + 1.3 * g[5])
        if not g[7]:
            kinds = [_kind(ch) for ch in g[6]]
            g[7] = "R" if "R" in kinds else kinds[0]
        if g[7] == "R":
            g[6] = unicodedata.normalize("NFKC", g[6])
    kept = []
    for i, g in enumerate(line):
        if g[7] == "?":
            a = next((q for q in line[i - 1::-1] if q[7] != "?"), None) if i else None
            b = next((q for q in line[i + 1:] if q[7] != "?"), None)
            if a is None or b is None or "R" in (a[7], b[7]):
                continue
            g[7] = " "
        kept.append(g)
    return kept


def _cut(line: list[list], size: float) -> list[list[list]]:
    """A wide space ends a line: another column, another cell."""
    out, now, edge = [], [], None
    for g in line:
        if edge is not None and g[0] - edge > 2.2 * size:
            out.append(now)
            now, edge = [], None
        now.append(g)
        edge = g[1] if edge is None else max(edge, g[1])
    out.append(now)
    return [r for r in out if any(g[7] != " " for g in r)]


def _cut_columns(rows: list[list], size: float) -> list[list]:
    """Two columns that stand close to each other: where lines of both have one height, they look like one line. The white band between them is known by
    the other lines: many end before it, many begin after it, and hardly one goes through it."""
    ends = [(min(g[0] for g in r), max(g[1] for g in r)) for r in rows]
    out = []
    for r in rows:
        now, edge = [], None
        for g in r:
            if edge is not None and g[7] != " " and g[0] - edge > 0.9 * size:
                a, b = edge, g[0]
                before, after, through = sum(q[1] <= a + 1 for q in ends), sum(q[0] >= b - 1 for q in ends), sum(q[0] < a - 1 and q[1] > b + 1 for q in ends)
                if min(before, after) >= 3 and through <= 1 + 0.15 * (before + after):
                    out.append(now)
                    now = []
            now.append(g)
            if g[7] != " ":
                edge = g[1] if edge is None else max(edge, g[1])
        out.append(now)
    return [r for r in out if any(g[7] != " " for g in r)]


def _rows(glyphs: list[list]) -> list[list[list]]:
    """The letters that stand on one line of the paper. A small one (an index, a power) goes to the line it belongs to."""
    if not glyphs:
        return []
    usual = Counter(round(g[5], 1) for g in glyphs).most_common(1)[0][0]
    rows = []
    for g in sorted((g for g in glyphs if g[5] >= 0.8 * usual), key=lambda g: g[4]):
        near = next((r for r in reversed(rows[-6:]) if g[4] - r["base"] <= 0.4 * min(g[5], r["size"])), None)
        if near is None:
            near = {"base": g[4], "size": g[5], "in": [], "small": False}
            rows.append(near)
        near["in"].append(g)
    for g in glyphs:
        if g[5] >= 0.8 * usual:
            continue
        mid = (g[2] + g[3]) / 2
        fit = [r for r in rows if not r["small"] and r["base"] - r["size"] < mid < r["base"] + 0.4 * r["size"] and any(abs(q[0] - g[0]) < 2.2 * r["size"] for q in r["in"])]
        if fit:
            min(fit, key=lambda r: abs(r["base"] - 0.3 * r["size"] - mid))["in"].append(g)
            continue
        new = next((r for r in rows if r["small"] and abs(r["base"] - g[4]) <= 0.4 * g[5]), None)
        if new is None:
            new = {"base": g[4], "size": g[5], "in": [], "small": True}
            rows.append(new)
        new["in"].append(g)
    out = []
    for r in rows:
        out += _cut(_untie(sorted(r["in"], key=lambda g: (g[0], g[8]))), r["size"])
    out = _cut_columns(out, usual)
    out.sort(key=lambda r: min(g[8] for g in r if g[7] != " "))
    return out


def _in_order(row: list[list], rtl: bool) -> list[list]:
    """The letters (or the words) of a line as they are read. In an Arabic one what is Latin or a formula keeps its own way, and so does a number;
    in an English one the Arabic words keep theirs."""
    line, out, i = (row[::-1] if rtl else row), [], 0
    mine, other = ("R", "LN") if rtl else ("LN", "R")
    while i < len(line):
        if line[i][7] not in other:
            out.append(line[i])
            i += 1
            continue
        j = k = i
        while k < len(line) and line[k][7] not in mine:
            if line[k][7] in other:
                j = k
            k += 1
        if rtl and not any(g[7] == "L" for g in line[i:j + 1]):       # numbers alone follow each other from the right, each one from the left
            j = i
            while j + 1 < len(line) and (line[j + 1][7] == "N" or line[j + 1][6] in JOINS and j + 2 < len(line) and line[j + 2][7] == "N"
                                         and line[j][0] - line[j + 1][1] < 0.15 * line[j][5]):
                j += 1
        elif rtl:                                                     # «D. (4.41)»: the last bracket is of the formula, though no letter follows it
            inside = sum(_bracket(g[6]) for g in line[i:j + 1])
            if inside > 0 and out and out[-1] is line[i - 1] and _bracket(out[-1][6]) < 0:
                i -= 1
                out.pop()
            elif inside < 0 and j + 1 < len(line) and _bracket(line[j + 1][6]) > 0:
                j += 1
        out += line[i:j + 1][::-1]
        i = j + 1
    return out


def _bracket(ch: str) -> int:
    """1 opens, -1 closes."""
    return 1 if ch in "([{" else -1 if ch in ")]}" else 0


_TURN = dict(zip("()[]{}", ")(][}{"))


def _set_brackets(lines: list[tuple[list[list], bool]]) -> None:
    """In an Arabic line a file keeps the bracket as it is drawn, or as it is meant: it opens where a word begins after it, and closes where one ends."""
    unsure, turned = [], 0
    for line, rtl in lines:
        if not rtl:
            continue
        for i, g in enumerate(line):
            way = _bracket(g[6])
            if not way or g[7] != "S":
                continue
            a, b = (line[i - 1] if i else None), (line[i + 1] if i + 1 < len(line) else None)
            word_a, word_b = a is not None and a[7] in "RLN", b is not None and b[7] in "RLN"
            latin = "L" in (a[7] if a else "", b[7] if b else "")
            if word_a == word_b:
                if not latin:                                         # «f(x)» in a formula is kept as it is seen
                    unsure.append(g)
                continue
            right = 1 if word_b else -1
            turned += 0 if latin else 1 if right != way else -1
            if right != way:
                g[6] = _TURN[g[6]]
    if turned > 0:
        for g in unsure:
            g[6] = _TURN[g[6]]


def _from_right(row: list[list], mostly: bool) -> bool:
    """Is this line read from the right? mostly: the page is mostly Arabic."""
    a = sum(len(ARABIC.findall(g[6])) for g in row)
    l = sum(sum(ch.isalpha() for ch in g[6]) for g in row if g[7] == "L")
    return a > 0 and a >= (0.2 if mostly else 0.5) * (a + l)


def _units(got: list[tuple]) -> list[tuple]:
    """«662 keV» and «keV 662» look the same in an Arabic line; a unit comes after its number."""
    for i in range(len(got) - 1):
        if UNIT.fullmatch(got[i][4].strip(",،.")) and NUMBER.fullmatch(got[i + 1][4]) and not (i and NUMBER.fullmatch(got[i - 1][4])):
            u = got[i][4]
            if u[:1] in ",،.":                                        # its comma was drawn at its left
                got[i] = got[i][:4] + (u[1:] + u[0],) + got[i][5:]
            got[i], got[i + 1] = got[i + 1], got[i]
    return got


def _by_place(page) -> list[tuple]:
    """(x0, y0, x1, y1, text, line, None) for a page with Arabic in it."""
    rows = _rows(_glyphs(page))
    ar = sum(len(ARABIC.findall(g[6])) for r in rows for g in r)
    la = sum(g[7] == "L" and g[6].isalpha() for r in rows for g in r)
    for r in rows:                                                    # letters that touch each other on the paper are of one word, whatever is read between them
        n, edge = 0, None
        for g in r:
            if g[7] == " " or edge is not None and g[0] - edge > 0.22 * g[5]:
                n += 1
            edge = None if g[7] == " " else g[1] if edge is None else max(edge, g[1])
            g[9] = n
    lines = [(_in_order(r, way), way) for r in rows for way in (_from_right(r, ar >= la),)]
    _set_brackets(lines)
    out = []
    for n, (line, rtl) in enumerate(lines):
        words, last = [], None
        for g in line:
            if g[7] == " ":
                last = None
            elif g[9] == last:
                words[-1].append(g)
            else:
                words.append([g])
                last = g[9]
        got = [(min(g[0] for g in w), min(g[2] for g in w), max(g[1] for g in w), max(g[3] for g in w), "".join(g[6] for g in w), n, 0) for w in words]
        out += _units(got) if rtl else got
    return out


_YEH = re.compile("[\u06cc\u0649](?=[\u064b-\u0652]*[\u0620-\u064a\u066e-\u06d3])")            # a ى never stands inside a word


def _own_letters(words: list[tuple]) -> list[tuple]:
    """In many fonts (Times New Roman, Arial) one drawing serves the Arabic ي and the Persian ی, or ه and ھ, and the file names the wrong one: the page looks
    right, and «اليسار» is copied as «الیسار», which no search will find. On a page without a single letter that only Persian or Urdu has, it is Arabic."""
    if not any(re.search("[\u06a9\u06be\u06c1\u06cc]|\u0649[\u064b-\u0652]*[\u0620-\u064a]", w[4]) for w in words) or any(re.search("[\u0679\u067e\u0686\u0688\u0691\u0698\u06af\u06ba\u06d2]", w[4]) for w in words):
        return words
    plain = lambda t: _YEH.sub("\u064a", t).replace("\u06cc", "\u0649").replace("\u06a9", "\u0643").replace("\u06be", "\u0647").replace("\u06c1", "\u0647")
    return [w[:4] + (plain(w[4]),) + w[5:] for w in words]


def page_words(page) -> list[tuple]:
    """The words of a PyMuPDF page. A page that is kept turned is read as it is seen (in memory only: the file is never written)."""
    if page.rotation:
        page.remove_rotation()
    raw = page.get_text("words")
    if any(ARABIC.search(w[4]) for w in raw):
        return paragraphs_marked(_own_letters(_by_place(page)))
    out, line, key = [], -1, None
    for x0, y0, x1, y1, t, b, l, _ in raw:
        t = t.translate(_NO_AIR)
        if not t:
            continue
        if (b, l) != key:
            line, key = line + 1, (b, l)
        out.append((x0, y0, x1, y1, t, line, b))
    return paragraphs_marked(out)


# ------------------------------------------------------------------ paragraphs
def paragraphs_marked(words: list[tuple]) -> list[tuple]:
    """The same words, the last of each now the number of its paragraph: lines of one size, close under each other, where the one before was full."""
    if not words:
        return []
    lines: dict[int, list] = {}
    for w in words:
        lines.setdefault(w[5], []).append(w)
    info = []
    for n, ws in lines.items():
        x0, y0, x1, y1 = min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)
        high = sorted(w[3] - w[1] for w in ws)[len(ws) // 2]
        rtl = sum(len(ARABIC.findall(w[4])) for w in ws) > 0.3 * sum(sum(c.isalpha() for c in w[4]) for w in ws) and any(ARABIC.search(w[4]) for w in ws)
        listed = len(ws) > 1 and bool(MARKER.fullmatch(ws[0][4]))
        text = (ws[1][2] if rtl else ws[1][0]) if listed else None      # where the words of an item begin, after its number
        info.append((n, x0, y0, x1, y1, high, rtl, listed, text))
    para, number, before = {}, 0, None
    for q in info:
        n, x0, y0, x1, y1, high, rtl, listed, _ = q
        if before is not None:
            _, a0, b0, a1, b1, was, way, item, text = before
            wide = max(x1, a1) - min(x0, a0)
            begin, begun = (x1, a1) if rtl else (x0, a0)
            full = (a0 - min(x0, a0) if way else max(x1, a1) - a1) < max(0.22 * wide, 3 * high)
            step = begun - begin if rtl else begin - begun            # how far in from the line before it begins
            if item and abs(begin - text) < 0.9 * high:
                step = 0.0                                            # the rest of an item stands under its words, not under its number
            same = (way == rtl and 0.8 < high / max(was, 0.1) < 1.25 and 0.3 * high < y0 - b0 < 2.3 * high and min(x1, a1) - max(x0, a0) > 0.4 * min(x1 - x0, a1 - a0)
                    and full and step < 0.8 * high and not listed)
            if not same:
                number += 1
        para[n], before = number, q
    return [w[:6] + (para[w[5]],) for w in words]


def text_of(words: list[tuple]) -> str:
    """The words as they are copied: a line that only came to its end goes on, a word cut at the end of a line is whole, a paragraph begins a line."""
    out, last = [], None
    for w in words:
        if last is not None:
            if w[6] != last[6]:
                out.append("\n")
            elif w[5] == last[5] and set(w[4]) <= CLOSING:
                pass
            elif w[5] != last[5] and len(out[-1]) > 2 and out[-1].endswith("-") and out[-1][-2].isalpha() and w[4][:1].islower():
                out[-1] = out[-1][:-1]
            else:
                out.append(" ")
        out.append(w[4])
        last = w
    return "".join(out)


# ------------------------------------------------------------------ to find
_FOLD = {ord(a): b for a, b in zip("أإآٱىةؤئکیھہ٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹“”„«»‘’‚`´‐‑‒–—―−", "اااايهويكيهه01234567890123456789\"\"\"\"\"''''" + "'" + "-------")}
_FOLD.update({ord("ـ"): None, **_NO_AIR, **{c: None for c in range(0x64b, 0x660)}, 0x670: None})


def fold(text: str) -> str:
    """As it is looked for: أ and ا are one, so are ة and ه, ى and ي; marks do not count, nor capitals, nor the hyphen inside a word."""
    s = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).translate(_FOLD)).lower()
    return re.sub(r"(?<=[^\W\d_])-(?=[^\W\d_])", "", s)


def flat(words: list[tuple]) -> tuple[str, list[int]]:
    """The page as one line to be searched, and where in it each word begins."""
    parts, starts, at = [], [], 0
    for i, w in enumerate(words):
        t = fold(w[4])
        nxt = words[i + 1] if i + 1 < len(words) else None
        if t.endswith("-") and len(t) > 2 and t[-2].isalpha() and nxt and nxt[5] != w[5] and nxt[4][:1].islower():
            t = t[:-1]
        elif t:
            t += " "
        starts.append(at)
        parts.append(t)
        at += len(t)
    return "".join(parts), starts


def find(words: list[tuple], query: str, line: str | None = None, starts: list[int] | None = None) -> list[tuple[int, int]]:
    """Where the words of the query stand after each other: (first, last) of the words that hold them."""
    q = " ".join(fold(query).split())
    if not q:
        return []
    if line is None:
        line, starts = flat(words)
    short = len(q) <= 3 and q.isascii() and q.isalpha()               # «ion» is not looked for inside «motion»
    out, at = [], line.find(q)
    while at >= 0:
        i, j = bisect_right(starts, at) - 1, bisect_right(starts, at + len(q) - 1) - 1
        if not (short and starts[i] != at):
            out.append((i, j))
        at = line.find(q, at + max(1, len(q)))
    return out


def around(words: list[tuple], i: int, j: int, before: int = 5, after: int = 9) -> list[str]:
    """What stands before what was found, itself, and what comes after it."""
    a, b = max(0, i - before), min(len(words), j + 1 + after)
    return [("… " if a else "") + text_of(words[a:i]).replace("\n", " "), text_of(words[i:j + 1]).replace("\n", " "),
            text_of(words[j + 1:b]).replace("\n", " ") + (" …" if b < len(words) else "")]


# ------------------------------------------------------------------ to ask
def pages_of(asked: str, count: int) -> list[int]:
    """«3-7,12» as numbers from 0."""
    out = []
    for part in asked.split(",") if asked else ():
        a, _, b = part.strip().partition("-")
        out += range(int(a) - 1, int(b or a))
    return [n for n in out if 0 <= n < count] if asked else list(range(count))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("file")
    a.add_argument("--pages", default="", metavar="3-7,12")
    a.add_argument("--find", default="", metavar="WORDS")
    a.add_argument("--out", metavar="FILE.txt")
    a.add_argument("--json", action="store_true")
    o = a.parse_args()
    try:
        import pymupdf
    except ImportError:
        print("This needs PyMuPDF: python -m pip install pymupdf", file=sys.stderr)
        return 2
    out, pictures, hits = [], [], []
    with pymupdf.open(o.file) as d:
        for n in pages_of(o.pages, d.page_count):
            words = page_words(d[n])
            if not words and (d[n].get_images() or d[n].get_drawings()):
                pictures.append(n + 1)
            if o.find:
                hits += [{"page": n + 1, "around": "".join((q[0], " ⟦", q[1], "⟧ ", q[2])), "place": [round(min(w[0] for w in words[i:j + 1])), round(words[i][1])]}
                         for i, j in find(words, o.find) for q in (around(words, i, j),)]
            elif o.json:
                out.append({"page": n + 1, "words": [[*(round(v, 1) for v in w[:4]), *w[4:]] for w in words]})
            elif words:
                out.append("=== page %d ===\n%s" % (n + 1, text_of(words)))
    if o.find:
        text = json.dumps(hits, ensure_ascii=False) if o.json else "\n".join("page %d: %s" % (h["page"], h["around"]) for h in hits) or "not found: " + o.find
    else:
        text = json.dumps({"pages": out, "pictures": pictures}, ensure_ascii=False) if o.json else "\n\n".join(out)
    if o.out:
        with open(o.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
        print("%s: %d letters" % (o.out, len(text)))
    else:
        print(text)
    if pictures and not o.json:
        print("\nOnly a picture, without letters (needs OCR): page " + ", ".join(map(str, pictures)), file=sys.stderr)
    return 1 if o.find and not hits else 0


if __name__ == "__main__":
    sys.exit(main())
