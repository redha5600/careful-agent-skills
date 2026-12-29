"""plant.py on a small project: which faults its test catches is known beforehand."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "plant-faults" / "scripts" / "plant.py"
sys.path.insert(0, str(SCRIPT.parent))
import plant as P  # noqa: E402

CODE = '''"""Units."""


def to_nm(x):
    """Metres into nanometres."""
    if x < 0:
        raise ValueError("a length")
    return x * 1e9


def both(a, b, open=True):
    return to_nm(a) + to_nm(b) if open and not a == b else 0
'''
TEST = "import sys\nsys.path.insert(0, '.')\nimport units\nassert units.to_nm(2) == 2e9\nprint('ok')\n"


def project(code=CODE, test=TEST) -> Path:
    root = Path(tempfile.mkdtemp(prefix="pt_")) / "lab"
    root.mkdir()
    (root / "units.py").write_text(code, encoding="utf-8", newline="\n")
    (root / "test_it.py").write_text(test, encoding="utf-8", newline="\n")
    return root


FAULT = {"file": "units.py", "before": "x * 1e9", "after": "x * 1e8", "why": "wrong power of ten"}


class Trial(unittest.TestCase):
    def test_caught_and_missed(self):
        root = project()
        r = P.trial(root, [FAULT, {"file": "units.py", "before": "to_nm(a) + to_nm(b)", "after": "to_nm(a) - to_nm(b)", "why": "a sign"}], ["python test_it.py"])
        self.assertTrue(r["ok"])
        self.assertEqual([bool(x["caught_by"]) for x in r["results"]], [True, False])
        self.assertIn("AssertionError", r["results"][0]["said"])
        self.assertEqual((root / "units.py").read_text(encoding="utf-8"), CODE)

    def test_a_fault_of_the_same_length_is_not_hidden_by_an_old_pyc(self):
        r = P.trial(project(), [FAULT] * 4, ["python test_it.py"])
        self.assertEqual(r["caught"], 4)

    def test_a_check_that_fails_by_itself(self):
        r = P.trial(project(test="raise SystemExit(3)"), [FAULT], ["python test_it.py"])
        self.assertFalse(r["ok"])
        self.assertIn("fails without any fault", r["error"])

    def test_one_that_never_ends(self):
        self.assertEqual(P.run('python -c "while True: pass"', project(), 1.5)[0], None)

    def test_faults_that_are_none(self):
        root = project()
        for wrong, says in (({"before": "x"}, "not once"), ({"after": "x * 1e9"}, "the same"), ({"after": "x * ("}, "syntax error"), ({"file": "no.py"}, "no such file")):
            with self.assertRaisesRegex(ValueError, says):
                P.place({**FAULT, **wrong}, root)

    def test_a_check_that_asks_git_what_changed(self):
        ask = "python -c \"import subprocess,sys; sys.exit(bool(subprocess.run(['git','status','--porcelain'],capture_output=True).stdout))\""
        self.assertEqual(P.trial(project(), [FAULT], [ask], git=True)["caught"], 1)


class Suggest(unittest.TestCase):
    def test_small_slips(self):
        root = project()
        got = P.suggest(root / "units.py", root, 50, 1)
        whys = {f["why"] for f in got}
        self.assertLessEqual({"off by one at the edge", "wrong power of ten", "a sign", "a «not» was lost", "a switch the other way", "one condition in place of both", "the result is forgotten"}, whys)
        self.assertFalse([f for f in got if f["line"] in (1, 5)], "an explanation is not code")
        for f in got:
            P.place(f, root)

    def test_after_a_number_too_and_never_between_texts(self):
        root = project('def f(x):\n    return 2 * x\n\n\ndef g(x):\n    return x + "nm"\n\n\ndef h(x):\n    return "nm %d" % x\n')
        after = [f["after"] for f in P.suggest(root / "units.py", root, 50, 1)]
        self.assertIn("return 2 / x", after)
        self.assertFalse([x for x in after if "nm" in x], after)

    def test_from_the_command_line(self):
        root = project()
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), "--root", str(root), "--suggest", "units.py", "-n", "3"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(len(json.loads(r.stdout)), 3)
        (root.parent / "f.json").write_text(r.stdout, encoding="utf-8")
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), str(root.parent / "f.json"), "--root", str(root), "--check", "python test_it.py"], capture_output=True, text=True, encoding="utf-8")
        self.assertRegex(r.stdout, r"\d of 3 faults were caught")


if __name__ == "__main__":
    unittest.main()
