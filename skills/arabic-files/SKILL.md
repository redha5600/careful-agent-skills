---
name: arabic-files
description: Checks any file that holds Arabic (HTML, PowerPoint, Word, SVG, Markdown, Python, .cmd, .ps1, CSV, ZIP) for what a reader would see wrong, such as "MeV 0.662" for "0.662 MeV", minus signs and brackets on the wrong side, or letters broken by the encoding; and reads the text of Arabic PDFs in its true order. Use whenever you write, convert, print or check a file with Arabic text in it, whenever Arabic and English or numbers share a line, and whenever you need the text of an Arabic PDF, even if nobody mentions direction or encoding.
---

# Arabic in files: write it whole, read it whole

A file with Arabic in it can be right in every letter and still be wrong on the screen. What decides is the order in which Arabic, English and numbers are laid out, and that order is not in the text: it is worked out by the program that shows it. You cannot see this fault by reading the source, because the source is right. So check with a tool, and then look at a picture.

## After you write a file

`scripts/` lies beside this file. Give its full path in the commands below, and stay in the folder of the project.

```
python scripts/check_arabic.py page.html slides.pptx report.docx tools/
```

It works out what the eye will see, by the same rules as the browser, and reports where that differs from what was written:

```
✗ unit (1): A number and its Latin unit change places. …
    line 12: 0.662 MeV   → seen from the left as: MeV 0.662
```

`✗` is wrong for every reader. `!` depends on where the file goes. Each kind is explained once, with its remedy. Mend the source, not the output, and run it again.

Three limits to keep in mind:

- **A page built by JavaScript holds no text.** Save it from a browser first (`chrome --headless --dump-dom page.html > shown.html`) and check that.
- **PowerPoint has rules of its own.** It parts digits from letters at a "/", so `r = R/4` in an Arabic paragraph comes out as `4/r = R` whatever marks you put around it. Say it in words, and give the formula a box of its own.
- **A clean report is not a look.** Render the page, the slide or the figure to a picture and look at one mixed line in it.

## Before you write

If you are about to build an Arabic page, deck, report, figure or script, read the part for that kind of file in [references/writing.md](references/writing.md). It is short, and every line of it was a mistake once.

## To read an Arabic PDF

```
python scripts/read_arabic_pdf.py lecture.pdf
python scripts/read_arabic_pdf.py lecture.pdf --pages 3-7 --out text.txt
python scripts/read_arabic_pdf.py lecture.pdf --find "قانون غاوس"
```

Do not trust the usual readers with a file that was printed from a browser: its lines are drawn in pieces, and they return the pieces. On pages printed by Chrome whose text was known, this one gave back 99 % of the words in their order; the best of the others (pdftotext, pypdf, PyMuPDF, PDFium) gave 83 % on one document and 70 % on the other. It needs PyMuPDF (`pip install pymupdf`).

Pages that are only pictures are named at the end. They need OCR; do not guess what they say.

In what you quote from the PDF, keep numbers and formulas as the page shows them, and look at the page itself when a formula matters: no reader gives fractions and powers back safely.
