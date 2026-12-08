# Grading with Gradescope answer groups

After the outline and rubric are in (see
[gradescope-rubric-fill.md](gradescope-rubric-fill.md)), grade each question
with **answer groups**: Gradescope sorts the scanned answers into groups, a
person checks every group, and then one rubric item is applied to a whole group
at once. These are the steps as they were verified live on CECS 378 Fa26 Exam 2
(Q1–Q5, 36 submissions), from Claude in Chrome or by hand.

**Gradescope is often wrong.** Treat its groups as a first sort, never as a
grade. The instructor reviews too, and gets the grading log before anything is
published. **Never publish grades.**

## Per question

### 1. Choose answer groups

Open `/courses/<c>/questions/<qid>/answer_groups`. The first visit asks *How
would you like to grade this question?*

- Choose **Form Answer Groups First**. Its radio moves with the height of the
  preview, so find it by its label, never by screen coordinates.
- Choose the AI type:

  | Radio | Label | Use for |
  |---|---|---|
  | `input[value=mc]` | *Multiple choice marks* | MC, T/F, and code questions answered by choice |
  | `input[value=words]` | *Text fill-in-the-blank* | FIB |
  | `input[value=math]` | math | math answers |
  | `input[value=complex]` | *Blank answers only (manual grouping)* | everything else |

- Click **Review Answer Groups**.

### 2. Read the groups page

It reads *We found N groups…*, shows *k / n Answers Confirmed* on each group,
a **Blank** group, and *N Ungrouped Answers*. Check that the answers add up to
the number of submissions (36 on Exam 2).

### 3. Review every crop in every group

Use the grid view with the size slider at its maximum, and look at **every**
crop in **every** group. Gradescope shows the answers it is unsure of first, in
red. Fix the group, then click **Confirm & Review Next Group**.

- **A wrong member:** hover over the crop and click **REMOVE**. It goes to
  Ungrouped.
- **A whole group that belongs elsewhere:** **Merge**, tick both groups, then
  **Merge Selected**. Merged answers come back unconfirmed; confirm them again.
  The merged group gets a new id, and the AI's "Blank" label disappears with it.
- **A group with the wrong label but answers that all agree** (for example a
  "Blank" group that is really three (d) answers, with no (d) group to merge
  into): click **Rename**. It opens an inline text field with the old name
  selected (not a `prompt()`); type the new name and press Return. Keep a trace,
  e.g. `(d) [AI labeled Blank]`, so the instructor's review shows what happened.
  Never grade real answers under a group still called "Blank".
- **Ungrouped answers:** click crops to select them (or **Select All**), then
  click the target group in the right panel (*Click on a group to assign N
  selected answers to it*).
- **Anything ambiguous:** the expand icon on a crop opens the student's full
  page. Use it.

### 4. Grade the groups

Click **Grade Answers**. A *Before you grade…* dialog lists the groups and the
ungrouped answers; click **Continue to Grading**. The page header reads *You
are grading Group k with n submissions* (or *an Ungrouped Submission*).

- Apply exactly **one** rubric item: `button[aria-label="Toggle rubric item K"]`.
  Its `aria-pressed` becomes `true`.
- Check *Total Points x / y*.
- Then click **Next Ungraded Answer**.
- **Do not click an item's description text.** That opens the item for editing.
- **Click Next as its own step.** A javascript click that makes the page
  navigate can end the Claude in Chrome call (*Inspected target navigated*).
  Click it alone, then read the page again before doing anything else.

### 5. Verify the question

Open `/courses/<c>/questions/<qid>/submissions`. In its table, column 4 is the
score and column 6 the group. Tally score × group, and check that it matches
what you applied. The dashboard, `/courses/<c>/assignments/<a>/grade`, shows
each question's percentage graded.

## Where Gradescope goes wrong

Its MC detector expects filled bubbles. Students who **circle** the letter, or
**slash out** the choices they eliminated, land in **Blank** or **Ungrouped**.
On Exam 2:

| Question | What Gradescope did | What was right |
|---|---|---|
| Q1 | 2 answers in Blank | both correct (b) |
| Q3 | 2 answers in Blank | both correct (a) |
| Q4 | one (b) put in the (c) group | moved to (b) |
| Q5 | **all 36** answers in Blank | choice (d) wraps to two lines, and mark-region detection failed for the whole question; every answer was grouped by hand |
| Q6 | a circled (c) in the (d) group; Blank (2) held a (c) and an (a) | moved each |
| Q7 (T/F) | 6 answers in Blank | all circled True; merged |
| Q8, Q9 (FIB, `words`) | grouped only 7 and 2 of 36 | hand-read every crop and built the groups |
| Q10, Q11 | elimination-style answers left ungrouped | assigned by hand |
| Q12 | an (a) circled, (b)/(d) slashed, put in the **(b)** group; Blank (3) were all (d) | removed it; renamed Blank to `(d) [AI labeled Blank]` |
| Q13 | Blank (2) both (a) | merged into the (a) group |
| Q14 | split the (c) answers into 3 groups: (c) 31, Blank 2, and an unlabeled 2 | merged all into one (c) group |
| Q15 (T/F) | Blank (4) held 2 True + 2 False | True answers removed and assigned to True; rest merged into False |
| Q16 (T/F) | Blank (4) held 2 False, 1 True and 1 truly blank | real answers removed and assigned; the truly blank one stayed in Blank and got "No answer" |
| Q17 (FIB, `words`) | "not sure how to automatically group": 0 of 36 grouped | graded every submission individually from its full page |
| Q18 | Blank (3) all circled (b); 2 ungrouped circled (b) with (c)/(d) slashed | merged Blank into (b); assigned the 2 to (b) |
| Q19–Q21 | elimination-style answers (one circled, others slashed) left ungrouped | assigned by hand after reading each |
| Q22 (T/F) | Blank (4) all circled False | merged into False |

On every MC/TF question where Gradescope formed a Blank group (Q1, Q3, Q5, Q6,
Q7, Q12, Q13, Q14, Q15, Q16, Q18, Q22), it held real answers. The only Blank group that was really blank
was the text AI's on FIB Q9, which was checked on the full page.

Students **circle, fill in, or cross out** letters whatever the instructions
say. The detector expects a filled bubble, so every other style is at risk.
Treat any clear single mark as the answer; a cross or slash on the other letters
is elimination when one letter is circled or filled; contradictory marks stay
ungraded for the instructor.

Rules that follow:

- **Never score a group from its label or its thumbnails**, the Blank group
  above all. Look at each crop.
- **A slash is a mark to the detector.** An elimination-style answer can land
  in the group of a letter the student *crossed out* (Q12), not just in Blank
  or Ungrouped. Q12's was among the red "unsure" crops listed first, but don't
  rely on the red: read every crop.
- **Ambiguous marks are flagged, never silently decided.** For example, a
  student who slashes the eliminated options and both circles and slashes the
  chosen one: read the mark in the context of that student's other answers,
  record your reading, and flag it for the instructor.
- **When unsure, leave the answer ungraded.** Don't apply a rubric item to an
  answer you can't read with confidence; list it in the log's flags column. The
  instructor reviews every ungraded answer at the end (Anthony's rule,
  2026-12-07). The question's tally will then show it with no score, which is
  expected.

## The grading log

Keep a log as you go, one entry per question:

- the question and its key;
- the counts applied (rubric item × number of submissions);
- every Gradescope mistake fixed (what it did, what it should have done);
- every flag for the instructor (student, question, what is ambiguous, your
  reading).

The instructor gets the log as a final report before anything is published.
Publishing is the instructor's call, never the grader's or Claude's.

## Claude in Chrome notes

- **The connection can drop in the middle of a batch.** Before repeating any
  click, read the page state again: the click may already have happened.
- Navigation ends a javascript call, so do one navigating click per call (see
  step 4).
- Claude in Chrome works in Chrome and Edge only. See
  [gradescope-rubric-fill.md](gradescope-rubric-fill.md#what-the-first-live-fills-taught)
  for the other browser findings.
- **"+ Create a Group" opens a native `prompt()` for the group name.** An
  automated browser can't answer it, and the tab stalls. Shim it first (next
  bullets). If a prompt is already stuck, reload the page; only unsaved
  selections are lost.
- **After an assignment, an "Undo N answers assigned here" notice sits over that
  group's thumbnail for several seconds.** A second click there undoes the last
  assignment. Before clicking the same group again, wait for the notice to go
  or reload. Better still, read every crop first, then use **Select All**,
  deselect the exceptions, and assign them in one click.
- **FIB crops clip the handwriting.** Students write *above* the blank line,
  and the grid crop cuts off the top of the word. When grouping fails or the
  crops are hard to read, skip grouping and grade each submission from the full
  page in the grading view (*Submission N of M*). A helper that checks the
  submission number, toggles the items, and clicks plain **Next** (not *Next
  Ungraded*) lets unsure answers be skipped and stay ungraded.
- **Text fill-in-the-blank with several blanks in one region** groups badly
  (Q8: 7 of 36 grouped). Its group names are OCR text in reading order, not
  blank order. Hand-read every crop.
- **Name a new group without the native prompt:** before clicking
  "+ Create a Group", run
  `window.prompt=()=>'<group name>'` in the page. A reload clears it, so set
  it again before each create. Live-verified on 378 Q9.
- **Assign to a group by clicking its thumbnail, not its label.** The label
  opens the group page and drops the selection. Move the mouse off the
  thumbnail after assigning, because the Undo notice stays up while hovered.
- **Don't press space to REMOVE a crop on a group page.** The hover hint shows
  "REMOVE space", but on Q15 the key press removed the answer *and* confirmed
  the group and jumped to Ungrouped. Click the REMOVE link instead.
- **Use real clicks to select crops.** Programmatic `.click()` on crop
  elements doesn't select them, and DOM rects don't match screenshot
  coordinates in the grid view. Use screenshot positions and check the
  "N answers selected" count before assigning.
- **FIB rubrics need a +0 "Incorrect: neither blank matches" item.** With only
  "wrong order" and "no answer", wrong answers have nothing to apply, and a
  submission with no item stays ungraded. 378 Q9 needed it added live.
  Fixed 2026-12-07: `grading_note.outcome_rows` now ends every FIB/code rubric,
  per-blank or tiered, with a +0 `form·Qn·wrong` row ("Incorrect: blank does not
  match" / "neither blank matches" / "no blank matches"). Rubrics generated
  before that date still lack it, so add it by hand when grading them.
- **Guard each grading click with a helper that checks the page first.** One
  `async` function, defined on the grading page, that (1) reads the *You are
  grading …* header and stops unless it matches the group you expect, (2) stops
  if any item is already pressed, (3) toggles the item(s) and reads *Total
  Points*, and (4) clicks **Next Ungraded Answer** in a `setTimeout(…, 300)` so
  the call returns before the page navigates. Pass the expected header as a
  regex, with `\s+` between words: the header text has doubled spaces
  (`/Group 1 with\s+30 submissions/`). It survives in-app navigation
  between groups but not a full page load, so define it again after one. This
  satisfies "Next as its own step" without a second round trip.
- **Strip `=`, `&`, `?` and quotes from anything a javascript call returns.**
  Claude in Chrome withholds output that looks like a cookie or query string
  (`[BLOCKED: Cookie/query string data]`). Chain
  `.replace(/[=&?]/g,' ')` on the returned string.
- **The instructor may be grading at the same time.** On Q17, eight answers
  Claude had left ungraded were scored from another session within minutes.
  The guard's "stop if any item is already pressed" check caught it; re-read
  the submissions table before applying anything, and never overwrite a score
  someone else applied. Report the differences instead.
- **After context compaction the Chrome tool schemas are gone.** Load them again
  with ToolSearch before the next call; page-side helpers such as the grading
  guard are still defined if the tab has not reloaded.
- **Scroll a group page by setting `scrollTop`, never with the wheel.** The
  scroll container is `document.querySelector('.l-content')`. Ten wheel ticks
  move more than one screen and skipped whole rows of crops on CECS 326. Step
  `scrollTop` by about 850 px (800 when the crops are taller), take a screenshot
  at each step, and finish at `scrollHeight`.
- **The REMOVE link is hard to hit from a zoom.** Hover over the crop, then
  `find` "Toggle removal for answer region N" and click that ref. Regions are
  numbered in reading order: row by row, left then right. Removing several from
  one group works as long as you hover each crop before clicking its ref.
- **A stuck "Preview Submission" tooltip can hide a crop.** After the expand
  icon is used, the tooltip can stay on screen over one right-hand crop in
  every screenful. Hover somewhere neutral (the scrollbar gutter) and remove
  `[role=tooltip]` nodes, then re-zoom the hidden crops.
- **Delete & Ungroup Answers** on a group page opens an in-page *Are you sure?*
  dialog (not a native `confirm()`); its Delete moves every answer to Ungrouped.
- **Match students across questions by name, not row number.** In the
  submissions table, column 0 is a display index that differs per question;
  column 1 is the student's name and email, column 4 the score, column 6 the
  group. Use the name column to check one student's scores across questions.

## CECS 326 Fa26 Exam 2 (section 03, 69 submissions)

Every Blank group on Q1–Q11 held real answers again: all one letter (Q1, Q2,
Q8, Q10), or a mix that had to be split (Q3 a/b/c; Q4–Q7, Q9, Q11 mostly the
key plus two or three others, removed and reassigned). Only one Blank answer in
eleven questions was really blank (Q5, confirmed on the full page).

Marking styles seen there that the detector misread:

- **Strike-through as the selection.** One student struck a single letter on
  every question and never circled. Six of eight strikes on Q1–Q8 hit the key,
  so the strike is the answer, not an elimination. Check a whole page before
  deciding which way a lone strike reads, and record the reading in the log.
- **Elimination plus a choice**: one letter circled or filled, others slashed
  (graded as the circled letter), and "← my answer" notes beside a circle when
  another letter is scribbled out.
- **Margin dashes** beside two options with one of them marked: a shortlist,
  not a second mark.
