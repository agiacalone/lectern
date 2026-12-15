# From Gradescope export to posted Canvas grades

After an exam is graded with answer groups
([gradescope-answer-groups.md](gradescope-answer-groups.md)) and the instructor
has resolved every ungraded answer, this runbook takes the export through
checks, item analysis and Canvas, and records the result in the vault. It was
run for the three FA26 Exam 2 sections on 2026-12-07 (CECS 378 §01, CECS 326
§03 and §01).

The instructor exports from Gradescope. Claude never publishes grades from
Gradescope, and posts in Canvas only on the instructor's word.

## 1. Collect the export

The instructor downloads two files from the assignment's *Review Grades* page
into the vault inbox:

- `Exam_N_scores.csv` (*Download Grades*): one row per student, one column per
  question.
- `Exam_N_evaluations.zip` (*Export Evaluations*): one CSV per question, with
  one true/false column per rubric item.

With several sections, name them per section (`Exam_2_scores_326_03.csv`) so
they do not overwrite each other. If the files are not in the inbox yet, the
Mac has not synced. Check the vault's sync log, not just the folder.

Copy both into the section's exam folder and unzip the evaluations into
**`evaluations/group<Form>/`**, where `<Form>` is the form letter in the
question labels (`A·Q1` → `groupA`, `B·Q1` → `groupB`). `reg-gradescope-stats`
reads the form from the folder name. With the wrong letter it still runs, but
it matches no rubric item and shows a `?` row for every column.

## 2. Check before anything goes to Canvas

Every check must pass. Stop and report if one fails.

1. **Every rostered student is graded.** Compare the `Status == Graded` student
   IDs with the section's `roster.csv`. Students with status `Missing` are not
   on the roster (dropped, or excused from exams); say who they are.
2. **No question score is blank.** A blank cell is an answer still ungraded.
3. **Each total equals the sum of its question scores.**
4. **Each question score equals its marked rubric items.** In every evaluation
   CSV, the item columns lie between `Submission Time` and `Adjustment`. After
   a blank line come trailer rows. `Point Values` holds the question's maximum
   in position 5 and then one value per rubric item, so item *k* is worth
   `PointValues[6 + k]`. Add the marked items plus any `Adjustment`, then
   compare with `Score`. Also check that every graded answer has at least one
   item marked.

Then write `exam<N>_scores.csv` (`last,first,sid,version,score,status`, sorted
by name, graded rows only), the same shape as earlier exams.

## 3. Item analysis

```sh
reg-gradescope-stats --eval-dir <exam>/evaluations --grading-note <exam>/GRADING_NOTE.md \
  --scores <exam>/exam<N>_scores.csv --out-dir <exam> \
  --course "CECS 326" --term fa26 --section 03 --exam "Exam 2" --link-grading-note
```

- **No `?` rows** in `ITEM_ANALYSIS.md`. If there are any, either
  the folder letter is wrong, or the grading note is older than the rubric
  (regenerate it with `reg-exam-build exam.build.yaml --grading-note-only`).
- **Review every `⚠ > key` row.** On a choice question it is a possible
  miskey: check the key against the source before calling it a misconception.
  On a written question's blank or off-topic item it only means many students
  skipped it.

## 4. Canvas

The section's Canvas course ID comes from its class note (`reg-canvas courses
--bind`).

1. **Create the assignment** if the section has none. Copy the settings of the
   earlier exam: group, points, no submissions. Set the due date to the exam's
   start time.

   ```sh
   reg-canvas assignment --term fa26 --vault-root <V> --course "CECS 326" --section 03 \
     --name "Exam 2" --points 50 --due 2026-11-10T15:30:00-08:00 \
     --group "Exams and Quizzes" --submission-types none --publish          # dry run
   … --apply
   ```

   Check that `post_manually` is true (manual posting), so pushed grades stay
   hidden until they are posted.
2. **Build the import.** Run `reg-canvas grades-export` for the section, then
   write `exam<N>_canvas-import.csv`. Use its first five columns plus one column
   headed `Exam 2 (<assignment id>)`, keyed on `SIS User ID`, and put the
   `Points Possible` row second. Report Canvas rows without a score, and scores
   without a Canvas row.
3. **Apply the section's standing rules for special students** before the dry
   run. Look in the class note and the semester note. A student may be
   excused (`EX`), get full marks, or be left blank, and the rule can differ by
   course. Check the student's earlier exam cell in Canvas, and follow it.
4. **Dry run, then show the instructor.**

   ```sh
   reg-canvas grades-push --term fa26 --vault-root <V> --course "CECS 326" --section 03 \
     --file <exam>/exam<N>_canvas-import.csv --only "Exam 2"
   ```

   Expect only empty cells to change (`— → score`). A changed existing value
   needs an explanation.
5. **On the instructor's go**, run the same command with `--apply`. Read the
   submissions back and compare every score with the file.
6. **Post** only when the instructor says so:

   ```sh
   reg-canvas grades-post --term fa26 --vault-root <V> --course "CECS 326" \
     --section 03 --assignment "Exam 2"     # read the counts, then add --apply
   ```

   The dry run should show every graded student as hidden. After `--apply` it
   reports how many grades became visible; expect none still hidden.

## 5. Records

- **Class note**: nothing to do. `grades-push --apply` and `grades-post
  --apply` write the exam's grading status onto its line in each section's
  class note. Run `reg-canvas class-notes` if grades changed in Canvas by hand.
- **Grade breakdown page**: render `archives/<term>-<sec>/assignments/exam<N>.md`
  with `reg-gradebook build` from a registry listing each exam's scores, note
  and analysis. Use paths relative to the registry file. Check first that the
  earlier exam's page comes out the same; only tie order may differ. Add the
  export time and "posted in Canvas <date>" to the source line.
- **Grading log**: add a "Posted in Canvas" note (checks, assignment ID, who
  said go).
- **Exam `PROVENANCE.md`**: add a results note per section and list the files
  kept.
- **Work journal and daily**: record the results, the hardest items, and any
  ruling the instructor made (quote it).
