# The tree of careful-agent-skills

Written by `who_breaks.py --tree` from the code itself: do not edit it by hand.
Before you change a file, ask `who_breaks.py FILE` who breaks and which tests to run.
`←` who uses it · `✓` the test that passes through it

## What is started

- `install.py` — Puts the skills where the coding agents on this computer look for them · ✓ `tests/test_install.py`
- `skills/arabic-files/scripts/check_arabic.py` — What goes wrong with Arabic in a file, found before a person opens it · ✓ `tests/test_check_arabic.py`
- `skills/arabic-files/scripts/read_arabic_pdf.py` — The text of a PDF that holds Arabic, in the order in which it is read · ✓ `tests/test_read_arabic_pdf.py`
- `skills/before-public/scripts/check_public.py` — What must not leave your computer: looks through a folder, a repository or a document before you publish or send it · ✓ `tests/test_check_public.py`
- `skills/plant-faults/scripts/plant.py` — Would your tests notice? · ✓ `tests/test_plant.py`
- `skills/unseen-window/scripts/unseen.py` — Start a Windows program where nobody sees it, look at its windows, use them, and close it · ✓ `tests/test_unseen.py`
- `skills/who-breaks/scripts/who_breaks.py` — Who breaks if this file changes? · ✓ `tests/test_who_breaks.py`

## `skills/arabic-files/scripts/`

- `bidi.py` — In which order does the eye see a line that holds Arabic, English and numbers? ← `skills/arabic-files/scripts/check_arabic.py` · ✓ `tests/test_check_arabic.py`

## Tests

- `tests/test_check_arabic.py` — bidi.py and check_arabic.py on lines and files whose answers are known
- `tests/test_check_public.py` — check_public.py on files with a leak put in by hand, and on the same files without it
- `tests/test_install.py` — install.py in a made-up home folder: it must know its own copies, and never touch what is not its own
- `tests/test_plant.py` — plant.py on a small project: which faults its test catches is known beforehand
- `tests/test_read_arabic_pdf.py` — read_arabic_pdf.py on pages printed by a browser, whose text is known
- `tests/test_unseen.py` — unseen.py on a small window whose colours, buttons and answers are known
- `tests/test_who_breaks.py` — who_breaks.py on small projects whose answers are known
