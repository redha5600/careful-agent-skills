"""who_breaks.py on small projects whose answers are known."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "who-breaks" / "scripts" / "who_breaks.py"
sys.path.insert(0, str(SCRIPT.parent))
import who_breaks as W  # noqa: E402


def project(files: dict) -> Path:
    root = Path(tempfile.mkdtemp(prefix="wb_")).resolve()
    for name, text in {"pyproject.toml": "", **files}.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


LAB = {
    "lab/__init__.py": '"""A small laboratory."""\n',
    "lab/units.py": '"""One unit into another."""\ndef to_nm(x):\n    return x * 1e9\n\ndef to_ev(x):\n    return x / 1.6e-19\n',
    "lab/solve.py": '"""Solves it."""\nfrom .units import to_nm\n\ndef solve(x):\n    return to_nm(x)\n',
    "lab/report.py": "def report(x):\n    from lab import units\n    return units.to_ev(x)\n",
    "main.py": '"""The door."""\nfrom lab.solve import solve\nif __name__ == "__main__":\n    print(solve(1))\n',
    "tools/again.py": 'import subprocess, sys\nsubprocess.run([sys.executable, "main.py"])\nprint("done")\n',
    "tests/test_solve.py": "import unittest\nfrom lab.solve import solve\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        self.assertEqual(solve(1), 1e9)\n",
}


class Asking(unittest.TestCase):
    def setUp(self):
        self.p = W.Project(project(LAB))

    def ask(self, what):
        return W.ask(self.p, what)

    def test_who_uses_it_and_how(self):
        r = self.ask("lab/units.py")
        self.assertEqual([(u["file"], u["how"], u["takes"]) for u in r["used_by"]],
                         [("lab/solve.py", "when it is loaded", ["to_nm"]), ("lab/report.py", "inside a function", ["to_ev"])])
        self.assertEqual(r["further"], ["main.py", "tools/again.py"])
        self.assertEqual(r["what"], "One unit into another")

    def test_one_function_only(self):
        self.assertEqual([u["file"] for u in self.ask("units.py:to_nm")["used_by"]], ["lab/solve.py"])
        self.assertEqual([u["file"] for u in self.ask("units.py:to_ev")["used_by"]], ["lab/report.py"])
        self.assertEqual(self.ask("units.py:to_ev")["tests"], [])

    def test_a_whole_path_and_a_function(self):
        at = str(self.p.root / "lab" / "units.py")                    # on Windows its own colon stands after the letter of the drive
        self.assertEqual([u["file"] for u in self.ask(at + ":to_nm")["used_by"]], ["lab/solve.py"])
        self.assertEqual(self.ask(at)["file"], "lab/units.py")

    def test_the_tests_to_run(self):
        self.assertEqual(self.ask("units.py")["tests"], ["python -m unittest tests/test_solve.py"])

    def test_by_its_file_name(self):
        self.assertEqual([(u["file"], u["how"]) for u in self.ask("main.py")["used_by"]], [("tools/again.py", "by its file name")])

    def test_a_wrong_name_is_met_with_the_near_one(self):
        self.assertEqual(self.ask("unit.py")["near"][0], "units.py")
        self.assertEqual(self.ask("units.py:to_mn")["near"][0], "to_nm")

    def test_two_of_one_name(self):
        p = W.Project(project({**LAB, "old/units.py": LAB["lab/units.py"] + "# older\n" * 80}))
        self.assertEqual(W.ask(p, "units.py")["which"], ["lab/units.py", "old/units.py"])


class TheBuilding(unittest.TestCase):
    def faults(self, files):
        return W.Project(project(files)).faults()

    def test_a_sound_one(self):
        self.assertEqual(self.faults({**LAB, "lab/report.py": "", "lab/__init__.py": "from .units import to_ev\n"}), [])

    def test_a_renamed_function(self):
        got = self.faults({**LAB, "lab/units.py": "def to_nanometre(x):\n    return x\n\ndef to_ev(x):\n    return x\n"})
        self.assertIn("lost: lab/solve.py asks for something that is not there: lab/units.py has no «to_nm»", got)

    def test_a_function_reached_through_its_module(self):
        got = self.faults({**LAB, "lab/units.py": "def to_nm(x):\n    return x\n"})
        self.assertIn("lost: lab/report.py asks for something that is not there: lab/units.py has no «to_ev»", got)

    def test_a_variable_that_carries_the_modules_name(self):
        got = self.faults({"a.py": "import units\n\ndef f(units):\n    return units.lower()\n\ndef g():\n    units = []\n    units.append(1)\nprint(f('x'))\n", "units.py": "K = 1\n"})
        self.assertEqual(got, [])

    def test_a_circle(self):
        got = self.faults({"a.py": "from b import y\nx = 1\nprint(x)\n", "b.py": "from a import x\ny = 1\n"})
        self.assertEqual(got, ["circle: a.py → b.py need each other while loading"])

    def test_a_circle_broken_inside_a_function_is_none(self):
        self.assertEqual(self.faults({"a.py": "from b import y\nx = 1\nprint(x)\n", "b.py": "def y():\n    from a import x\n    return x\n"}), [])

    def test_a_name_of_pythons_own(self):
        self.assertTrue(any(x.startswith("shadow: site.py") for x in self.faults({"site.py": "x = 1\n", "a.py": "import site\nprint(site.x)\n"})))

    def test_nobody_uses_it(self):
        self.assertEqual(self.faults({"a.py": "print(1)\n", "b.py": "def f():\n    pass\n"}), ["alone: nobody uses b.py, and it cannot be started"])

    def test_many_of_one_name_are_a_rule(self):
        got = self.faults({"a.py": "print(1)\n", **{"p%d/page.py" % i: "def make():\n    pass\n" for i in range(4)}})
        self.assertEqual(got, ["rule: 4 files are called page.py and nobody names them: something must load them by that rule"])


class JavaScript(unittest.TestCase):
    def test_import_lines(self):
        p = W.Project(project({"package.json": '{"scripts": {"build": "node build.mjs"}}', "build.mjs": "/* Builds it. */\nimport { a } from './lib/a.js';\nconst q = await import('./lib/late.mjs');\n",
                               "lib/a.js": "const { b } = require('./b');\nexports.a = b;\n", "lib/b.js": "exports.b = 1;\n", "lib/late.mjs": "export const z = 1;\n",
                               "web/page.tsx": "import x from '@/web/x';\nexport default x;\n", "web/x.ts": "export default 1;\n"}))
        self.assertEqual([(u["file"], u["how"]) for u in W.ask(p, "lib/b.js")["used_by"]], [("lib/a.js", "when it is loaded")])
        self.assertEqual(W.ask(p, "lib/b.js")["further"], ["build.mjs"])
        self.assertEqual(W.ask(p, "late.mjs")["used_by"][0]["how"], "inside a function")
        self.assertEqual(W.ask(p, "build.mjs")["used_by"][0]["file"], "package.json")
        self.assertEqual(W.ask(p, "web/x.ts")["used_by"][0]["file"], "web/page.tsx")


class TheTree(unittest.TestCase):
    def run_it(self, root, *args):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), "--root", str(root), *args], capture_output=True, text=True, encoding="utf-8")

    def test_written_then_true_then_stale(self):
        root = project(LAB)
        self.assertEqual(self.run_it(root, "--tree").returncode, 0)
        text = (root / "TREE.md").read_text(encoding="utf-8")
        self.assertIn("`units.py` — One unit into another ← `lab/report.py`, `lab/solve.py` · ✓ `tests/test_solve.py`", text)
        self.assertEqual(self.run_it(root, "--check").returncode, 0)
        (root / "lab/solve.py").write_text(LAB["lab/solve.py"] + "\n# a remark changes nothing\n", encoding="utf-8")
        self.assertEqual(self.run_it(root, "--check").returncode, 0)
        other = root.with_name(root.name + "_clone")
        root.rename(other)                                            # a clone may be called anything
        self.assertEqual(self.run_it(other, "--check").returncode, 0)
        self.assertIn("already true", self.run_it(other, "--tree").stdout)
        self.assertEqual((other / "TREE.md").read_text(encoding="utf-8"), text)
        other.rename(root)
        (root / "lab/new.py").write_text('"""New."""\nfrom .units import to_nm\n', encoding="utf-8")
        r = self.run_it(root, "--check", "--json")
        self.assertEqual((r.returncode, json.loads(r.stdout)["stale"]), (1, True))


if __name__ == "__main__":
    unittest.main()
