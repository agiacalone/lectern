# Filling a Gradescope outline and rubric from rubric.json

Gradescope's per-question **Import…** button copies a rubric only from another
Gradescope question. It takes no file. `reg-exam-build` writes every question
title, point value and rubric item to `gradescope/rubric.json` (see
[gradescope-workflow.md §1b](gradescope-workflow.md#1b-the-rubric-file-gradescoperubricjson)),
and beside it **`gradescope/rubric-fill.js`**, a script with that data embedded
that enters it in the browser:

| Page | URL | What `fill` does |
|---|---|---|
| *Edit Outline* | `/courses/<c>/assignments/<a>/outline/edit` | Gives question *k* the title and points of file question *k*, then clicks **Save Outline**. Refuses if the outline's question count differs from the file's. |
| *Create Rubric* | `/courses/<c>/assignments/<a>/rubric/edit` | Finds each question by the label its title starts with (`A·Q21 · `) and adds the file's rubric items. |

Run it by pasting it into the page's DevTools console, or have Claude in Chrome
run it with its javascript tool. Three constants at the top control it:

- **`RUN`**: `'check'` (the default) is read-only and reports what `fill` would
  do. `'fill'` makes the changes. `'status'` shows a running or finished fill's
  log. `'verify'` is read-only and compares the page with the file.
- **`FORM`**: preset when the exam has one form. With several forms it must be
  set to the form this Gradescope assignment holds; on the rubric page, `check`
  with `FORM` unset reports which form's labels it finds.
- The **selector block** (`RUBRIC_SEL`, `OUTLINE_SEL`): the only place to edit
  if Gradescope changes its pages.

The output is one line per question: its label, its Gradescope number, counts,
item numbers and points, and `OK` or what differs. It never prints the item
descriptions.

## What the first live fills taught

From CECS 378 Exam 2 (2026-12-07, 23 questions, 102 items) and CECS 326-03:

- **Never type after clicking "+ Add Rubric Item".** Focus stays on the Add
  button, so every typed space presses it again: one sentence made 18 blank
  items. The script never sends keystrokes. It sets each field through the
  native value setter, dispatches `input` and `change`, and blurs the field,
  which is what saves it. Gradescope kept everything (checked after a reload),
  fractional points such as `0.67` included.
- **Gradescope adds a default `Correct` item** (`+0.0 Correct` under positive
  scoring) to every new question. On a question whose only item is that one,
  `fill` deletes it before adding the file's items, and reports each deletion.
  It deletes nothing else.
- **Deleting a rubric item** opens an in-page dialog with a **Delete** button;
  the script clicks it. **Deleting a submission** instead uses the browser's
  native `confirm()`, which blocks browser automation until `window.confirm` is
  overridden. The script never deletes submissions; while it deletes the
  default item it answers any native `confirm()` with Cancel and stops.
- **A javascript call longer than about 45 s times out** in Claude in Chrome.
  So `fill` starts the work in the background, returns at once, and logs to
  `window.__lecternFill` (`{run, done, log}`). Run the script again with
  `RUN = 'status'` until it says `finished`. A second `fill` while one is
  running is refused.
- **The Canvas → Gradescope link loads blank** in a fresh Chrome profile until
  third-party cookies are allowed for `gradescope.com`. Signing in at
  gradescope.com directly works.
- **Claude in Chrome supports Chrome and Edge**, not Brave or Firefox-family
  browsers. The script itself is plain JavaScript, but it has only been run in
  Chrome.

## Before you start

1. **Build the files** on reason. A normal build writes them; for an exam that
   is already printed, run:

   ```sh
   reg-exam-build <exam-dir>/exam.build.yaml --grading-note-only
   ```

2. **Copy them to the Mac:**

   ```sh
   scp '192.168.1.100:<exam-dir>/gradescope/rubric*' ~/Downloads/
   ```

3. **Check the grading note's *Tiers generated* callouts.** A fill whose points
   do not divide evenly across its blanks is scored in tiers (`all`, `2of3`, …;
   see [gradescope-workflow.md §1a](gradescope-workflow.md#1a-the-grading-note-grading_notemd)).
   Confirm them, or change the exam source and rebuild, before entering them.
4. **Create the assignment** in Gradescope, upload the template, and draw one
   box per question: exactly as many top-level questions as the exam has, no
   subquestions, in exam order. Leave the titles and points as they are.

## 1. Titles and points (Edit Outline)

On the *Edit Outline* page, run the script with:

1. `RUN = 'check'`. Each line reads `Q3  A·Q3  title blank, points page 1 file 3`,
   then the page's "points total" against the file's. It refuses if the
   question counts differ.
2. `RUN = 'fill'`, then `RUN = 'status'` until `finished`. It sets every title
   and point value that differs, reads them back, checks the page's points
   total against the file's, and only then clicks **Save Outline**. If anything
   does not read back, it does not save. Gradescope then opens the *Create
   Rubric* page.
3. Later, back on *Edit Outline*, `RUN = 'verify'` confirms the saved titles
   and points.

## 2. Rubric items (Create Rubric)

First check that *Rubric Settings* on each question uses **positive scoring**:
the items add points. Then, on the *Create Rubric* page:

1. `RUN = 'check'`. Each line says whether the label was matched, which
   Gradescope question it matched, how many items are there, and what `fill`
   would do: `empty; fill adds 4`, `only the default "Correct" item; fill
   deletes it, adds 4`, `prefix ok; fill adds 2`, `complete`, or `NOT a prefix
   (item #2 differs); fill leaves it alone`. A label that matches no title, or
   more than one, is reported and never guessed.
2. `RUN = 'fill'`, then `RUN = 'status'` until `finished`. It works question by
   question in file order and **stops at the first problem** (an Add that made
   more than one item, a field that did not open or save, a read-back that
   differs); the rest are reported `not reached`. It ends with a verify pass.
3. **Reload the page** and run `RUN = 'verify'`: every question should read
   `n/n OK`. A mismatch names the item numbers and the page's and file's points.

Which questions `fill` touches:

- **Already complete** (the page's items equal the file's): skipped.
- **Has other items** (an item differs from the file's at the same position, or
  there are more items than in the file): left alone and reported. Delete those
  items in Gradescope if you want the fill to enter the file's, then run it again.
- **Has the start of the file's list** (an interrupted fill): completed.
- **Has only Gradescope's default `Correct` item**: that item is deleted, then
  the file's items are added.
- **Empty**: the file's items are added.

`fill` never touches question titles, question points, rubric settings, scans,
submissions or grades on this page.

## With Claude in Chrome

Start Claude Code on the Mac (`claude --chrome`, or `/chrome` in a running
session) and paste this, with the path filled in:

```text
Enter a Gradescope outline and rubric with ~/Downloads/rubric-fill.js, using
Claude in Chrome's javascript tool. I am signed in to Gradescope in Chrome.

Run the file's contents on the page as they are, changing only the RUN (and,
if it is blank, FORM) constant near the top. Never type into the page and
never click anything yourself unless I ask.

1. On the assignment's Edit Outline page: RUN 'check' and show me the output.
   If it refuses or anything looks wrong, stop. With my OK, RUN 'fill', then
   RUN 'status' every 20 seconds until it says finished, and show me the log.
2. On the Create Rubric page: RUN 'check' and show me the output. With my OK,
   RUN 'fill' and poll RUN 'status' the same way.
3. Reload the page, RUN 'verify', and show me the output.

If any run reports STOPPED, MISMATCH, UNMATCHED or ERROR, stop and ask me.
```

## After the fill

- The `0` items are there on purpose: graders apply them for feedback, and
  `reg-gradescope-stats` uses them for per-distractor statistics.
- A tiered fill's `all` / `2of3` / … items replace per-blank items; the
  question's *Scoring* caption in `GRADING_NOTE.md` states the tiers.
- If Gradescope changes a page and the script stops finding things, update the
  selector block at the top of the script, and of `lectern/rubric_fill.py` so
  the next build carries the fix.

## Next: grading

Grade each question with answer groups, reviewing every group by eye, keeping a
grading log, and never publishing: [gradescope-answer-groups.md](gradescope-answer-groups.md).
