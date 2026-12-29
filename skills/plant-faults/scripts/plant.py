"""Would your tests notice? Plants known faults in a copy of the project, one at a time, and says which checks caught them.

    python plant.py --suggest src/units.py -n 20 > faults.json          small faults that a hand could make, to be read and chosen from
    python plant.py faults.json --check "python tests/test_units.py"    plant each one in a copy, run the check, take it out again
    ... --check "..." --check "..."      several checks, tried in this order until one of them fails
    ... --workers 2                      how many copies at once (2); the checks run at low priority
    ... --git                            make the copy a Git repository with everything committed (for a check that asks Git what has changed)
    ... --out results.json

faults.json is a list of {"file": "src/units.py", "before": "x * 1e9", "after": "x * 1e-9", "why": "wrong power of ten"}. «before» must stand in the file exactly
once; if it does not, add "line". The project itself is never touched: all of it happens in a temporary copy."""
from __future__ import annotations

import argparse
import ast
import concurrent.futures
import copy
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".pytest_cache"}
WINDOWS = os.name == "nt"


# ------------------------------------------------------------------ a copy, and a command in it
def list_files(root: Path) -> list[Path]:
    if (root / ".git").exists():
        r = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard"], capture_output=True)
        if r.returncode == 0:
            return [p for p in (root / x for x in r.stdout.decode("utf-8", "replace").splitlines() if x) if p.is_file()]
    return [Path(d) / n for d, dirs, names in os.walk(root) if not SKIP & set(Path(d).relative_to(root).parts) for n in names]


def make_copy(root: Path, into: Path, git: bool) -> Path:
    at = into / root.name
    for p in list_files(root):
        q = at / p.relative_to(root)
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, q)
    if git:
        me = ["git", "-C", str(at), "-c", "user.name=plant", "-c", "user.email=plant@example.com", "-c", "core.autocrlf=false"]
        for a in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "as it was"]):
            subprocess.run(me + a, capture_output=True, check=True)
    return at


def run(command: str, at: Path, seconds: float) -> tuple[int | None, float, str]:
    """(exit code, or None if it did not end in time; how long it took; the last lines it said)."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}      # an old .pyc of the same size and second would hide the fault
    if command.startswith("python "):
        command = '"%s" %s' % (sys.executable, command[7:])
    start = time.perf_counter()
    more = {"creationflags": 0x4000 | 0x200} if WINDOWS else {"start_new_session": True, "preexec_fn": lambda: os.nice(10)}
    p = subprocess.Popen(command, shell=True, cwd=at, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **more)
    try:
        out, _ = p.communicate(timeout=seconds)
        code = p.returncode
    except subprocess.TimeoutExpired:
        if WINDOWS:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, 9)
        out, _ = p.communicate()
        code = None
    said = [x for x in out.decode("utf-8", "replace").splitlines() if x.strip()]
    return code, time.perf_counter() - start, " / ".join(x.strip() for x in said[-3:])[-300:]


# ------------------------------------------------------------------ the faults
def place(fault: dict, root: Path) -> tuple[Path, str, str]:
    """(the file, its text, its text with the fault), or ValueError that says what is wrong with the fault itself."""
    p = root / fault["file"]
    if not p.is_file():
        raise ValueError("no such file: %s" % fault["file"])
    text, before, after = p.read_bytes().decode("utf-8"), fault["before"], fault["after"]
    if before == after:
        raise ValueError("before and after are the same")
    if fault.get("line"):
        lines = text.split("\n")
        n = fault["line"] - 1
        if n >= len(lines) or lines[n].count(before) != 1:
            raise ValueError("line %d of %s does not hold it exactly once" % (fault["line"], fault["file"]))
        lines[n] = lines[n].replace(before, after)
        new = "\n".join(lines)
    else:
        if text.count(before) != 1:
            raise ValueError("«before» stands %d times in %s, not once" % (text.count(before), fault["file"]))
        new = text.replace(before, after)
    if p.suffix in (".py", ".pyw"):
        try:
            compile(new, str(p), "exec")
        except SyntaxError as e:
            raise ValueError("this is a syntax error, which every check finds: %s" % e.msg) from None
    return p, text, new


def suggest(p: Path, root: Path, most: int, seed: int) -> list[dict]:
    """Small slips in the code of one Python file, spread over its functions."""
    text = p.read_text(encoding="utf-8")
    tree, lines = ast.parse(text), text.split("\n")
    compare = {ast.Lt: ("<", "<=", "off by one at the edge"), ast.LtE: ("<=", "<", "off by one at the edge"), ast.Gt: (">", ">=", "off by one at the edge"), ast.GtE: (">=", ">", "off by one at the edge"),
               ast.Eq: ("==", "!=", "the test is turned round"), ast.NotEq: ("!=", "==", "the test is turned round"), ast.In: (" in ", " not in ", "the test is turned round")}
    count = {ast.Add: ("+", "-", "a sign"), ast.Sub: ("-", "+", "a sign"), ast.Mult: ("*", "/", "multiplied in place of divided"), ast.Div: ("/", "*", "divided in place of multiplied"), ast.FloorDiv: ("//", "/", "no longer a whole number")}
    out: dict[str, list[dict]] = {}

    def slip(node: ast.AST, a: int, b: int, new: str, why: str, where: str) -> None:
        """Characters a to b of the node's line become new."""
        n = node.lineno - 1
        raw = lines[n].encode("utf-8")
        old, now = raw.decode("utf-8"), (raw[:a] + new.encode("utf-8") + raw[b:]).decode("utf-8", "replace")
        if old != now:
            out.setdefault(where, []).append({"file": p.relative_to(root).as_posix(), "line": n + 1, "before": old.strip(), "after": now.strip(), "why": why})

    def between(left: ast.AST, right: ast.AST, old: str, new: str, why: str, where: str) -> None:
        if left.end_lineno == right.lineno:
            gap = lines[left.end_lineno - 1].encode("utf-8")[left.end_col_offset:right.col_offset].decode("utf-8")
            if gap.count(old) == 1 and gap.replace(old, "").strip(" ()") == "":
                i = left.end_col_offset + len(gap[:gap.index(old)].encode("utf-8"))
                n = copy.copy(left)
                n.lineno = left.end_lineno
                slip(n, i, i + len(old.encode("utf-8")), new, why, where)

    def walk(node: ast.AST, where: str) -> None:
        body = getattr(node, "body", None)
        said = body[0] if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) else None
        for x in ast.iter_child_nodes(node):
            if x is said or isinstance(x, (ast.Import, ast.ImportFrom)) or isinstance(x, ast.If) and "__main__" in ast.dump(x.test) or getattr(x, "lineno", 1) != getattr(x, "end_lineno", 1) and isinstance(x, ast.JoinedStr):
                continue
            here = "%s.%s" % (where, x.name) if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else where
            if isinstance(x, ast.Compare) and len(x.ops) == 1 and type(x.ops[0]) in compare:
                between(x.left, x.comparators[0], *compare[type(x.ops[0])], here)
            elif isinstance(x, ast.BinOp) and type(x.op) in count and not any(isinstance(y, ast.JoinedStr) or isinstance(getattr(y, "value", None), (str, bytes)) for y in (x.left, x.right)):
                between(x.left, x.right, *count[type(x.op)], here)
            elif isinstance(x, ast.BoolOp) and len(x.values) == 2:
                between(x.values[0], x.values[1], *(("and", "or") if isinstance(x.op, ast.And) else ("or", "and")), "one condition in place of both", here)
            elif isinstance(x, ast.UnaryOp) and isinstance(x.op, ast.Not):
                slip(x, x.col_offset, x.col_offset + 4, "", "a «not» was lost", here)
            elif isinstance(x, ast.Constant) and type(x.value) is bool:
                slip(x, x.col_offset, x.end_col_offset, str(not x.value), "a switch the other way", here)
            elif isinstance(x, ast.Constant) and type(x.value) in (int, float) and x.lineno == x.end_lineno:
                old = lines[x.lineno - 1].encode("utf-8")[x.col_offset:x.end_col_offset].decode("utf-8")
                new = re.sub(r"[eE]-", "e", old) if re.search(r"[eE]-", old) else re.sub(r"[eE]\+?(?=\d)", "e-", old) if re.search(r"[eE]", old) else str(x.value + 1) if type(x.value) is int else repr(x.value * 10)
                slip(x, x.col_offset, x.end_col_offset, new, "wrong power of ten" if "e" in old.lower() else "a number", here)
            elif isinstance(x, ast.Return) and x.value is not None and x.lineno == x.end_lineno and not isinstance(x.value, ast.Constant):
                slip(x, x.col_offset, x.end_col_offset, "return None", "the result is forgotten", here)
            elif isinstance(x, ast.Expr) and isinstance(x.value, ast.Call) and x.lineno == x.end_lineno:
                slip(x, x.col_offset, x.end_col_offset, "pass", "a step is left out", here)
            elif isinstance(x, ast.Call) and len(x.args) >= 2 and all(isinstance(a, ast.Name) for a in x.args[:2]) and x.args[0].lineno == x.args[1].lineno and x.args[0].id != x.args[1].id:
                a, b = x.args[:2]
                slip(a, a.col_offset, b.end_col_offset, "%s, %s" % (b.id, a.id), "two arguments change places", here)
            walk(x, here)
    walk(tree, "")
    r, chosen = random.Random(seed), []
    for group in out.values():
        r.shuffle(group)
    while len(chosen) < most and any(out.values()):                   # one from each function in turn
        for where in list(out):
            while out[where] and len(chosen) < most:
                f = out[where].pop()
                try:
                    place(f, root)
                except ValueError:
                    continue
                chosen.append(f)
                break
    return chosen


# ------------------------------------------------------------------ the trial
def trial(root: Path, faults: list[dict], checks: list[str], workers: int = 2, git: bool = False, say=lambda s: None) -> dict:
    """{ok, base, results: [{…fault, caught_by, said}], caught, missed, unfit}"""
    with tempfile.TemporaryDirectory(prefix="plant_", ignore_cleanup_errors=True) as t:
        first = make_copy(root, Path(t) / "0", git)
        limits, base = [], []
        for c in checks:                                              # a check that fails by itself proves nothing
            code, took, said = run(c, first, 900)
            base.append({"check": c, "seconds": round(took, 1), "exit": code})
            if code != 0:
                return {"ok": False, "base": base, "error": "this check fails without any fault: %s\n  %s" % (c, said)}
            limits.append(3 * took + 10)
            say("without a fault it passes in %.1f s: %s" % (took, c))
        ready, unfit = [], []
        for f in faults:
            try:
                place(f, first)
                ready.append(f)
            except ValueError as e:
                unfit.append({**f, "error": str(e)})
        copies = [first] + [make_copy(root, Path(t) / str(i), git) for i in range(1, min(workers, len(ready)))]
        lock, done = threading.Lock(), [0]

        def one(f: dict) -> dict:
            with lock:
                at = copies.pop()
            p, old, new = place(f, at)
            try:
                p.write_bytes(new.encode("utf-8"))
                got = {**f, "caught_by": None, "said": ""}
                for c, limit in zip(checks, limits):
                    code, _, said = run(c, at, limit)
                    if code != 0:
                        got.update(caught_by=c, said=said if code is not None else "it did not end in time")
                        break
            finally:
                p.write_bytes(old.encode("utf-8"))
                if git:
                    subprocess.run(["git", "-C", str(at), "checkout", "-q", "--", "."], capture_output=True)
            with lock:
                copies.append(at)
                done[0] += 1
                say("%d/%d %s  %s:%s  %s" % (done[0], len(ready), "caught" if got["caught_by"] else "MISSED", f["file"], f.get("line", ""), f.get("why", "")))
            return got
        with concurrent.futures.ThreadPoolExecutor(max(1, len(copies))) as pool:
            results = list(pool.map(one, ready))
    return {"ok": True, "base": base, "results": results, "caught": sum(bool(r["caught_by"]) for r in results), "missed": [r for r in results if not r["caught_by"]], "unfit": unfit}


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("faults", nargs="?", type=Path)
    a.add_argument("--check", action="append", default=[], metavar="COMMAND")
    a.add_argument("--root", type=Path, default=Path("."))
    a.add_argument("--workers", type=int, default=2)
    a.add_argument("--git", action="store_true")
    a.add_argument("--out", type=Path)
    a.add_argument("--suggest", type=Path, metavar="FILE.py")
    a.add_argument("-n", type=int, default=20)
    a.add_argument("--seed", type=int, default=1)
    o = a.parse_args()
    root = o.root.resolve()
    if o.suggest:
        p = o.suggest if o.suggest.is_absolute() else root / o.suggest
        print(json.dumps(suggest(p.resolve(), root, o.n, o.seed), ensure_ascii=False, indent=1))
        return 0
    if not (o.faults and o.check):
        a.print_help()
        return 2
    r = trial(root, json.loads(o.faults.read_text(encoding="utf-8-sig")), o.check, o.workers, o.git, lambda s: print(s, file=sys.stderr, flush=True))
    if o.out:
        o.out.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    if not r["ok"]:
        print(r["error"])
        return 2
    n = len(r["results"])
    print("\n%d of %d faults were caught%s." % (r["caught"], n, " (%d %%)" % round(100 * r["caught"] / n) if n else ""))
    for f in r["missed"]:
        print("\nMISSED  %s%s  %s\n   was  %s\n   now  %s" % (f["file"], ":%d" % f["line"] if f.get("line") else "", f.get("why", ""), f["before"], f["after"]))
    for f in r["unfit"]:
        print("\nNOT TRIED  %s: %s" % (f["file"], f["error"]))
    return 1 if r["missed"] else 0


if __name__ == "__main__":
    sys.exit(main())
