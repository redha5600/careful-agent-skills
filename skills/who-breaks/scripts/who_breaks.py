"""Who breaks if this file changes? The tree of a project, read from its own code.

    python who_breaks.py FILE             who uses it and how, who is further away, and which tests to run
    python who_breaks.py FILE:NAME        only those that use this function, class or constant of it
    python who_breaks.py --tree           writes TREE.md: every file, what it is, who uses it, which test guards it
    python who_breaks.py --check          is TREE.md still true? and what is wrong in the building itself
    ... --root FOLDER                     another project (otherwise: the one around FILE, or around this folder)
    ... --json                            the same answer for a program

Python, and JavaScript/TypeScript by their import lines. The code is only read: nothing is run, nothing is installed."""
from __future__ import annotations

import argparse
import ast
import difflib
import json
import os
import re
import subprocess
import sys
import warnings
from collections import defaultdict
from pathlib import Path

TREE = "TREE.md"
PY = {".py", ".pyw"}
JS = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts"}
CALLERS = {".cmd", ".bat", ".ps1", ".sh", ".yml", ".yaml", ".toml", ".cfg", ".html", ".vbs"}      # they start or load others by name
SKIP = {".git", ".hg", "node_modules", "__pycache__", ".venv", "venv", "env", "site-packages", "vendor", "dist", "build", ".tox", ".mypy_cache", ".pytest_cache"}
NAMED = re.compile(r"[\w\-.][\w\-./\\ ]*\.(?:pyw?|m?[jt]sx?|c[jt]s|json|html?|css|ps1|cmd|bat|sh|toml|ya?ml|csv|txt|svg|md)\b")
JS_NOW = re.compile(r"""(?:^|[;\n}])\s*(?:import|export)\b(?:[^'"();]*?\bfrom\b)?\s*['"]([^'"\n]+)['"]|\brequire\(\s*['"]([^'"\n]+)['"]\s*\)""")
JS_LATER = re.compile(r"""\bimport\(\s*['"]([^'"\n]+)['"]\s*\)""")
TEST = re.compile(r"(^|/)(tests?|__tests__)/|(^|/)(test_[^/]*|[^/]*_test)\.pyw?$|\.(test|spec)\.\w+$")


class File:
    """One file of the project: what it is, what it needs, and who needs it."""

    def __init__(self, path: Path, root: Path):
        self.path, self.rel, self.suffix = path, path.relative_to(root).as_posix(), path.suffix.lower()
        self.purpose = ""
        self.started = False                                          # it can be started by itself
        self.defines: set[str] | None = None                          # the names at its top level; None: cannot be known
        self.now: dict[File, set[str]] = {}                           # needed when it is loaded: {file: the names taken from it}
        self.later: dict[File, set[str]] = {}                         # needed when one of its functions runs
        self.named: dict[File, set[str]] = {}                         # called by its file name, in a text
        self.users: dict[File, str] = {}                              # {file: "now" | "later" | "named"}
        self.lost: list[tuple[int, str]] = []                         # imports that lead nowhere: (line, what)
        self.test = bool(TEST.search(self.rel)) and self.suffix in PY | JS

    @property
    def code(self) -> bool:
        return self.suffix in PY | JS

    def takes(self, other: File) -> set[str]:
        return self.now.get(other, set()) | self.later.get(other, set())

    def __repr__(self):
        return self.rel


# ------------------------------------------------------------------ the files
def find_root(start: Path) -> Path:
    """The project around a file or a folder: the nearest folder above it that Git or a build file marks."""
    start = start.resolve()
    here = start if start.is_dir() else start.parent
    for d in (here, *here.parents):
        if any((d / x).exists() for x in (".git", "pyproject.toml", "setup.py", "package.json")):
            return d
    return here


def list_files(root: Path) -> list[Path]:
    """What belongs to the project: Git's own list if there is one, else every file but the made and the borrowed."""
    if (root / ".git").exists():
        r = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard"], capture_output=True)
        if r.returncode == 0:
            got = [root / x for x in r.stdout.decode("utf-8", "replace").splitlines() if x]
            return [p for p in got if not SKIP & set(p.relative_to(root).parts) and p.is_file()]
    out = []
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP and not x.startswith(".") or x == ".github"]
        out += [Path(d) / n for n in names]
    return out


def first_sentence(text: str, most: int = 140) -> str:
    s = " ".join(text.strip().split("\n\n")[0].split())
    m = re.match(r"(.{8,}?[.!?])(\s|$)", s)
    s = (m.group(1) if m else s).rstrip(". ")
    return s if len(s) <= most else s[:most].rsplit(" ", 1)[0] + "…"


class Project:
    """All the files, and the lines between them."""

    def __init__(self, root: Path):
        self.root = root
        self.files = {p: File(p, root) for p in list_files(root)}
        self.by_name: dict[str, list[File]] = defaultdict(list)
        for f in self.files.values():
            self.by_name[f.path.name].append(f)
        for f in self.files.values():
            if f.suffix in PY:
                self.read_python(f)
            elif f.suffix in JS:
                self.read_js(f)
            elif f.suffix in CALLERS or f.path.name in ("package.json", "Makefile", "Dockerfile"):
                self.read_caller(f)
        for f in self.files.values():
            for kind in ("named", "later", "now"):                    # the strongest line is the one that is kept
                for other in getattr(f, kind):
                    other.users[f] = kind
        for f in self.files.values():
            self.find_lost(f)

    # -------------------------------------------------------------- where an import leads
    def module(self, dotted: str, near: File) -> File | None:
        """The file of «a.b». Python looks in the folder of the program that was started, or in the folder that holds the package."""
        tail = dotted.replace(".", "/")
        d, places = near.path.parent, []
        while (d / "__init__.py") in self.files and d != self.root:   # inside a package its own folder is not looked in
            d = d.parent
        while True:
            places.append(d)
            if d == self.root:
                break
            d = d.parent
        for d in places + [self.root / "src"]:
            for end in (".py", ".pyw", "/__init__.py"):
                if (d / (tail + end)) in self.files:
                    return self.files[d / (tail + end)]
        if dotted.split(".")[0] in sys.stdlib_module_names:
            return None
        last = tail.split("/")[-1]                                    # a folder added to sys.path by hand: the only file in the project with such an end
        got = [f for f in self.by_name[last + ".py"] + (self.by_name["__init__.py"] if "/" in tail or not self.by_name[last + ".py"] else [])
               if ("/" + f.rel).endswith(("/%s.py" % tail, "/%s/__init__.py" % tail))]
        return got[0] if len(got) == 1 else None

    def beside(self, folder: Path, dotted: str) -> File | None:
        """The file of a relative import: «from .a import b»."""
        at = folder.joinpath(*dotted.split(".")) if dotted else folder
        for p in ([at.with_name(at.name + ".py"), at.with_name(at.name + ".pyw")] if dotted else []) + [at / "__init__.py"]:
            if p in self.files:
                return self.files[p]
        return None

    # -------------------------------------------------------------- Python
    def read_python(self, f: File) -> None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(f.path.read_bytes())
        except (SyntaxError, ValueError, OSError):
            return
        f.purpose = first_sentence(ast.get_docstring(tree) or "")
        f.started = f.suffix == ".pyw" or any(isinstance(x, ast.If) and "'__main__'" in ast.dump(x.test) or isinstance(x, (ast.For, ast.While))
                                              or isinstance(x, ast.Expr) and isinstance(x.value, ast.Call) and "print" in ast.dump(x.value.func) for x in tree.body)
        f.defines = top_names(tree)
        alias: dict[str, File] = {}                                   # the name a module goes by in this file

        def line(into: dict, other: File | None, *names: str) -> None:
            if other is not None and other is not f:
                into.setdefault(other, set()).update(names)

        def folders_of(other: File | None, into: dict) -> None:       # to load a.b.c is to load a and a.b before it
            d = other.path.parent if other else None
            while d and d != self.root and (d / "__init__.py") in self.files:
                line(into, self.files[d / "__init__.py"])
                d = d.parent

        def take(x: ast.Import | ast.ImportFrom, into: dict) -> None:
            if isinstance(x, ast.Import):
                for a in x.names:
                    other = self.module(a.name, f)
                    line(into, other)
                    folders_of(other, into)
                    if other and (a.asname or "." not in a.name):
                        alias[a.asname or a.name] = other
                return
            if x.level:
                folder = f.path.parent
                for _ in range(x.level - 1):
                    folder = folder.parent
                find = lambda dotted: self.beside(folder, dotted)
            else:
                folder, find = None, lambda dotted: self.module(dotted, f)
            base = find(x.module or "")
            if base is None and x.level and x.module and not optional(x):
                f.lost.append((x.lineno, "%s%s: no such file" % ("." * x.level, x.module)))
            for a in x.names:
                part = find("%s.%s" % (x.module, a.name) if x.module else a.name) if a.name != "*" else None
                if part is not None and not (base and base is not f and base.defines and a.name in base.defines):
                    line(into, part)
                    line(into, base)
                    folders_of(part, into)
                    alias[a.asname or a.name] = part
                elif base is not None:
                    line(into, base, a.name)
                    folders_of(base, into)

        guarded = {id(y) for x in ast.walk(tree) if isinstance(x, ast.Try) for y in ast.walk(x)}
        optional = lambda x: id(x) in guarded
        said = {id(x.body[0].value) for x in ast.walk(tree)          # an explanation speaks of files, it does not use them
                if isinstance(x, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and x.body and isinstance(x.body[0], ast.Expr)}
        texts, by_name = [], False
        stack = [(x, f.now) for x in reversed(tree.body)]
        while stack:
            x, into = stack.pop()
            if isinstance(x, (ast.Import, ast.ImportFrom)):
                take(x, into)
                continue
            if isinstance(x, ast.Constant) and isinstance(x.value, str) and id(x) not in said and len(x.value) < 4000:
                texts.append(x.value)
            by_name = by_name or isinstance(x, ast.Attribute) and x.attr in ("import_module", "run_module") or isinstance(x, ast.Name) and x.id in ("__import__", "import_module")
            waits = isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) or isinstance(x, ast.If) and "TYPE_CHECKING" in ast.dump(x.test)
            stack += [(y, f.later if waits else into) for y in reversed(list(ast.iter_child_nodes(x)))]
        for name, attr, given in attributes(tree, set(alias)):        # module.name, wherever it stands in the file
            other = alias[name]
            (f.now if other in f.now else f.later).setdefault(other, set()).add(attr)
            if given and other.defines is not None:
                other.defines.add(attr)                               # put into it from outside
        self.read_texts(f, texts, modules=by_name or any(t == "-m" for t in texts))
        for other in f.now:
            f.later.pop(other, None) if other in f.later and f.now[other].update(f.later[other]) is None else None

    def find_lost(self, f: File) -> None:
        """Names taken from a file of the project that are not in it (any more)."""
        for other, names in {**f.later, **f.now}.items():
            if other.suffix not in PY or other.defines is None or f.suffix not in PY:
                continue
            inside = {p.stem for p in self.files if p.parent == other.path.parent} | {p.parent.name for p in self.files if p.name == "__init__.py"} if other.path.name == "__init__.py" else set()
            for n in sorted(names - other.defines - inside - {"*"}):
                if not n.startswith("__"):
                    f.lost.append((0, "%s has no «%s»" % (other.rel, n)))

    # -------------------------------------------------------------- the rest
    def read_js(self, f: File) -> None:
        text = f.path.read_text(encoding="utf-8", errors="replace")
        m = re.match(r"\s*(?:#![^\n]*\n)?\s*(?:/\*+\s*(.*?)\*/|((?://[^\n]*\n)+))", text, re.S)
        f.purpose = first_sentence(re.sub(r"(?m)^\s*(\*|//)\s?", "", m.group(1) or m.group(2))) if m else ""
        f.started = text.startswith("#!") or "require.main === module" in text or not re.search(r"(?m)^\s*export\b|\bexports\b", text)
        text = re.sub(r"/\*.*?\*/|(?m:^\s*//[^\n]*$)", "", text, flags=re.S)

        def leads(to: str) -> File | None:
            starts = [f.path.parent / to] if to.startswith(".") else [self.root / "src" / to[2:], self.root / to[2:]] if to[:2] in ("@/", "~/") else []
            for at in starts:
                at = Path(os.path.normpath(at))
                ends = [at] + [at.with_name(at.name + e) for e in (*sorted(JS), ".json")] + [at / ("index" + e) for e in sorted(JS)] + [at.with_suffix(e) for e in (".ts", ".tsx") if at.suffix in (".js", ".jsx")]
                for p in ends:
                    if p in self.files:
                        return self.files[p]
            return None
        for rx, into in ((JS_NOW, f.now), (JS_LATER, f.later)):
            for m in rx.finditer(text):
                to = next(g for g in m.groups() if g)
                other = leads(to)
                if other is not None and other is not f:
                    into.setdefault(other, set())
                elif other is None and to.startswith("."):
                    f.lost.append((0, "%s: no such file" % to))
        self.read_texts(f, re.findall(r"""['"`]([^'"`\n]{3,300})['"`]""", text))

    def read_caller(self, f: File) -> None:
        text = f.path.read_text(encoding="utf-8-sig", errors="replace")[:300_000]
        m = re.search(r"(?mi)^\s*(?:rem|::|#(?!!))\s+(.{12,})$", text) if f.suffix != ".html" else re.search(r"<title>(.+?)</title>", text)
        f.purpose = first_sentence(m.group(1)) if m else ""
        f.started = f.suffix in (".cmd", ".bat", ".sh", ".vbs")
        text = re.sub(r"(?mi)^\s*(?:rem|::|#).*$", "", text)
        self.read_texts(f, [text], modules=True)
        for dotted in re.findall(r"""['"]([A-Za-z_][\w.]*):[A-Za-z_]\w*['"]""", text):       # an entry point: "package.module:function"
            other = self.module(dotted, f)
            if other is not None:
                f.named.setdefault(other, set())

    def read_texts(self, f: File, texts: list[str], modules: bool = False) -> None:
        """Other files that are called by their name: subprocess, a list of pages, a .cmd, a workflow."""
        for t in texts:
            for name in NAMED.findall(t):
                name = name.replace("\\", "/").strip()
                got = [x for x in self.by_name.get(name.split("/")[-1], self.by_name.get(name.split(" ")[-1], ())) if x is not f]
                near = [x for x in got if ("/" + x.rel).endswith("/" + name.lstrip("./"))] or got
                if len(near) > 1:                                     # the one that shares the most folders with this file
                    near = sorted(near, key=lambda x: -len(os.path.commonpath([x.path, f.path])))[:1]
                for x in near:
                    if x not in f.now and x not in f.later:
                        f.named.setdefault(x, set())
            if modules:
                for dotted in re.findall(r"(?:^|-m\s+)([A-Za-z_][\w.]*)(?=\s|$)", t):
                    x = self.module(dotted, f) if "." in dotted or "-m" in t or t == dotted else None
                    for y in (x, self.files.get(x.path.with_name("__main__.py")) if x and x.path.name == "__init__.py" else None):
                        if y is not None and y is not f and y not in f.now and y not in f.later:
                            f.named.setdefault(y, set())

    # -------------------------------------------------------------- what follows from it
    def loaded_with(self, f: File) -> set[File]:
        """Everything that is loaded when this file is loaded."""
        out, row = set(), list(f.now)
        while row:
            x = row.pop()
            if x not in out:
                out.add(x)
                row += x.now
        return out

    def reach(self, f: File, first: list[File] | None = None) -> dict[File, int]:
        """Who may break when it changes, and how many steps away. A package's __init__ that needs it only inside a function does not
        carry it to those that merely pass through the package to reach another file."""
        out: dict[File, int] = {}
        loads: set[File] = set()                                      # those for which it is loaded at the very start
        row, far = [(u, f in u.now) for u in (first if first is not None else f.users)], 1
        while row:
            after = []
            for u, at_once in row:
                if u is f or u in out and (not at_once or u in loads):
                    continue
                out.setdefault(u, far)
                if at_once:
                    loads.add(u)
                for w in u.users:
                    if at_once or u.path.name != "__init__.py" or w.takes(u) or w in u.named:
                        after.append((w, at_once and u in w.now))
            row, far = after, far + 1
        return out

    def tests_of(self, f: File, far: dict[File, int] | None = None) -> list[File]:
        """The tests that pass through it, the nearest first; and if none does, the one that carries its name."""
        far = self.reach(f) if far is None else far
        got = sorted((x for x in far if x.test), key=lambda x: (far[x], x.rel))
        return got or [x for x in self.files.values() if x.test and re.sub(r"^test_|_test$|\.(test|spec)$", "", x.path.stem) == f.path.stem and x is not f]

    def command(self, test: File) -> str:
        at = '"%s"' % test.rel if " " in test.rel else test.rel
        if test.suffix in JS:
            return "npm test -- " + at if (self.root / "package.json").exists() else "node --test " + at
        text = test.path.read_text(encoding="utf-8", errors="replace")
        if test.started:
            return "python " + at
        return "python -m unittest " + at if "unittest" in text and "import pytest" not in text else "python -m pytest " + at

    def twins(self, f: File) -> list[tuple[File, int]]:
        """The same file kept twice: what is mended in one stays broken in the other."""
        out = []
        for x in self.by_name[f.path.name]:
            if x is not f and f.code and f.path.name not in ("__init__.py", "index.js", "index.ts") and min(x.path.stat().st_size, f.path.stat().st_size) > 400:
                a, b = (p.path.read_text(encoding="utf-8", errors="replace").splitlines() for p in (f, x))
                like = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
                if like > 0.6:
                    out.append((x, round(100 * like)))
        return out

    def circles(self) -> list[list[File]]:
        """Files that need names from each other while they are being loaded: the one asked for first finds the other half made."""
        needs = lambda x: [y for y, names in x.now.items() if names or y.path.name != "__init__.py"]
        index, low, on, stack, out = {}, {}, set(), [], []
        for start in self.files.values():                             # Tarjan's way, with a list in place of recursion
            if start in index or not start.now:
                continue
            index[start] = low[start] = len(index)
            stack.append(start)
            on.add(start)
            work = [(start, iter(needs(start)))]
            while work:
                x, more = work[-1]
                y = next(more, None)
                if y is not None:
                    if y not in index:
                        index[y] = low[y] = len(index)
                        stack.append(y)
                        on.add(y)
                        work.append((y, iter(needs(y))))
                    elif y in on:
                        low[x] = min(low[x], index[y])
                    continue
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[x])
                if low[x] == index[x]:
                    ring = []
                    while not ring or ring[-1] is not x:
                        ring.append(stack.pop())
                        on.discard(ring[-1])
                    if len(ring) > 1 and any(b.defines and names & b.defines and b in ring for a in ring for b, names in a.now.items() if names):
                        out.append(sorted(ring, key=lambda q: q.rel))
        return out

    def faults(self) -> list[str]:
        """What is wrong in the building, where no single file is wrong."""
        alone = defaultdict(list)
        out = ["circle: " + " → ".join(x.rel for x in ring) + " need each other while loading" for ring in self.circles()]
        for f in sorted(self.files.values(), key=lambda x: x.rel):
            out += ["lost: %s%s asks for something that is not there: %s" % (f.rel, ":%d" % n if n else "", what) for n, what in f.lost]
            if f.suffix in PY and f.path.stem in sys.stdlib_module_names and "/" not in f.rel.replace("src/", "", 1) and not f.path.stem.startswith("__"):
                out.append("shadow: %s has the name of a module of Python itself; «import %s» may find either" % (f.rel, f.path.stem))
            if f.code and not (f.users or f.started or f.test) and not f.path.name.startswith(("__", "index.", "setup.", "conftest")) and ".config." not in f.path.name and f.defines != set():
                alone[f.path.name].append(f.rel)
        for name, got in sorted(alone.items()):                       # page.py in every folder: something loads them by a rule, not by a name
            out += ["alone: nobody uses %s, and it cannot be started" % x for x in got] if len(got) < 3 else ["rule: %d files are called %s and nobody names them: something must load them by that rule" % (len(got), name)]
        return out


def top_names(tree: ast.Module) -> set[str] | None:
    """The names a file gives to others, or None if they are made while it runs."""
    out: set[str] = set()
    for x in ast.walk(tree):
        if isinstance(x, ast.Global):
            out.update(x.names)
        elif isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id in ("globals", "exec", "vars"):
            return None
    stack = list(tree.body)
    while stack:
        x = stack.pop()
        if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if x.name == "__getattr__":
                return None
            out.add(x.name)
            continue
        if isinstance(x, (ast.Import, ast.ImportFrom)):
            if any(a.name == "*" for a in x.names):
                return None
            out.update(a.asname or a.name.split(".")[0] for a in x.names)
            continue
        out.update(y.id for y in ([x] if isinstance(x, ast.Name) else ()) if isinstance(y.ctx, ast.Store))
        stack += [y for y in ast.iter_child_nodes(x) if not isinstance(y, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp))]
    return out


def attributes(tree: ast.Module, modules: set[str]) -> list[tuple[str, str, bool]]:
    """Every «module.name» as (module, name, is it given to it). A variable or an argument that carries the module's name in some function is not the module."""
    out = []

    def bound(scope: ast.AST) -> tuple[set[str], set[str]]:
        """The names that a function binds itself: (by an import, in any other way)."""
        a = getattr(scope, "args", None)
        by_import, other = set(), {x.arg for x in (*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg) if x} if a else set()
        stack = list(ast.iter_child_nodes(scope))
        while stack:
            x = stack.pop()
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                other.add(x.name)
                continue
            if isinstance(x, (ast.Import, ast.ImportFrom)):
                by_import.update(y.asname or y.name.split(".")[0] for y in x.names)
            elif isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                other.add(x.id)
            elif isinstance(x, ast.ExceptHandler) and x.name:
                other.add(x.name)
            if not isinstance(x, ast.Lambda):
                stack += ast.iter_child_nodes(x)
        return by_import, other

    def visit(node: ast.AST, hidden: set[str]) -> None:
        for x in ast.iter_child_nodes(node):
            under = hidden
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                by_import, other = bound(x)
                under = (hidden | other) - (by_import - other)
            elif isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id in modules and x.value.id not in hidden:
                out.append((x.value.id, x.attr, isinstance(x.ctx, ast.Store)))
            visit(x, under)
    visit(tree, bound(tree)[1])
    return out


# ------------------------------------------------------------------ to ask
HOW = {"now": "when it is loaded", "later": "inside a function", "named": "by its file name"}


def ask(p: Project, asked: str) -> dict:
    """{file, what, used_by: [(file, how, names)], further, tests, needs, twins}: what to know before the file is changed."""
    asked = asked.replace("\\", "/")
    drive = asked[:2] if re.match(r"[A-Za-z]:/", asked) else ""       # its colon does not part a file from a function
    asked, _, name = asked[len(drive):].partition(":")
    asked = drive + asked
    at = Path(asked)
    if at.is_absolute():
        got = [f for q, f in p.files.items() if q == at.resolve()]
    else:
        got = [f for f in p.files.values() if f.rel == asked.lstrip("./")] or [f for f in p.files.values() if ("/" + f.rel).endswith("/" + asked.lstrip("./"))]
    if len(got) != 1:
        names = sorted({f.path.name for f in p.files.values()})
        return {"ok": False, "asked": asked, "which": sorted(f.rel for f in got), "near": difflib.get_close_matches(asked.split("/")[-1], names, 4, 0.6)}
    f = got[0]
    if name and f.defines is not None and name not in f.defines:
        return {"ok": False, "asked": "%s:%s" % (f.rel, name), "which": [], "near": difflib.get_close_matches(name, sorted(f.defines), 4, 0.5)}
    users = [u for u in f.users if not name or name in u.takes(f) or "*" in u.takes(f)]
    far = p.reach(f, users)
    row = sorted((u for u in users if not u.test), key=lambda u: (("now", "later", "named").index(f.users[u]), u.rel))
    return {"ok": True, "file": f.rel + (":" + name if name else ""), "what": f.purpose,
            "used_by": [{"file": u.rel, "how": HOW[f.users[u]], "takes": sorted(u.takes(f) - {"*"})} for u in row],
            "further": sorted(x.rel for x, d in far.items() if d > 1 and x.code and not x.test),
            "tests": [p.command(t) for t in p.tests_of(f, far)], "needs": sorted(x.rel for x in {**f.now, **f.later, **f.named}),
            "twins": [{"file": x.rel, "alike": n} for x, n in p.twins(f)], "lost": [w for _, w in f.lost]}


def say(r: dict, most: int = 15) -> str:
    if not r["ok"]:
        if r["which"]:
            return "More than one file is called %s. Which one?\n" % r["asked"] + "\n".join("  " + x for x in r["which"])
        return "Not in this project: %s%s" % (r["asked"], "\nPerhaps: " + ", ".join(r["near"]) if r["near"] else "")
    out = [r["file"]] + (["  " + r["what"]] if r["what"] else [])

    def part(title: str, lines: list[str], none: str = "") -> None:
        if lines or none:
            out.extend(["", title + (" (%d)" % len(lines) if lines else "")] + ["  " + x for x in lines[:most] or [none]] + (["  … and %d more" % (len(lines) - most)] if len(lines) > most else []))
    part("Used by", ["%s  %s%s" % (u["file"], u["how"], ": " + ", ".join(u["takes"][:8]) + (" …" if len(u["takes"]) > 8 else "") if u["takes"] else "") for u in r["used_by"]], "nobody")
    part("Further away, through them", r["further"])
    part("Run after the change", r["tests"], "no test passes through it: try it by hand, or write one first")
    part("The same file is kept twice: mend both", ["%s  (%d%% alike)" % (x["file"], x["alike"]) for x in r["twins"]])
    part("Already broken in it", r["lost"])
    return "\n".join(out)


# ------------------------------------------------------------------ to write
def tree_text(p: Project) -> str:
    """No dates, no line counts: it changes when the building changes, not at every edit."""
    def names(files, most=3) -> str:
        got = sorted(files, key=lambda x: x.rel)
        return ", ".join("`%s`" % x.rel for x in got[:most]) + (" and %d more" % (len(got) - most) if len(got) > most else "")
    out = ["# The tree of %s" % p.root.name, "", "Written by `who_breaks.py --tree` from the code itself: do not edit it by hand.",
           "Before you change a file, ask `who_breaks.py FILE` who breaks and which tests to run.", "`←` who uses it · `✓` the test that passes through it", ""]
    shown = [f for f in p.files.values() if f.code or f.suffix in CALLERS and any(x.code for x in f.named) or f.suffix != ".md" and any(u.code and not u.test for u in f.users)]
    doors = [f for f in shown if f.started and not f.test and not any(u.code and not u.test for u in f.users)]
    groups: list[tuple[str, list[File]]] = [("What is started", doors)]
    folders = defaultdict(list)
    for f in shown:
        if f not in doors and not f.test:
            folders[f.path.parent.relative_to(p.root).as_posix()].append(f)
    groups += [("`%s/`" % d if d != "." else "In the first folder", folders[d]) for d in sorted(folders)]
    groups.append(("Tests", [f for f in shown if f.test]))
    for title, files in groups:
        if not files:
            continue
        out += ["## " + title, ""]
        for f in sorted(files, key=lambda x: (-len([u for u in x.users if not u.test]), x.rel)):
            if f.path.name == "__init__.py" and not f.purpose and not f.now:
                continue
            line = "- `%s`" % (f.rel if title in ("What is started", "Tests") else f.path.name) + (" — " + f.purpose if f.purpose else "")
            users = [u for u in f.users if not u.test]
            if users and not f.test:
                line += " ← " + names(users)
            if f.code and not f.test:
                tests = p.tests_of(f)
                line += " · ✓ " + names(tests, 2) if tests else " · **no test**"
            out.append(line)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def same_tree(a: str, b: str) -> bool:
    """All but the first line: it names the folder, and a clone may be called anything."""
    return a.split("\n", 1)[1:] == b.split("\n", 1)[1:]


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("file", nargs="?", metavar="FILE[:NAME]")
    a.add_argument("--tree", action="store_true")
    a.add_argument("--check", action="store_true")
    a.add_argument("--root", type=Path)
    a.add_argument("--json", action="store_true")
    o = a.parse_args()
    if not (o.file or o.tree or o.check):
        a.print_help()
        return 2
    first = Path((o.file or ".").rsplit(":", 1)[0] if o.file and not Path(o.file).exists() else o.file or ".")
    p = Project(o.root.resolve() if o.root else find_root(first if first.exists() else Path(".")))
    at = p.root / TREE
    if o.tree:
        text = tree_text(p)
        old = at.read_text(encoding="utf-8") if at.exists() else ""
        new = not same_tree(text, old)
        if new:
            at.write_text(text, encoding="utf-8", newline="\n")
        print("%s: %s (%d files read)" % (at, "written" if new else "already true", len([f for f in p.files.values() if f.code])))
        return 0
    if o.check:
        stale = at.exists() and not same_tree(at.read_text(encoding="utf-8"), tree_text(p))
        bad = p.faults()
        if o.json:
            print(json.dumps({"root": str(p.root), "stale": stale, "faults": bad}, ensure_ascii=False))
        else:
            print("\n".join((["stale: %s no longer fits the code; write it again with --tree" % TREE] if stale else []) + bad) or "The building is sound%s." % (", and %s is true" % TREE if at.exists() else ""))
        return 1 if stale or any(x.startswith(("lost", "circle")) for x in bad) else 0
    r = ask(p, o.file)
    print(json.dumps(r, ensure_ascii=False) if o.json else say(r))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
