"""Puts the skills where the coding agents on this computer look for them.

    python install.py              shows what it would do, and changes nothing
    python install.py --go         copies them, for every agent that is found here
    python install.py --go who-breaks before-public         only these
    python install.py --go --for .claude                    only there, and the folder is made if it is not there yet
    python install.py --remove     takes out what this script put in, and nothing else

A skill is a folder of text and small scripts. Each copy carries a note of its own (.from) with the version and a sum of its files, by which this script
knows it again: a skill of yours with the same name, or a copy that you have changed, is left alone and named."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
# {a folder of your home: (the folders that show that its agents are here, where they look for skills)}, as their own pages say it (December 2026)
PLACES = {
    ".claude": ([HOME / ".claude"], HOME / ".claude" / "skills"),                              # Claude Code
    ".gemini/config": ([HOME / ".gemini" / "config"], HOME / ".gemini" / "config" / "skills"),    # Antigravity
    ".agents": ([HOME / ".agents", HOME / ".codex", HOME / ".gemini"], HOME / ".agents" / "skills")}    # Codex, Gemini CLI, and others that share it
OLD = [HOME / ".codex" / "skills"]                                     # where 0.1.0 put them: Codex looks in .agents now
NOTE = ".from"


def version() -> str:
    return re.search(r"(?m)^version: \"?([\d.]+)", (HERE / "CITATION.cff").read_text(encoding="utf-8")).group(1)


def files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != NOTE)


def total(folder: Path) -> str:
    h = hashlib.sha256()
    for p in files(folder):
        h.update(p.relative_to(folder).as_posix().encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def state(skill: Path, at: Path) -> str:
    """new, same, older, changed (by hand) or other (not ours)."""
    if not at.exists():
        return "new"
    try:
        note = json.loads((at / NOTE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "other"
    now = total(at)
    return "same" if now == total(skill) else "older" if now == note.get("sum") else "changed"


def put(skill: Path, at: Path) -> None:
    if at.exists():
        shutil.rmtree(at)
    for p in files(skill):
        q = at / p.relative_to(skill)
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, q)
    (at / NOTE).write_text(json.dumps({"from": "careful-agent-skills", "version": version(), "sum": total(at)}), encoding="utf-8")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("skills", nargs="*")
    a.add_argument("--go", action="store_true")
    a.add_argument("--remove", action="store_true")
    a.add_argument("--for", dest="agent", default="", metavar="FOLDER", help="one of: " + ", ".join(PLACES))
    o = a.parse_args()
    all_of = {p.parent.name: p.parent for p in sorted((HERE / "skills").glob("*/SKILL.md"))}
    wrong = [s for s in o.skills if s not in all_of]
    if wrong:
        print("No such skill: %s. There are: %s" % (", ".join(wrong), ", ".join(all_of)))
        return 2
    if o.agent:
        asked = [name for name in PLACES if name.strip("./") == o.agent.replace("\\", "/").strip("./")]
        if not asked:
            print("--for takes one of: " + ", ".join(PLACES))
            return 2
        here = {name: PLACES[name][1] for name in asked}              # you named it: it need not be there yet
    else:
        here = {name: at for name, (signs, at) in PLACES.items() if any(x.is_dir() for x in signs)}
    if not here:
        print("No agent was found in %s. Name the place yourself, with --for and one of: %s\nOr copy the folders in «skills» to where your agent looks for skills." % (HOME, ", ".join(PLACES)))
        return 1
    says = {"new": "copied", "same": "already there", "older": "brought up to date", "changed": "left alone: you have changed it", "other": "left alone: a skill of this name is there, and it is not from here"}
    for name, at in here.items():
        print(at)
        for s in o.skills or all_of:
            now = state(all_of[s], at / s)
            if o.remove:
                gone = now in ("same", "older")
                if gone:
                    shutil.rmtree(at / s)
                print("  %-16s %s" % (s, "taken out" if gone else "is not there" if now == "new" else says[now]))
                continue
            if o.go and now in ("new", "older"):
                put(all_of[s], at / s)
            print("  %-16s %s" % (s, says[now] if o.go or now not in ("new", "older") else "would be " + says[now]))
    for at in OLD if o.go or o.remove else ():
        for s in o.skills or all_of:
            if state(all_of[s], at / s) in ("same", "older"):         # an old copy of ours that nobody touched: two of one name would both be shown
                shutil.rmtree(at / s)
                print("%s\n  %-16s taken out of the old place" % (at, s))
    if not (o.go or o.remove):
        print("\nNothing was changed. Run it again with --go.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
