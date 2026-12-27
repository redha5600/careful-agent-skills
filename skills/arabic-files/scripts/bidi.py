"""In which order does the eye see a line that holds Arabic, English and numbers? The Unicode bidirectional algorithm (UAX #9), as browsers follow it.

    from bidi import seen, order
    seen("الطاقة 0.662 MeV", rtl=True)       -> 'MeV 0.662 ةقاطلا'     what stands on the paper, from the left to the right
    order("...", rtl=True)                   -> the index in the text of each character, from the left to the right

The rule names (X1, W4, N0 …) are those of https://www.unicode.org/reports/tr9/ and only what is written there is done here."""
from __future__ import annotations

import unicodedata
from functools import lru_cache

OPENS = {"[": "]", "{": "}", "⦍": "⦐", "⦏": "⦎"}
OPENS.update({chr(c): chr(c + 1) for c in range(0x28, 0xFF63) if chr(c) not in OPENS and unicodedata.category(chr(c)) == "Ps" and unicodedata.mirrored(chr(c))
              and unicodedata.category(chr(c + 1)) == "Pe" and unicodedata.mirrored(chr(c + 1))})
CLOSES = {b: a for a, b in OPENS.items()}
MIRROR = {**OPENS, **CLOSES, "<": ">", ">": "<", "«": "»", "»": "«", "‹": "›", "›": "‹", "≤": "≥", "≥": "≤", "≪": "≫", "≫": "≪"}
SAME = {"\u2329": "\u3008", "\u232a": "\u3009"}
ISOLATES, EMBEDS = {"LRI", "RLI", "FSI"}, {"LRE", "RLE", "LRO", "RLO", "PDF", "BN"}


@lru_cache(maxsize=None)
def kind(ch: str) -> str:
    """The bidirectional class of a character; one that is not in the tables counts by its place among the scripts."""
    got = unicodedata.bidirectional(ch)
    if got:
        return got
    c = ord(ch)
    return "R" if 0x590 <= c <= 0x5FF or 0x7C0 <= c <= 0x85F or 0xFB1D <= c <= 0xFB4F else "AL" if 0x600 <= c <= 0x7BF or 0x860 <= c <= 0x8FF or 0xFB50 <= c <= 0xFDFF or 0xFE70 <= c <= 0xFEFF else "L"


def _matches(kinds: list[str]) -> dict[int, int]:
    """Where each isolate ends (BD9)."""
    out, stack = {}, []
    for i, k in enumerate(kinds):
        if k in ISOLATES:
            stack.append(i)
        elif k == "PDI" and stack:
            out[stack.pop()] = i
    return out


def first_strong(kinds: list[str], ends: dict[int, int], a: int = 0, b: int | None = None) -> int | None:
    """0 from the left, 1 from the right, by the first letter that has a way of its own (P2, P3). None: there is none."""
    i, b = a, len(kinds) if b is None else b
    while i < b:
        if kinds[i] in ("L", "R", "AL"):
            return 0 if kinds[i] == "L" else 1
        i = ends.get(i, b) if kinds[i] in ISOLATES else i + 1
    return None


def levels(text: str, rtl: bool | None = None) -> tuple[int, list[int]]:
    """The level of the paragraph and of each character: even is from the left, odd from the right. rtl None: by the first letter, as dir="auto"."""
    given = [kind(c) for c in text]
    ends = _matches(given)
    starts = {b: a for a, b in ends.items()}
    base = (first_strong(given, ends) or 0) if rtl is None else int(rtl)
    kinds, level = given[:], [base] * len(text)
    stack, too_deep, too_deep_embeds, isolates = [(base, None, False)], 0, 0, 0
    for i, k in enumerate(given):                                     # X1 to X8: what the invisible characters ask for
        now, forced, _ = stack[-1]
        if k in ("RLE", "LRE", "RLO", "LRO") or k in ISOLATES:
            isolate = k in ISOLATES
            level[i] = now
            if isolate and forced:
                kinds[i] = forced
            right = first_strong(given, ends, i + 1, ends.get(i)) == 1 if k == "FSI" else k[0] == "R"
            new = (now + 1) | 1 if right else (now + 2) & ~1
            if new <= 125 and not too_deep and not too_deep_embeds:
                isolates += isolate
                stack.append((new, {"RLO": "R", "LRO": "L"}.get(k), isolate))
            elif isolate:
                too_deep += 1
            elif not too_deep:
                too_deep_embeds += 1
        elif k == "PDI":
            if too_deep:
                too_deep -= 1
            elif isolates:
                too_deep_embeds = 0
                while not stack[-1][2]:
                    stack.pop()
                stack.pop()
                isolates -= 1
            level[i] = stack[-1][0]
            kinds[i] = stack[-1][1] or k
        elif k == "PDF":
            if not too_deep:
                if too_deep_embeds:
                    too_deep_embeds -= 1
                elif not stack[-1][2] and len(stack) > 1:
                    stack.pop()
            level[i] = stack[-1][0]
        elif k == "B":
            level[i] = base
        else:
            level[i] = now
            if forced and k != "BN":
                kinds[i] = forced
    alive = [i for i, k in enumerate(given) if k not in EMBEDS]       # X9
    runs: list[list[int]] = []
    for i in alive:
        if runs and level[runs[-1][-1]] == level[i]:
            runs[-1].append(i)
        else:
            runs.append([i])
    by_start, chained = {r[0]: r for r in runs}, set()
    for r in runs:                                                    # X10: a run goes on after the isolate that interrupts it
        if r[0] in starts and given[r[0]] == "PDI":
            chained.add(r[0])
    place = {i: n for n, i in enumerate(alive)}
    for r in runs:
        if r[0] in chained:
            continue
        seq = r[:]
        while given[seq[-1]] in ISOLATES and seq[-1] in ends and ends[seq[-1]] in by_start:
            seq += by_start[ends[seq[-1]]]
        lv = level[seq[0]]
        before = level[alive[place[seq[0]] - 1]] if place[seq[0]] else base
        last = seq[-1]
        after = base if given[last] in ISOLATES and last not in ends or place[last] + 1 >= len(alive) else level[alive[place[last] + 1]]
        _resolve(text, given, kinds, level, seq, lv, "R" if max(lv, before) & 1 else "L", "R" if max(lv, after) & 1 else "L")
    trail = True                                                      # L1: spaces at the end of the line, and before a tab, go with the paragraph
    for i in range(len(text) - 1, -1, -1):
        if given[i] in ("B", "S"):
            level[i], trail = base, True
        elif given[i] in ("WS", "PDI") or given[i] in ISOLATES or given[i] in EMBEDS:
            if trail:
                level[i] = base
        else:
            trail = False
    return base, level


def _resolve(text: str, given: list[str], kinds: list[str], level: list[int], seq: list[int], lv: int, sos: str, eos: str) -> None:
    """W1 to W7, N0 to N2, I1 and I2 on one sequence of characters."""
    k = [kinds[i] for i in seq]
    n, own = len(k), "R" if lv & 1 else "L"
    for j in range(n):                                                # W1: a mark goes with its letter
        if k[j] == "NSM":
            k[j] = sos if j == 0 else "ON" if k[j - 1] in ISOLATES or k[j - 1] == "PDI" else k[j - 1]
    strong = sos
    for j in range(n):                                                # W2: a number after an Arabic letter is an Arabic number
        if k[j] in ("R", "L", "AL"):
            strong = k[j]
        elif k[j] == "EN" and strong == "AL":
            k[j] = "AN"
    k = ["R" if x == "AL" else x for x in k]                          # W3
    for j in range(1, n - 1):                                         # W4: a point or a comma inside a number
        if k[j - 1] == k[j + 1] and (k[j] == "ES" and k[j - 1] == "EN" or k[j] == "CS" and k[j - 1] in ("EN", "AN")):
            k[j] = k[j - 1]
    j = 0
    while j < n:                                                      # W5: °, %, $ beside a number
        if k[j] == "ET":
            e = j
            while e < n and k[e] == "ET":
                e += 1
            if j and k[j - 1] == "EN" or e < n and k[e] == "EN":
                k[j:e] = ["EN"] * (e - j)
            j = e
        else:
            j += 1
    k = ["ON" if x in ("ES", "ET", "CS") else x for x in k]           # W6
    strong = sos
    for j in range(n):                                                # W7
        if k[j] in ("R", "L"):
            strong = k[j]
        elif k[j] == "EN" and strong == "L":
            k[j] = "L"
    way = lambda x: "R" if x in ("R", "EN", "AN") else "L" if x == "L" else None
    pairs, stack = [], []
    for j in range(n):                                                # N0: a pair of brackets goes the way of what it holds
        ch = SAME.get(text[seq[j]], text[seq[j]])
        if k[j] != "ON" or given[seq[j]] != "ON":
            continue
        if ch in OPENS:
            if len(stack) == 63:
                stack, pairs = [], []
                break
            stack.append((SAME.get(OPENS[ch], OPENS[ch]), j))
        elif ch in CLOSES:
            for d in range(len(stack) - 1, -1, -1):
                if stack[d][0] == ch:
                    pairs.append((stack[d][1], j))
                    del stack[d:]
                    break
    for a, b in sorted(pairs):
        inside = {way(k[j]) for j in range(a + 1, b)} - {None}
        if own in inside:
            to = own
        elif inside:
            before = next((way(k[j]) for j in range(a - 1, -1, -1) if way(k[j])), sos)
            to = before if before != own else own
        else:
            continue
        for q in (a, b):
            k[q] = to
            q += 1
            while q < n and given[seq[q]] == "NSM":
                k[q] = to
                q += 1
    j = 0
    while j < n:                                                      # N1, N2: what has no way of its own goes with its neighbours if they agree
        if way(k[j]) is None:
            e = j
            while e < n and way(k[e]) is None:
                e += 1
            a, b = way(k[j - 1]) if j else sos, way(k[e]) if e < n else eos
            k[j:e] = [a if a == b else own] * (e - j)
            j = e
        else:
            j += 1
    for j, i in enumerate(seq):                                       # I1, I2
        level[i] = lv + ((k[j] == "R") + 2 * (k[j] in ("AN", "EN")) if not lv & 1 else int(k[j] in ("L", "EN", "AN")))


def order(text: str, rtl: bool | None = None) -> list[int]:
    """The index of each character as they stand from the left to the right on one line (L2). The invisible ones are left out."""
    _, level = levels(text, rtl)
    got = [i for i in range(len(text)) if kind(text[i]) not in EMBEDS]
    for lv in range(max((level[i] for i in got), default=0), 0, -1):
        j = 0
        while j < len(got):
            if level[got[j]] >= lv:
                e = j
                while e < len(got) and level[got[e]] >= lv:
                    e += 1
                got[j:e] = got[j:e][::-1]
                j = e
            else:
                j += 1
    return [i for i in got if kind(text[i]) not in ISOLATES and kind(text[i]) != "PDI"]


def seen(text: str, rtl: bool | None = None) -> str:
    """The line as it stands on the paper, from the left to the right, brackets turned as they are drawn (L4)."""
    _, level = levels(text, rtl)
    return "".join(MIRROR.get(text[i], text[i]) if level[i] & 1 else text[i] for i in order(text, rtl))


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.argv[1:] or ["الطاقة 0.662 MeV", "درجة الحرارة -5", "الخيار --check يفحص", "(انظر الشكل 3)"]:
        print(line, "\n  in an Arabic paragraph, from the left:  ", seen(line, True))
