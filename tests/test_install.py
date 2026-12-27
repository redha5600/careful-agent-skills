"""install.py in a made-up home folder: it must know its own copies, and never touch what is not its own."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import install as I  # noqa: E402

SKILLS = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))


class Install(unittest.TestCase):
    def setUp(self):
        home = Path(tempfile.mkdtemp(prefix="in_"))
        (home / ".one").mkdir()
        self.at, self.was = home / ".one" / "skills", I.PLACES
        I.PLACES = {".one": (home / ".one", self.at), ".two": (home / ".two", home / ".two" / "skills")}

    def tearDown(self):
        I.PLACES = self.was

    def run_it(self, *args) -> str:
        out, argv = io.StringIO(), sys.argv
        out.reconfigure = lambda **k: None
        sys.argv = ["install.py", *args]
        try:
            with contextlib.redirect_stdout(out):
                self.code = I.main()
        finally:
            sys.argv = argv
        return out.getvalue()

    def there(self):
        return sorted(p.name for p in self.at.iterdir()) if self.at.exists() else []

    def test_it_only_tells_at_first(self):
        self.assertIn("Nothing was changed", self.run_it())
        self.assertEqual(self.there(), [])

    def test_there_and_back(self):
        said = self.run_it("--go")
        self.assertEqual(self.there(), SKILLS)
        self.assertNotIn(".two", said, "that agent is not on this computer")
        self.assertEqual(I.total(self.at / "who-breaks"), I.total(ROOT / "skills" / "who-breaks"))
        self.assertIn("already there", self.run_it("--go"))
        self.run_it("--remove")
        self.assertEqual(self.there(), [])

    def test_for_one_agent(self):
        self.run_it("--go", "--for", ".two")
        self.assertEqual((self.code, self.there()), (1, []))
        self.run_it("--go", "--for", ".one")
        self.assertEqual(self.there(), SKILLS)

    def test_only_one(self):
        self.run_it("--go", "who-breaks")
        self.assertEqual(self.there(), ["who-breaks"])
        self.run_it("no-such-skill")
        self.assertEqual(self.code, 2)

    def test_an_older_copy_is_brought_up_to_date(self):
        self.run_it("--go", "who-breaks")
        p = self.at / "who-breaks" / "SKILL.md"
        p.write_text("an older text", encoding="utf-8")
        note = self.at / "who-breaks" / I.NOTE
        note.write_text('{"sum": "%s"}' % I.total(self.at / "who-breaks"), encoding="utf-8")
        self.assertIn("brought up to date", self.run_it("--go", "who-breaks"))
        self.assertIn("Who breaks?", p.read_text(encoding="utf-8"))

    def test_what_is_not_its_own_stays(self):
        self.run_it("--go", "who-breaks")
        (self.at / "who-breaks" / "SKILL.md").write_text("mine now", encoding="utf-8")
        (self.at / "plant-faults").mkdir()
        (self.at / "plant-faults" / "SKILL.md").write_text("another one", encoding="utf-8")
        for args in (["--go"], ["--remove"]):
            said = self.run_it(*args)
            self.assertIn("you have changed it", said)
            self.assertIn("not from here", said)
        self.assertEqual((self.at / "who-breaks" / "SKILL.md").read_text(encoding="utf-8"), "mine now")
        self.assertEqual((self.at / "plant-faults" / "SKILL.md").read_text(encoding="utf-8"), "another one")


class Skills(unittest.TestCase):
    def test_every_skill_says_what_it_is_for(self):
        for s in SKILLS:
            text = (ROOT / "skills" / s / "SKILL.md").read_text(encoding="utf-8")
            head = text.split("---")[1]
            self.assertIn("name: %s\n" % s, head)
            says = head.split("description:")[1].strip()
            self.assertTrue(120 < len(says) < 1024 and "Use " in says, s)
            self.assertNotIn(": ", says, "a colon would end the value in YAML: " + s)
            for link in [x.split(")")[0] for x in text.split("](")[1:]]:
                if "://" not in link and not link.startswith("#"):
                    self.assertTrue((ROOT / "skills" / s / link).exists(), link)
            for script in {w.strip("`") for w in text.split() if w.strip("`").startswith("scripts/")}:
                self.assertTrue((ROOT / "skills" / s / script).exists(), script)


if __name__ == "__main__":
    unittest.main()
