# What is new

## 0.1.1

- **Installing**: the commands of the front page can be pasted as they stand. Skills for Codex and Gemini CLI go to `.agents/skills`, where both look for them; an untouched copy that 0.1.0 left in `.codex/skills` is taken out. `--for` takes the exact name of a place, and makes it if it is not there.
- **who-breaks**: a full Windows path may be followed by `:name` too. `TREE.md` stays true in a clone of another name.
- **before-public**: an account name is found as a word of its own, not inside another («dev» in «device»). One that is an ordinary word is certain only in a path.
- **plant-faults**: proposes a wrong operator after a number as well (`2 * x`), and no longer a minus between texts.
- Each skill says from where its commands are run.
- The front page says which of its comparisons you can run again yourself, and which kind of well always holds a state.

## 0.1.0

The first version: five skills, each with a script and tests.

- **who-breaks**: who uses a file or a function, which tests to run after changing it, and a tree of the project that says when it is out of date.
- **arabic-files**: what a reader will see wrong in a file with Arabic in it, and the text of Arabic PDFs in its true order.
- **unseen-window**: a Windows program started, photographed and used on a desktop that nobody sees.
- **before-public**: what must not leave the computer, in folders, documents, photos and the history of Git.
- **plant-faults**: which mistakes the tests of a project would not notice.
- `install.py` puts them where the agents on a computer look for skills, and takes them out again.
