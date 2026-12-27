"""bidi.py and check_arabic.py on lines and files whose answers are known. What the eye sees was taken from Chrome and from Qt."""
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "arabic-files" / "scripts"))
import bidi  # noqa: E402
import check_arabic as C  # noqa: E402


def found(name: str, data) -> dict:
    """{kind: [what is written]} for a file with this name and content."""
    p = Path(tempfile.mkdtemp(prefix="ar_")) / name
    p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return {k: [x[1] for x in v] for k, v in C.check(p).items()}


def page(body: str, css: str = "", way: str = ' dir="rtl"') -> str:
    return "<!doctype html><html%s><head><title>عنوان الصفحة: (1)</title><style>%s</style></head><body>%s</body></html>" % (way, css, body)


class WhatTheEyeSees(unittest.TestCase):
    def test_against_qt(self):
        cases = json.loads((HERE / "files" / "bidi_cases.json").read_text(encoding="utf-8"))
        self.assertGreater(len(cases), 300)
        for text, rtl, order in cases:
            self.assertEqual([i for i in bidi.order(text, rtl) if text[i] != " "], order, ascii(text))

    def test_lines_that_a_reader_would_stumble_on(self):
        self.assertEqual(bidi.seen("طاقة 0.662 MeV", True), "MeV 0.662 ةقاط")
        self.assertEqual(bidi.seen("طاقة \u20660.662 MeV\u2069", True), "0.662 MeV ةقاط")
        self.assertEqual(bidi.seen("حرارة -5", True), "5- ةرارح")
        self.assertEqual(bidi.seen("خيار --check", True), "check-- رايخ")
        self.assertEqual(bidi.seen("(انظر 3)", True), "(3 رظنا)")

    def test_the_first_letter_decides(self):
        self.assertEqual(bidi.levels("123 سلام abc")[0], 1)
        self.assertEqual(bidi.levels("(abc) سلام")[0], 0)


class Pages(unittest.TestCase):
    def test_a_number_and_its_unit(self):
        self.assertEqual(found("a.html", page("<p>الطاقة 0.662 MeV هنا، ثم 25 °C، ثم −4 C</p>")), {"unit": ["0.662 MeV", "25 °C", "−4 C"]})

    def test_isolated_it_is_right(self):
        self.assertEqual(found("a.html", page('<p>الطاقة <bdi dir="ltr">0.662 MeV</bdi> و<span class="n">5 cm</span> و<span dir="ltr">-5</span></p>', ".n{direction:ltr;unicode-bidi:isolate}")), {})

    def test_direction_alone_does_not_isolate(self):
        self.assertEqual(found("a.html", page('<p>الطاقة <span class="n">5 cm</span></p>', ".n{direction:ltr}")), {"unit": ["5 cm"]})

    def test_a_sign_and_a_switch(self):
        self.assertEqual(found("a.html", page("<p>درجة الحرارة -5 والخيار <code>--check</code> ولغة C++</p>")), {"sign": ["-5"], "switch": ["--check", "C++"]})

    def test_a_point(self):
        self.assertEqual(found("a.html", page("<p>شحنة عند (0, 4, −2) وأخرى عند (1, 2) من ورقة (3) سنة (2026، 2027)</p>")), {"point": ["(0, 4, −2)", "(1, 2)"]})
        self.assertEqual(found("a.html", page('<p>شحنة عند <bdi dir="ltr">(0, 4, −2)</bdi> هنا</p>')), {})

    def test_code_with_a_rule_of_its_own(self):
        self.assertEqual(found("a.html", page("<p>والخيار <code>--check</code> هنا</p>", "code{direction:ltr;unicode-bidi:isolate}")), {})

    def test_a_formula(self):
        self.assertEqual(found("a.html", page("<p>العلاقة 1 u = 931.494 MeV هنا</p>"))["formula"], ["1 u = 931.494 MeV"])
        self.assertEqual(found("a.html", page("<p>العلاقة E = mc² والزاوية 2θ = 28.4° هنا</p>")), {})

    def test_paths_and_addresses_are_not_formulas(self):
        self.assertEqual(found("a.html", page("<p>الملف hub/work/ask.py والرابط https://a.b/c?d=1 هنا</p>")), {})

    def test_an_arabic_page_laid_out_from_the_left(self):
        self.assertEqual(list(found("a.html", page("<p>هذه صفحة عربية كاملة، وفيها جملة.</p>", way=""))), ["dir"])
        self.assertEqual(found("a.html", page("<p>هذه صفحة عربية كاملة، وفيها جملة.</p>", "body{direction:rtl}", way="")), {})

    def test_what_stands_above_decides(self):
        css = ".q .n{direction:ltr;unicode-bidi:isolate} @media print{.m{direction:ltr;unicode-bidi:isolate}}"
        self.assertEqual(found("a.html", page('<div class="q"><p>طول <b class="n">5 cm</b> هنا</p></div><p>طول <b class="n">6 cm</b> و<b class="m">7 cm</b></p>', css)), {"unit": ["6 cm", "7 cm"]})

    def test_a_drawing_in_an_arabic_page(self):
        svg = '<svg%s width="9"><text x="5">start</text><text x="5" text-anchor="middle">mid</text></svg>'
        self.assertEqual(found("a.html", page(svg % "")), {"svg": ["start"]})
        self.assertEqual(found("a.html", page(svg % ' direction="ltr"')), {})

    def test_formulas_from_katex(self):
        k = '<p>الكتلة <span class="katex"><span class="base">E</span></span> هنا</p>'
        self.assertEqual(list(found("a.html", page(k))), ["katex"])
        self.assertEqual(list(found("a.html", page(k, ".katex{direction:ltr}"))), ["katex"])
        self.assertEqual(found("a.html", page(k, ".katex{direction:ltr;unicode-bidi:isolate}")), {})
        self.assertEqual(found("a.html", page(k.replace('<span class="katex">', '<span class="m"><span class="katex">').replace("</span></span>", "</span></span></span>"), ".m{direction:ltr;unicode-bidi:isolate}")), {})


class Documents(unittest.TestCase):
    def pptx(self, *paragraphs):
        ns = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("ppt/slides/slide1.xml", "<p:sld %s><p:cSld><p:spTree><p:sp><p:txBody>%s</p:txBody></p:sp></p:spTree></p:cSld></p:sld>" % (
                ns, "".join('<a:p><a:pPr%s/><a:r><a:t>%s</a:t></a:r></a:p>' % (' rtl="1"' if r else "", t) for t, r in paragraphs)))
        return b.getvalue()

    def test_powerpoint(self):
        got = found("a.pptx", self.pptx(("هذه جملة عربية كاملة.", False), ("وهذه جملة أخرى سليمة.", True), ("نصف القطر r = R/4 هنا", True), ("A slide in English", False)))
        self.assertEqual(got, {"dir": ["هذه جملة عربية كاملة."], "formula": ["r = R/4"]})

    def test_word(self):
        w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        p = lambda right, run: "<w:p><w:pPr>%s</w:pPr><w:r><w:rPr>%s</w:rPr><w:t>هذه جملة عربية كاملة.</w:t></w:r></w:p>" % ("<w:bidi/>" * right, "<w:rtl/>" * run)
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("word/document.xml", '<w:document xmlns:w="%s"><w:body>%s</w:body></w:document>' % (w, p(1, 1) + p(0, 1) + p(1, 0)))
        got = C.check(self.save("a.docx", b.getvalue()))
        self.assertEqual({k: [x[0] for x in v] for k, v in got.items()}, {"dir": ["paragraph 2"], "run": ["paragraph 3"]})

    def save(self, name, data):
        p = Path(tempfile.mkdtemp(prefix="ar_")) / name
        p.write_bytes(data)
        return p

    def test_markdown_as_github_lays_it_out(self):
        self.assertEqual(found("README.md", "# عنوان عربي\n\nPDF هو ملف محمول ومعروف.\n\nالملف PDF محمول ومعروف.\n\n```\nPython سطر داخل كود عربي\n```\n"), {"start": ["PDF هو ملف محمول ومعروف."]})
        self.assertEqual(found("README.md", 'الطاقة <span dir="ltr">5 cm</span> والخيار <span dir="ltr">`--go`</span> هنا في السطر.\n'), {})
        self.assertEqual(found("README.md", 'الطاقة <bdi dir="ltr">5 cm</bdi> هنا في هذا السطر.\n'), {"unit": ["5 cm"]}, "GitHub takes <bdi> out")
        self.assertEqual(found("README.md", '<div dir="rtl">\n\nPDF هو ملف محمول ومعروف.\n\n</div>\n'), {})

    def test_an_archive(self):
        def made(flag):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                z.writestr("محاضرة.txt", "x")
            data = b.getvalue()
            return data if flag else data.replace(b"\x00\x08\x00\x00", b"\x00\x00\x00\x00")
        self.assertEqual(found("a.zip", made(True)), {})
        self.assertEqual(found("a.zip", made(False)), {"names": ["محاضرة.txt"]})


class Programs(unittest.TestCase):
    def test_a_batch_file_and_powershell(self):
        self.assertEqual(list(found("a.cmd", "@echo off\necho سلام\n")), ["cmd"])
        self.assertEqual(found("a.cmd", "@echo off\necho hello\n"), {})
        self.assertEqual(list(found("a.ps1", "Write-Host 'سلام'\n")), ["bom"])
        self.assertEqual(found("a.ps1", "\ufeffWrite-Host 'سلام'\n"), {})
        self.assertEqual(list(found("a.csv", "الاسم,1\n")), ["bom"])

    def test_python(self):
        got = found("a.py", "x = 'سلام'\nopen('a.txt').read()\nopen('a.bin', 'rb')\nopen('b.txt', encoding='utf-8')\nprint('سلام')\n")
        self.assertEqual(got, {"encoding": ["open('a.txt')"], "console": ["print('سلام')"]})
        self.assertEqual(found("a.py", "import sys\nsys.stdout.reconfigure(encoding='utf-8')\nprint('سلام')\n"), {})
        self.assertEqual(list(found("a.py", "import matplotlib.pyplot as plt\nplt.title('الطاقة')\n")), ["figure"])

    def test_text_that_was_broken_on_the_way(self):
        self.assertEqual(list(found("a.txt", "السلام عليكم".encode("utf-8").decode("latin-1"))), ["broken"])
        self.assertEqual(list(found("a.txt", "ملف \ufffd\ufffd ضاع")), ["broken"])
        self.assertEqual(list(found("a.txt", "ﺔﻴﺑﺮﻌﻟﺍ ﺔﻐﻠﻟﺍ")), ["shapes"])
        self.assertEqual(list(found("a.txt", "هذا نص عربي قديم محفوظ بترميز ويندوز".encode("cp1256"))), ["codepage"])
        self.assertEqual(found("a.txt", "هذا نص سليم، صلى الله عليه وسلم ﷺ"), {})


if __name__ == "__main__":
    unittest.main()
