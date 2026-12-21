"""Tests for recording grading status in class notes (``reg-canvas`` hooks)."""
from datetime import date
from pathlib import Path

import pytest

from lectern import canvas, class_note_grades as cng
from tests.test_c50 import SPEC_YAML
from tests.test_canvas import client_for

NOTE = """\
---
type: class-note
course: CECS 326
section: "01"
term: fa26
canvas:
  course-id: 77
updated: 2026-08-24T17:05:00-07:00
---

# CECS 326 §01

## ✓ Exams administered

_(compact list as exams ship)_

- **Exam 1** — [[exams/exam_1/PROVENANCE|Intro]] · built 2026-09-28 · 50 pts
- **Exam 3 (final)** — [[exams/exam_3/PROVENANCE|I/O]] · approved 2026-12-14

## ▲ Labs administered

_(compact list)_

## ⛁ Lectures delivered
"""

EXAM1 = {"id": 21, "name": "Exam 1", "points_possible": 50}
LAB2 = {"id": 22, "name": "Lab 2 - Concurrent Processing, Shared Memory, and Semaphores",
        "points_possible": 360}
WEEK = {"id": 23, "name": "Week 5 - Discussion", "points_possible": 5}
EXAM3 = {"id": 24, "name": "Exam 3", "points_possible": 50}


def subs(scores, posted="2026-12-08T03:00:00Z", graded="2026-12-08T01:00:00Z"):
    out = []
    for sc in scores:
        if sc == "EX":
            out.append({"score": None, "excused": True, "posted_at": posted, "graded_at": graded})
        else:
            out.append({"score": sc, "excused": False,
                        "posted_at": posted if sc is not None else None,
                        "graded_at": graded if sc is not None else None})
    return out


# ── mapping and rendering ────────────────────────────────────────────────────


@pytest.mark.parametrize("name,want", [
    ("Exam 2", cng.Item("exam", "Exam 2")),
    ("exam 3 ", cng.Item("exam", "Exam 3")),
    ("Lab 1 - Threads", cng.Item("lab", "Lab 1")),
    ("Final Exam", cng.Item("exam", "Final")),
    ("Week 5 - Discussion", None),
    ("Labyrinth", None),
])
def test_assignment_names_map_to_class_note_items(name, want):
    assert cng.item_for(name) == want


def test_a_posted_assignment_reports_counts_and_canvas_stats():
    st = cng.status_from_submissions(EXAM1, subs([40, 44, 50, "EX", None]))
    seg = cng.render_segment(st, date(2026, 1, 1))
    assert seg.startswith("✅ **grades posted 2026-12-0")
    assert "3 graded, 1 excused" in seg and "Canvas mean 44.7/50, median 44" in seg
    assert "1 ungraded" in seg and seg.endswith("Canvas assignment 21 %%reg-canvas%%")


def test_hidden_grades_say_so():
    st = cng.status_from_submissions(EXAM1, subs([40, 44], posted=None))
    assert "hidden from students" in cng.render_segment(st, date(2026, 1, 1))


def test_a_mostly_ungraded_assignment_is_not_called_posted():
    st = cng.status_from_submissions(LAB2, subs([360, None, None, None]))
    seg = cng.render_segment(st, date(2026, 1, 1))
    assert seg.startswith("◐ **partly graded, 1 of 4**") and "posted" not in seg


def test_nothing_graded_renders_nothing():
    st = cng.status_from_submissions(EXAM1, subs([None, None]))
    assert cng.render_segment(st, date(2026, 1, 1)) == ""


# ── writing the note ─────────────────────────────────────────────────────────


def seg(n):
    return f"✅ **grades posted 2026-12-0{n}** · 3 graded · Canvas assignment 21 %%reg-canvas%%"


def test_a_hand_written_line_gets_the_segment_appended_and_keeps_its_text():
    text, action = cng.apply_segment(NOTE, cng.Item("exam", "Exam 1"), seg(7), "Exam 1")
    assert action == "appended"
    line = next(l for l in text.splitlines() if l.startswith("- **Exam 1**"))
    assert line == ("- **Exam 1** — [[exams/exam_1/PROVENANCE|Intro]] · built 2026-09-28 "
                    "· 50 pts · " + seg(7))


def test_a_rerun_replaces_only_its_own_segment():
    once, _ = cng.apply_segment(NOTE, cng.Item("exam", "Exam 1"), seg(7), "Exam 1")
    twice, action = cng.apply_segment(once, cng.Item("exam", "Exam 1"), seg(8), "Exam 1")
    assert action == "updated" and seg(7) not in twice and twice.count(seg(8)) == 1
    assert "· built 2026-09-28 · 50 pts · " + seg(8) in twice
    same, action = cng.apply_segment(twice, cng.Item("exam", "Exam 1"), seg(8), "Exam 1")
    assert action == "unchanged" and same == twice


@pytest.mark.parametrize("before", [
    subs([360] + [None] * 61),              # partly graded
    subs([40, 45], posted=None),            # entered, hidden
    subs([40]) + subs([45], posted=None),   # some still hidden
    subs([40, 45]),                         # posted
], ids=["partly", "hidden", "some-hidden", "posted"])
def test_every_kind_of_status_is_replaced_by_the_next_one(before):
    """A "partly graded" status used to match nothing, so it stayed forever."""
    item = cng.Item("exam", "Exam 1")
    first = cng.render_segment(cng.status_from_submissions(EXAM1, before), date(2026, 12, 8))
    after = cng.render_segment(cng.status_from_submissions(EXAM1, subs([41, 42, 43])),
                               date(2026, 12, 21))
    text, _ = cng.apply_segment(NOTE, item, first, "Exam 1")
    text, action = cng.apply_segment(text, item, after, "Exam 1")
    line = next(l for l in text.split("\n") if l.startswith("- **Exam 1**"))
    assert action == "updated"
    assert line == ("- **Exam 1** — [[exams/exam_1/PROVENANCE|Intro]] · built 2026-09-28 · 50 pts"
                    " · " + after)


def test_a_label_with_a_parenthetical_still_matches():
    text, action = cng.apply_segment(NOTE, cng.Item("exam", "Exam 3"), seg(7), "Exam 3")
    assert action == "appended"
    assert "- **Exam 3 (final)** — [[exams/exam_3/PROVENANCE|I/O]] · approved 2026-12-14 · " \
           + seg(7) in text


def test_a_missing_line_is_added_under_the_right_heading():
    text, action = cng.apply_segment(NOTE, cng.Item("exam", "Exam 2"), seg(7), "Exam 2")
    assert action == "added"
    lines = text.splitlines()
    i = lines.index("- **Exam 2** — Exam 2 · " + seg(7))
    assert lines[i - 1].startswith("- **Exam 3 (final)**")


def test_an_empty_section_gets_its_first_line_after_the_placeholder():
    text, action = cng.apply_segment(NOTE, cng.Item("lab", "Lab 2"), seg(7), "Lab 2 - X")
    assert action == "added"
    lines = text.splitlines()
    i = lines.index("- **Lab 2** — Lab 2 - X · " + seg(7))
    assert lines[i - 2] == "_(compact list)_" and lines[i + 1] == ""
    assert lines[i + 2] == "## ⛁ Lectures delivered"


def test_a_note_without_the_heading_is_left_alone():
    text, action = cng.apply_segment("# CECS 326\n", cng.Item("exam", "Exam 1"), seg(7), "E")
    assert action == "no-section" and text == "# CECS 326\n"


def test_update_note_dry_run_writes_nothing_and_skips_discussions(tmp_path):
    note = tmp_path / "326-01-fa26.md"
    note.write_text(NOTE)
    assert cng.update_note(note, EXAM1, subs([40]), dry_run=True) == "appended"
    assert note.read_text() == NOTE
    assert cng.update_note(note, WEEK, subs([5])) == "skipped"
    assert note.read_text() == NOTE


def test_update_note_bumps_updated(tmp_path):
    note = tmp_path / "326-01-fa26.md"
    note.write_text(NOTE)
    assert cng.update_note(note, EXAM1, subs([40])) == "appended"
    assert "updated: 2026-08-24T17:05:00-07:00" not in note.read_text()


# ── reg-canvas ───────────────────────────────────────────────────────────────


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    (root / "classes" / "semesters").mkdir(parents=True)
    (root / "classes" / "semesters" / "fa26.spec.yaml").write_text(SPEC_YAML)
    (root / "classes" / "326").mkdir(parents=True)
    (root / "classes" / "326" / "326-01-fa26.md").write_text(NOTE)
    return root


def routes():
    return {
        ("GET", "courses/77/assignments"): [EXAM1, LAB2, WEEK, EXAM3],
        ("GET", "courses/77/assignments/21/submissions"): subs([40, 44, "EX"]),
        ("GET", "courses/77/assignments/22/submissions"): subs([300, 360], posted=None),
        ("GET", "courses/77/assignments/23/submissions"): subs([5, 5]),
        ("GET", "courses/77/assignments/24/submissions"): subs([None, None]),
    }


def args(vault, *more):
    return ["--term", "fa26", "--vault-root", str(vault), "--course", "CECS 326",
            "--section", "01", *more]


def test_class_notes_records_every_graded_exam_and_lab(vault, capsys):
    client, fake = client_for(routes())
    rc = canvas.main(["class-notes", *args(vault)], client=client)
    assert rc == 0 and fake.writes() == []
    text = (vault / "classes/326/326-01-fa26.md").read_text()
    assert "Canvas assignment 21 %%reg-canvas%%" in text            # Exam 1 appended
    assert "- **Lab 2** — Lab 2 - Concurrent" in text                 # Lab 2 added
    assert "hidden from students" in text
    assert "Week 5" not in text and "assignment 24" not in text       # skipped
    out = capsys.readouterr().out
    assert "2 line(s) changed" in out
    rc = canvas.main(["class-notes", *args(vault)], client=client)
    assert "class note already up to date" in capsys.readouterr().out


def test_class_notes_dry_run_writes_nothing(vault, capsys):
    client, _ = client_for(routes())
    before = (vault / "classes/326/326-01-fa26.md").read_text()
    canvas.main(["class-notes", *args(vault), "--dry-run"], client=client)
    assert (vault / "classes/326/326-01-fa26.md").read_text() == before
    assert "would change" in capsys.readouterr().out


def test_grades_post_apply_records_the_status_in_the_class_note(vault, capsys):
    client, fake = client_for(routes())
    rc = canvas.main(["grades-post", *args(vault), "--assignment", "Exam 1", "--apply"],
                     client=client)
    assert rc == 0 and fake.writes() == []        # nothing hidden: Canvas untouched
    assert "Canvas assignment 21 %%reg-canvas%%" in (
        vault / "classes/326/326-01-fa26.md").read_text()
    assert "class note 326-01-fa26.md: Exam 1 appended" in capsys.readouterr().out


def test_grades_post_dry_run_leaves_the_class_note_alone(vault):
    client, _ = client_for(routes())
    before = (vault / "classes/326/326-01-fa26.md").read_text()
    canvas.main(["grades-post", *args(vault), "--assignment", "Exam 1"], client=client)
    assert (vault / "classes/326/326-01-fa26.md").read_text() == before


def test_a_canvas_read_error_never_fails_the_command(vault, capsys):
    r = routes()
    del r[("GET", "courses/77/assignments/21/submissions")]
    client, _ = client_for(r)
    rc = canvas.main(["class-notes", *args(vault)], client=client)
    assert rc == 0 and "class note not updated" in capsys.readouterr().out
