---
name: who-breaks
description: Answers "if I change this file or function, who breaks, and which tests do I run?" from the code itself, and writes a TREE.md of the project that says when it has gone stale. Use before editing, renaming, moving or deleting a file, function or class in a Python or JavaScript/TypeScript project; when you enter a project you do not know; when asked for a map, tree or structure of the code; and after adding or removing a file.
---

# Who breaks?

Most faults of a large project are not in the file that was changed. They are in the one that used it, and that nobody opened. Searching for the name finds some users and many strangers. This reads the import lines and the calls instead.

`scripts/` lies beside this file. Give its full path in the commands below, and stay in the folder of the project.

```
python scripts/who_breaks.py src/units.py            # before you change a file
python scripts/who_breaks.py src/units.py:to_nm      # before you rename or change one function
```

The answer has four parts, and each asks something of you:

| Part | What to do with it |
|---|---|
| **Used by** | Open these before the change. "When it is loaded" means that a mistake stops them from starting at all. "By its file name" means that no import will warn you: a script, a workflow or a list of pages names it in a text. |
| **Further away** | Not to be opened one by one. A long list means: make the change small. |
| **Run after the change** | The commands, the nearest test first. Run the first few, then the whole suite once at the end. |
| **The same file is kept twice** | Mend both, or say why not. |

"No test passes through it" is an answer too. Say it to the person, and try the change by hand or write a test first.

## The tree

```
python scripts/who_breaks.py --tree        # writes TREE.md
python scripts/who_breaks.py --check       # is it still true, and what is wrong in the building itself?
```

`TREE.md` gives every file one line: what it is (its own first sentence), who uses it, and which test guards it. Nothing in it is written by hand and it holds no dates and no line counts, so it changes only when the building changes. In an unknown project read it first; it is much shorter than the code. Files with no first sentence stand out in it: add a docstring that says what the file is for.

`--check` finds what no look at a single file can find:

- **lost**: an import or a `module.name` that leads to something that is no longer there. This one crashes.
- **circle**: files that need names from each other while they load. It works or fails by which one is asked for first.
- **shadow**: a file named like a module of Python itself (`site.py`, `types.py`).
- **alone** and **rule**: files that nobody uses, or that something must load by a pattern. Ask before you delete one: it may be started by a person.

Put `--check` beside the tests (in CI or before a commit), and the tree cannot grow old in silence.

## What it cannot see

It reads the code and runs nothing. A module whose name is put together while the program runs, a plugin found by scanning a folder, and most of what happens inside another language are not seen. In JavaScript it follows files, not names.
