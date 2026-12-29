---
name: unseen-window
description: Start a Windows desktop program where the person at the computer does not see it, photograph its windows, click and type in them, and close it. Use whenever you need to run, test, screenshot or debug a GUI program on Windows (tkinter, Qt/PySide, Java, WinForms, .exe) while someone is using the computer, when you must not move their mouse, steal the focus or flash a window on their screen, or when asked "does the window look right?" and you have not looked at it.
---

# See a window without showing it

A person is usually working on the computer you are testing on. A window that jumps in front of them, a mouse that moves by itself or a clipboard that changes is a real cost, and it also makes your test unreliable, because their clicks land in it.

`scripts/unseen.py` starts the program on a second, hidden Windows desktop. It needs only Python on Windows.

`scripts/` lies beside this file. Give its full path in the commands below, and stay in the folder of the project.

```
python scripts/unseen.py --shot out.png -- python app.pyw
```

It waits until a window is there and has stopped changing, saves its picture, closes it, and answers in JSON. **Then look at the picture.** A program that starts and exits with 0 may still show cut text, an empty panel or an error box; that is what this is for.

## To use the window, not only look at it

Write the steps in a file and pass `--steps steps.json`. Coordinates are pixels in the picture, so take one picture first and read them from it.

```json
[{"click": [88, 160]}, {"type": "abc 123"}, {"key": "enter"}, {"wait": 0.5}, {"shot": "after.png"}, {"window": "Settings"}, {"click": [40, 60]}]
```

`{"window": "part of a title"}` moves to a dialog the program has opened. `double`, `right` and `size` exist too.

## What to check in the answer

- `"seen": 0`. Anything else means that a window of the program reached the person's own desktop. Stop and say so.
- `"ok": false` with no window: the program ended early. Run it in a console to read its error.
- `first_window_s` and `memory_mb` are worth reporting when speed or memory is the question.

## Before you start it

- **Its settings are real.** A program started here reads and writes the same settings as the person's own copy. Give it an empty place first (`APPDATA` and `LOCALAPPDATA` set to a temporary folder), or work on a copy.
- **One copy at a time.** Browsers, and many programs that live near the clock, hand over to the copy that is already open, and the window then appears on the person's desktop. Check that it is not running, or use its own switch for a second profile.
- **The clipboard is shared** between all desktops. Do not test copy and paste this way.
- **A window can be drawn before it is ready.** If the picture says "loading", use `--still 2`, or a `wait` step.
- Store apps (such as the new Notepad) cannot be started on another desktop. Programs drawn by the graphics card (WPF, some games) may come out empty: turn their hardware drawing off if they allow it.

## In Qt there is a shorter way

Inside your own test, `widget.setAttribute(Qt.WA_DontShowOnScreen)` before `show()`, then `widget.grab().save("a.png")`. Do not use `QT_QPA_PLATFORM=offscreen` for pictures on Windows: it has no fonts, and every text comes out as boxes.
