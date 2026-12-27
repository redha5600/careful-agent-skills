"""read_arabic_pdf.py on pages printed by a browser, whose text is known."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "arabic-files" / "scripts"))
import read_arabic_pdf as R  # noqa: E402

try:
    import pymupdf
except ImportError:
    pymupdf = None


@unittest.skipUnless(pymupdf, "needs PyMuPDF")
class Printed(unittest.TestCase):
    def words(self, name, page=0):
        with pymupdf.open(HERE / "files" / name) as d:
            return R.page_words(d[page])

    def test_two_columns_in_times_new_roman(self):
        """Chrome names the letters ي and ه by their Persian twins, and lines of both columns stand at one height."""
        known = json.loads((HERE / "files" / "chrome_two_columns.json").read_text(encoding="utf-8"))
        self.assertEqual(R.text_of(self.words("chrome_two_columns.pdf")).split("\n"), known)

    def test_letters_with_marks(self):
        text = R.text_of(self.words("edge_ar.pdf"))
        for line in ("صافٍ أصلًا، فلا تطرح الخلفية مرة ثانية.", "الطاقة عند القمة 662 keV، والدقّة 7.5% في هذه المجموعة (رقم 25).", "Alpha decay means انحلال ألفا in this course."):
            self.assertIn(line, text)

    def test_to_find(self):
        words = self.words("chrome_two_columns.pdf")
        for asked in ("عمر النصف", "الاستاذ", "half-life", "الإشعاعي إلى نصفه"):
            self.assertEqual(len(R.find(words, asked)), 1, asked)
        self.assertEqual(R.find(words, "نيوترون"), [])
        i, j = R.find(words, "عمر النصف")[0]
        self.assertEqual(R.around(words, i, j)[1], "عمر النصف")


class Parts(unittest.TestCase):
    def test_pages(self):
        self.assertEqual(R.pages_of("3-5,1,99", 10), [2, 3, 4, 0])
        self.assertEqual(R.pages_of("", 3), [0, 1, 2])

    def test_persian_keeps_its_letters(self):
        w = lambda *t: [(0, 0, 1, 1, x, 0, 0) for x in t]
        self.assertEqual([x[4] for x in R._own_letters(w("الیسار", "علی", "طاقتھ", "نغىّر", "مصطفى"))], ["اليسار", "على", "طاقته", "نغيّر", "مصطفى"])
        self.assertEqual([x[4] for x in R._own_letters(w("یک", "پنجره", "می"))], ["یک", "پنجره", "می"])


if __name__ == "__main__":
    unittest.main()
