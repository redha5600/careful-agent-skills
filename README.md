<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/banner_dark.jpg">
  <img src="docs/banner_light.jpg" alt="The name Kankoon, beside a tree of files with one change and the path to what it breaks">
</picture>

# Careful agent skills

**English** · [العربية](README.ar.md) · [What is new](CHANGELOG.md)

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)
[![Tests](https://github.com/redha5600/careful-agent-skills/actions/workflows/tests.yml/badge.svg)](https://github.com/redha5600/careful-agent-skills/actions/workflows/tests.yml)
![License](https://img.shields.io/badge/License-MIT-yellow)

Five skills that make a coding agent careful. A skill is a folder with a short text that the agent reads when a task needs it, and a small script that does the part which must not be guessed.

Each one began as a mistake in my own projects, of the kind that stays because everything looks right. So each has a script that finds that mistake again, and tests whose answers are known from outside the script.

| Skill | The question it answers | The mistake behind it |
|---|---|---|
| [**who-breaks**](skills/who-breaks/SKILL.md) | If I change this file, who breaks, and which tests do I run? | A module of mine was called `site.py`, like one of Python's own, and the import found the other one. |
| [**arabic-files**](skills/arabic-files/SKILL.md) | Will a reader see this Arabic page, slide or script as I wrote it? | "0.662 MeV" was printed as "MeV 0.662", and the point (4, 0, 0) as (0, 0, 4). |
| [**unseen-window**](skills/unseen-window/SKILL.md) | Does the window look right, without showing it to the person at the computer? | Tests that took the mouse away from the one who was working. |
| [**before-public**](skills/before-public/SKILL.md) | What in this folder must not leave the computer? | The path of a home computer inside the description of a picture in a deck. |
| [**plant-faults**](skills/plant-faults/SKILL.md) | Would the tests notice a mistake? | All tests passed, and the answer was wrong. |

The scripts need Python 3.10 and nothing else, except the PDF reader in *arabic-files*, which needs [PyMuPDF](https://pypi.org/project/PyMuPDF/). They also work without any agent, from a terminal.

## What each one does, exactly

**who-breaks** reads the import lines and the calls of a Python project (and the import lines of JavaScript and TypeScript) and runs nothing.
- *You give* a file, or `file.py:name` for one function. *You get* who uses it and how, who is further away, the copies of it kept elsewhere, and the test commands, nearest first.
- `--tree` writes `TREE.md`, one line for every file: what it is, who uses it, which test guards it. `--check` says when that has gone stale, and finds imports of things that are gone, circles, files named like Python's own modules, and files nobody uses.
- *It does not see* a module whose name is put together while the program runs.

**arabic-files** holds two tools and a page of rules for writing.
- `check_arabic.py` works out the order in which a line will be drawn, by the rules of Unicode, and names every place where a unit, a sign, a bracket or a switch will stand on the wrong side. It reads HTML, SVG, Markdown, PowerPoint, Word, scripts, CSV, JSON and ZIP, and also looks at the encoding each kind of file needs.
- `read_arabic_pdf.py` gives the text of an Arabic PDF in the order in which it is read, or finds words in it.
- *It does not see* text that JavaScript puts into a page until the page has been saved from a browser, and it has no OCR.

**unseen-window** starts a program on a second Windows desktop, which Windows holds but does not show.
- *You give* a command, and if you like a list of steps: click, type, press a key, take a picture, go to another window. *You get* the pictures, and the windows, the time and the memory as JSON. The mouse, the keyboard and the window in front of the person are not touched.
- *It does not work* on Linux or macOS, nor with Store apps.

**before-public** looks for what must stay at home.
- *STOP*: passwords and tokens (their place is named, never their value), the account name and paths of your computer, the place where a photo was taken, a private address in the history of Git. It looks inside Word, PowerPoint, Excel, PDF and pictures too.
- *LOOK*: notes under slides, comments, tracked changes, hidden slides, mail addresses, telephone numbers, large files.
- *It does not see* text inside a picture. It changes nothing and sends nothing.

**plant-faults** puts one known fault at a time into a temporary copy of a project, runs its checks, and lists the faults that every check let through.
- *You give* a list of faults, and the commands that check the project. `--suggest FILE.py` proposes faults for a Python file; the planting itself works in any language.
- *You get* the missed faults, with the line as it was and as it became. The project itself is not touched.

## Where they come from

These skills come from months of building my own programs together with AI models. The models wrote them for me, code and text, from what I needed and from what I found useful as we worked; my part was the need, the choice, and the use. Each one began as a mistake I met in those programs.

The skills themselves are new (December 2026). I use them on my own computer, and on their first day they found real errors in three of my projects.

## Install

```
git clone https://github.com/redha5600/careful-agent-skills
cd careful-agent-skills
python install.py
```

That shows what it would do, and changes nothing. This copies the skills:

```
python install.py --go
```

The reader of Arabic PDFs needs one library more; the rest needs nothing:

```
python -m pip install pymupdf
```

| Where it puts them, in your home folder | Who looks there |
|---|---|
| `.claude/skills` | Claude Code |
| `.agents/skills` | Codex, Gemini CLI, and other agents that share this folder |
| `.gemini/config/skills` | Antigravity |

It takes the places whose agents it finds on the computer, and leaves alone what is not from here. `python install.py --go --for .claude` takes one place only, and makes it if it is not there yet. For any other agent that reads `SKILL.md` folders, copy the ones you want from `skills/` to its place. `python install.py --remove` takes them out.

**A newer version:** `git pull`, then `python install.py --go` again. It brings the old copies up to date and leaves alone any that you have changed yourself. What is new stands in [CHANGELOG.md](CHANGELOG.md).

## See them work

**Before you change a file**

```
> python skills/who-breaks/scripts/who_breaks.py qcalc/solver.py

qcalc/solver.py
  The time-independent Schrodinger equation in one dimension, by finite differences

Used by (2)
  qcalc/ai.py  when it is loaded: solve
  qcalc/__init__.py  inside a function: solve

Further away, through them (9)
  calculator.pyw
  …
Run after the change (2)
  python tests/test_qcalc.py
  python tests/test_more.py
```

**A page as the eye sees it**

![Two lines of Arabic with numbers. In the first the unit, the sign and the dashes stand on the wrong side; in the second each is isolated and right](docs/arabic.png)

```
> python skills/arabic-files/scripts/check_arabic.py page.html

  ✗ unit (1): A number and its Latin unit change places. …
      line 4: 0.662 MeV   → seen from the left as: MeV 0.662
  ✗ switch (1): The leading dashes … jump to the other side of the word. …
      line 4: --check   → seen from the left as: check--
```

**Would the tests notice?**

```
> python skills/plant-faults/scripts/plant.py faults.json --check "python tests/test_qcalc.py" --check "python tests/test_more.py"

16 of 22 faults were caught (73 %).

MISSED  qcalc/solver.py:50  one condition in place of both
   was  if states < 1 or points < 50:
   now  if states < 1 and points < 50:
```

This is a real run, on a program of mine whose 50 tests all passed. Looking into what was missed also brought out a wrong answer in it: a very shallow quantum well was said to hold no bound state. In one dimension a well between two walls of equal height always holds at least one, however shallow it is.

## How far they were tried

- **who-breaks** was compared with what Python itself loads, on 165 modules of eight packages (Pillow, python-docx, python-pptx, requests, urllib3, pypdf, reportlab and one of mine): it knew 99 % of the files that were really loaded, and 97 % of those it named were.
- **arabic-files** ordered 35,000 made lines exactly as Qt does, and gave the 3,277 elements of six real pages the direction that Chrome gives them. On two documents of 1,576 words, printed by Chrome, its reader gave back 99 % of the words in their order; the best of pdftotext, pypdf, PyMuPDF and PDFium gave 83 % on one and 70 % on the other.
  These two comparisons were made on files that are not in this repository. What you can run again yourself is a part of the second: 360 of those lines, and two short printed PDFs, in `tests/files`.
- **unseen-window** was tried with tkinter, Qt and Java programs on Windows 11.
- **before-public** is tried on leaks put in by hand. No list is complete: read what you publish.
- **plant-faults** proposes small slips only. The faults worth most are the ones you think of yourself.

The tests run with `python -m unittest discover -s tests`.

## Author

**Ridha Abbas Ibrahim Al-Musawi**, fourth-year physics student, Al-Nahrain University, Baghdad · ORCID [0009-0002-3692-4670](https://orcid.org/0009-0002-3692-4670) · MIT License

<sub>Kankoon, on the banner, is the name that stands over all my projects. Written by AI models at my request: see [Where they come from](#where-they-come-from).</sub>
