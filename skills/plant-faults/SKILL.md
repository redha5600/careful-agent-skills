---
name: plant-faults
description: Finds out whether the tests and checks of a project would notice a mistake - plants known faults in a copy, one at a time, runs the checks and lists the faults that nobody caught. Use when all tests pass and you are about to call the work done, publish it or trust a check you wrote yourself; when tests were written by the same hand as the code; when someone asks "how good are these tests?" or "is it really checked?"; and after a bug that a green test suite let through.
---

# Would the tests notice?

A green test suite says that the tests passed. It does not say that they would have failed. Tests written by the hand that wrote the code tend to repeat its assumptions, and a check that never fails looks exactly like a check that works. So put in a fault whose answer you know, and look.

## 1. Choose the faults

`scripts/` lies beside this file. Give its full path in the commands below, and stay in the folder of the project.

```
python scripts/plant.py --suggest src/units.py -n 20 > faults.json
```

This proposes small slips that a hand could make: a sign, an edge, a lost `not`, a power of ten, two arguments the wrong way round. **Read them, and add your own.** The ones worth most are not in the list, because a program cannot think of them:

- the mistake that was really made here before (look in the history: every bug fix is a fault to put back),
- the unit that is wrong by a factor, the angle in degrees where radians are meant,
- the value that is right for the example in the tests and wrong for every other,
- the setting that is read but never used, the message in the wrong language, the file that is saved in the wrong place.

Take out those that change nothing (a fault in a comment, or `<` for `<=` where equality cannot happen).

```json
[{"file": "src/units.py", "before": "x * 1e9", "after": "x * 1e-9", "why": "wrong power of ten"}]
```

## 2. Plant them

```
python scripts/plant.py faults.json --check "python -m pytest -q tests" --out results.json
```

Each one goes into a temporary copy, the checks run, and it is taken out again. The project itself is not touched. The checks must pass without a fault first; the tool looks. Several `--check` options are tried in order, so put the quick one first. Twenty faults take twenty runs of the tests: on someone's own computer keep `--workers 2`, and tell them how long it will take.

## 3. Read what was missed

For each missed fault, one of three things is true:

1. **It changes nothing.** Then say so, and take it off the list.
2. **It matters, and no test looks there.** Write the test, with an answer from outside the code: a textbook value, a hand calculation, another program. Then plant the fault again and see the test fail.
3. **A test looks there and still passes.** This is the valuable one. The test is comparing the code with itself, or its tolerance is too wide, or it never reaches its own assertion.

Do not write a test that only repeats the line that was changed. It would catch this fault and no other.

## What to report

"Planted 22 faults, 19 caught. Of the 3 missed one changes nothing; the other two are now caught by …" is worth more than "all 50 tests pass". A share of caught faults is not a mark for the project: it depends on the faults you chose. The list of missed ones is the result.

## Where green tests hide faults

Planting reaches only what the checks run. These need eyes or real files, and have passed green suites more than once:

- **The window that was never looked at.** Take a picture of it.
- **The real file.** Tests use small clean ones. Run the program on copies of the largest and the oldest real files.
- **The answer that is empty.** "Nothing found" is what a broken search says too. Try every check once on a case where the answer is known to be yes.
