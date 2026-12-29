---
name: before-public
description: Looks through a folder, a Git repository, a PDF, a Word file, a PowerPoint deck or photos for what must not become public - passwords and tokens, the computer's account name and paths (also inside documents and picture descriptions), the GPS place of a photo, private mail addresses in the Git history, speaker notes, hidden slides, comments, tracked changes. Use before anything leaves the computer - git push, making a repository public, a release, a package, Zenodo or another archive, sending a deck or a report - and when someone asks "is this safe to publish?", even if they only say "upload it".
---

# Before it goes public

What is published once is copied within minutes, and deleting it later does not bring it back. Most leaks are not passwords. They are small and nobody meant them: the path of the author's computer in the description of a picture, notes under a slide, the home address in the GPS of a photo, a private mail address in every commit.

`scripts/` lies beside this file. Give its full path in the commands below, and stay in the folder of the project.

```
python scripts/check_public.py FOLDER_OR_FILE ...
```

It reads the files themselves, the insides of `.docx`, `.pptx`, `.xlsx` and `.pdf`, the data a camera puts into a photo, and the whole history of Git. For a repository it takes Git's own list, so what `.gitignore` leaves out is not checked.

## What to do with the answer

**STOP** must be mended before anything goes out.

- **A password or a token**: taking it out of the file is not enough. The person has to revoke it where it was made. Say so, say where it stands, and never repeat the value.
- **Something in the history of Git**: a new commit does not remove it. For a first publication the clean way is a new repository made from the files, with a history of its own. Do not rewrite a history that others already have without asking.
- **A real address in the history**: set `git config user.email` to the noreply address from GitHub's settings before the first commit.

**LOOK** is a question for the person, not a fault. Notes under slides may be meant for the audience, and an author's name usually belongs there. Tell them what you found in one short list and let them decide.

## Words that only they know

Your own account name is looked for as a word of its own. If it is also an ordinary word (`dev`, `rose`), it is STOP inside a path and LOOK elsewhere.

The check cannot know that a classmate's name, a street or an unpublished project must stay out. Ask once for such words, put them in a text file **outside** the folder, one a line, and add `--words that_file.txt`.

## What it cannot see

- Text inside pictures: a screenshot can show a mail address, a name in a title bar or an open tab. Look at every screenshot yourself.
- Whether you may publish it. For each picture and each figure from a book, a lecture or a paper, note the source and the licence at the moment you use it. Finding it again later is much harder.

## Afterwards

Clone or download what was published, into an empty folder, and run the check again on that. It costs a minute and it checks what the world really received.

Publishing is the person's decision. Unless they have clearly asked for the upload itself, stop after the check and say that it is ready.
