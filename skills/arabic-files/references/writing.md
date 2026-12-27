# Writing Arabic into files

Contents: [any text](#any-text) · [HTML](#html) · [SVG](#svg) · [PDF from HTML](#pdf-from-html) · [PowerPoint](#powerpoint) · [Word](#word) · [Figures](#figures) · [Windows scripts](#windows-scripts) · [Python](#python) · [CSV and ZIP](#csv-and-zip) · [Markdown on GitHub](#markdown-on-github)

## Any text

- Store plain letters (U+0600 to U+06FF) in reading order. Never store shaped letters (U+FB50 to U+FEFC), and never reverse a string to make it look right: it then looks wrong everywhere else, and cannot be searched.
- What must stay together from left to right is isolated: a number with its Latin unit, a signed number, a formula, a file name, a command. In HTML that is `<bdi dir="ltr">`; in plain text U+2066 before and U+2069 after.
- The older marks (LRM U+200E, LRE U+202A) are not a substitute.
- An Arabic letter is lower than a Latin one of the same font size. Where legibility counts (slides, figures) compare the height of the letters, not the numbers.

## HTML

- `<html lang="ar" dir="rtl">`. The attribute, not only the CSS: it also isolates.
- For classes that hold English, numbers or code: `direction:ltr; unicode-bidi:isolate`. `direction` alone does nothing to an inline element.
- `code, kbd { direction:ltr; unicode-bidi:isolate }`, or `--check` is shown as `check--`.
- KaTeX: `.katex { direction:ltr; unicode-bidi:isolate }`, both of them. Without it `r ≤ a` is shown as `a ≥ r` and `−2 ≤ z` loses its sign to the other side; with `direction` alone it is worse, `a r ≤`.
- A long run of automatic text (numbers and units inside Arabic sentences) is best isolated by one function at build time, not by hand.

## SVG

- Inside an Arabic page every `<svg>` needs `direction="ltr"`. Otherwise it inherits the page's direction, `text-anchor` start and end change sides, and the labels leave their places.
- `<` in a label is written `&lt;`, or the whole drawing disappears.

## PDF from HTML

- One element wider than the page makes the browser shrink every page. Measure the width at print size before printing, and break long formulas in two.
- Look at the printed page, not at the screen: `@page`, columns and fixed heights behave differently, and `overflow:hidden` cuts text without a word.

## PowerPoint

- Each Arabic paragraph: `<a:pPr rtl="1" algn="r">`. In python-pptx set the attribute on `paragraph._p.get_or_add_pPr()`.
- `<a:latin typeface>` does not touch Arabic. Set `<a:cs typeface="…">` too.
- No formulas with "/" inside an Arabic sentence, and no isolates: PowerPoint ignores them.
- A picture's alternative text may hold the full path of your computer (some libraries write it by themselves). Replace it.

## Word

- The paragraph needs `<w:bidi/>`, and each Arabic run `<w:rtl/>` with its size in `<w:szCs>` and its font in `w:cs`. Without `w:rtl` the marks and spaces go astray and the font is not applied.
- Converting to PDF with LibreOffice loses equations in silence if its Math part is not installed. Open a page that has one.

## Figures

- matplotlib 3.11 and later joins and orders Arabic by itself. Give it the plain string. Older versions need `arabic_reshaper` and `python-bidi`; using these with 3.11 turns the words back to front. Write the version you need into `requirements.txt`.
- Some fonts drop whole words in matplotlib without an error. Look at the picture.

## Windows scripts

- `.cmd` and `.bat`: English letters only, comments too. cmd.exe loses its place in the file after wider letters. Let it start a `.ps1`.
- `.ps1`: save as UTF-8 **with BOM**. Windows PowerShell 5.1 reads a file without it in the old code page.
- `.vbs`: UTF-16, or `ChrW()` numbers.
- A shortcut made by `WScript.Shell` cannot hold Arabic in its own name: create it under an English name, then rename it.

## Python

- `open(..., encoding="utf-8")`, also for `read_text`, `write_text` and `subprocess.run(text=True)`.
- `sys.stdout.reconfigure(encoding="utf-8")` at the start of anything that prints Arabic.

## CSV and ZIP

- CSV for Excel: `encoding="utf-8-sig"`.
- ZIP: make it with Python's `zipfile`. The `zip` command of many systems does not mark the names as UTF-8, and `محاضرة.pdf` arrives as `┘à╪¡╪º…`. To open such an archive: `name.encode("cp437").decode("utf-8")` when `flag_bits & 0x800` is not set.

## Markdown on GitHub

- GitHub gives each paragraph the direction of its first letter. An Arabic one that begins with "PDF" is laid out from the left. Begin with an Arabic word, or wrap the text in `<div dir="rtl">` with an empty line after it.
- Numbers with units, and `--options`, are isolated with `<span dir="ltr">0.662 MeV</span>`. GitHub takes `<bdi>` out of the page without a word.
- `code` inside an Arabic line is not isolated there: put commands on a line of their own, or into such a span.
