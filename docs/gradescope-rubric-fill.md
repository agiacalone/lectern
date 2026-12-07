# Filling a Gradescope rubric with Claude in Chrome

Gradescope's per-question **Import…** button copies a rubric only from another
Gradescope question. It takes no file. `reg-exam-build` writes every rubric item
to `gradescope/rubric.json` (see [gradescope-workflow.md §1b](gradescope-workflow.md#1b-the-rubric-file-gradescoperubricjson)),
and Claude in Chrome enters those items on the *Create Rubric* page for you.

Claude in Chrome drives Chrome on the machine where Claude Code runs. reason is
headless and has no Chrome, so the fill runs from Claude Code on the Mac.

## Before you start

1. **Build the rubric file** on reason. A normal build writes it; for an exam
   that is already printed, run:

   ```sh
   reg-exam-build <exam-dir>/exam.build.yaml --grading-note-only
   ```

2. **Copy it to the Mac:**

   ```sh
   scp 192.168.1.100:<exam-dir>/gradescope/rubric.json ~/Downloads/
   ```

3. **Set up Gradescope.** Create the assignment and its outline, and title each
   question with its grading-note heading (`A·Q21 · Common anatomy … · 3 pts ·
   MC`), as in [gradescope-workflow.md §2](gradescope-workflow.md#2-region-workflow--single-form).
   The fill matches questions by that `A·Q21` label.
4. **Set positive scoring.** The rubric's items add points. Check that
   *Rubric Settings* on each question uses positive scoring.
5. **Open Chrome on the Mac** with the Claude extension, sign in to Gradescope,
   and open the assignment's *Create Rubric* page.

## The prompt

Start Claude Code on the Mac (`claude --chrome`, or run `/chrome` in a running
session) and paste this, with the path filled in:

```text
Fill a Gradescope rubric from ~/Downloads/rubric.json using Claude in Chrome.
The Create Rubric page is open in Chrome and I am signed in.

The file has forms[].questions[]. Each question has a label (for example
"A·Q21"), points, and items[] of {key, points, description}, in order.

1. Read the file. Tell me the course, exam, forms, question count and item
   count. Ask which form this Gradescope assignment is, if there is more than one.
2. On the page, match each question to the one whose title starts with its
   label. List any question you cannot match, and do not guess.
3. Skip any question that already has rubric items, and list it at the end.
4. For each remaining question, add its items in file order with
   "+ Add Rubric Item": points exactly as given, description exactly as given.
   An item marked reference_only gets its points as given.
5. After the first question, stop. Reload the page, read its items back, and
   show me. Wait for my OK before the rest.
6. At the end, reload, read every question's items back, and compare them with
   the file: count, points and description. Report every difference.

Do not change question titles, question points or rubric settings. Do not
delete or reorder items, and do not open Manage Scans, grade, or publish
anything. If the page does something unexpected, stop and ask me.
```

## After the fill

- Questions it skipped already had items. Delete those items in Gradescope if
  you want the fill to enter them, then run the prompt again; it skips every
  question that is done.
- The `0` items are there on purpose: graders apply them for feedback, and
  `reg-gradescope-stats` uses them for per-distractor statistics.
- An item marked `reference_only` belongs to a blank whose points do not divide
  evenly. The question's *Scoring* caption in `GRADING_NOTE.md` is the rule, so
  adjust those items to it if it differs.
