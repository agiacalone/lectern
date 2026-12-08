"""reg-exam-noshow: the build register compared with Gradescope's scores export."""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import date
from pathlib import Path

import pytest

from lectern import exam_noshow as ns

GS_COLS = ["First Name", "Last Name", "SID", "Email", "Sections", "Total Score",
           "Max Points", "Status", "Submission ID"]


def gs_csv(rows, cols=GS_COLS) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow([r.get(c, "") for c in cols])
    return buf.getvalue()


def graded(first, last, sid, sub, section="Sec01"):
    return {"First Name": first, "Last Name": last, "SID": sid, "Sections": section,
            "Status": "Graded", "Submission ID": sub, "Total Score": "40.0"}


def missing(first, last, sid, section="Sec01"):
    return {"First Name": first, "Last Name": last, "SID": sid, "Sections": section,
            "Status": "Missing"}


def write_exam(tmp: Path, students, roster_ids=True) -> Path:
    """students: [(name, sid, form, serial)] -> exam.build.yaml path."""
    (tmp / "build").mkdir()
    with (tmp / "build" / "register.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "form", "canonical_name", "source_serial",
                    "student_serial", "output_pdf"])
        for name, _sid, form, serial in students:
            w.writerow([name, form, name.lower(), "AAAA0000", serial, f"{serial}.pdf"])
    with (tmp / "roster.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "student_id"] if roster_ids else ["name"])
        for name, sid, _form, _serial in students:
            w.writerow([name, sid] if roster_ids else [name])
    m = tmp / "exam.build.yaml"
    m.write_text("course: CECS 999\nterm: fa26\nexam: Exam 9\n"
                 "forms:\n  - { id: A, source: a.tex }\nroster: roster.csv\n")
    return m


STUDENTS = [
    ("Ada Lovelace", "011111111", "A", "1111AAAA"),
    ("Alan Turing", "022222222", "B", "2222BBBB"),
    ("Grace Hopper", "033333333", "A", "3333CCCC"),
]


def run(tmp, scores, *extra):
    m = write_exam(tmp, STUDENTS)
    return ns.main([str(m), "--scores", *map(str, scores), *extra])


def test_everyone_sat(tmp_path, capsys):
    f = tmp_path / "scores.csv"
    f.write_text(gs_csv([graded("Ada", "Lovelace", "011111111", "1"),
                         graded("Alan", "Turing", "22222222", "2"),  # Excel-trimmed SID
                         graded("Grace", "Hopper", "033333333", "3")]))
    assert run(tmp_path, [f]) == 0
    assert "3 on the register, 3 sat, 0 no-show(s)" in capsys.readouterr().out


def test_missing_student_is_a_no_show_with_the_unclaimed_serial(tmp_path, capsys):
    f = tmp_path / "scores.csv"
    f.write_text(gs_csv([graded("Ada", "Lovelace", "011111111", "1"),
                         missing("Alan", "Turing", "022222222"),
                         graded("Grace", "Hopper", "033333333", "3")]))
    assert run(tmp_path, [f]) == 0
    out = capsys.readouterr().out
    assert "2 sat, 1 no-show(s)" in out
    assert "022222222  Alan Turing  form B  serial 2222BBBB" in out


def test_version_set_missing_in_one_form_present_in_the_other(tmp_path, capsys):
    a = tmp_path / "A.csv"
    b = tmp_path / "B.csv"
    a.write_text(gs_csv([graded("Ada", "Lovelace", "011111111", "1"),
                         missing("Alan", "Turing", "022222222"),
                         graded("Grace", "Hopper", "033333333", "3")]))
    b.write_text(gs_csv([missing("Ada", "Lovelace", "011111111"),
                         graded("Alan", "Turing", "022222222", "2"),
                         missing("Grace", "Hopper", "033333333")]))
    assert run(tmp_path, [a, b]) == 0
    assert "3 sat, 0 no-show(s)" in capsys.readouterr().out


def test_version_set_zip_blank_status_and_each_submission_counted_once(tmp_path, capsys):
    combined_cols = GS_COLS + ["Version"]
    z = tmp_path / "Exam_9_Version_Set_Scores.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("Group_A_scores.csv", gs_csv([
            graded("Ada", "Lovelace", "011111111", "1"),
            missing("Alan", "Turing", "022222222"),
            missing("Grace", "Hopper", "033333333"),
            graded("unidentified", "student", "", "99")]))
        zf.writestr("Group_B_scores.csv", gs_csv([
            missing("Ada", "Lovelace", "011111111"),
            graded("Alan", "Turing", "022222222", "2"),
            missing("Grace", "Hopper", "033333333")]))
        # The combined export leaves Status blank for a student with no submission.
        zf.writestr("Version_Set_Scores.csv", gs_csv([
            graded("Ada", "Lovelace", "011111111", "1"),
            graded("Alan", "Turing", "022222222", "2"),
            {"First Name": "Grace", "Last Name": "Hopper", "SID": "033333333"},
            graded("unidentified", "student", "", "99")], combined_cols))
    assert run(tmp_path, [z]) == 0
    out = capsys.readouterr().out
    assert "2 sat, 1 no-show(s), 1 unmatched submission(s)" in out
    assert "Grace Hopper  form A  serial 3333CCCC" in out
    assert out.count("unmatched submission  99") == 1


def test_submission_from_a_student_with_no_paper(tmp_path, capsys):
    f = tmp_path / "scores.csv"
    f.write_text(gs_csv([graded("Ada", "Lovelace", "011111111", "1"),
                         graded("Alan", "Turing", "022222222", "2"),
                         graded("Grace", "Hopper", "033333333", "3"),
                         graded("Late", "Add", "044444444", "4"),
                         missing("Dropped", "Student", "055555555")]))
    assert run(tmp_path, [f]) == 0
    out = capsys.readouterr().out
    assert "not on the register  044444444  Late Add" in out
    assert "Dropped" not in out  # no paper, no submission: nothing to report


def test_student_missing_from_the_gradescope_roster(tmp_path, capsys):
    f = tmp_path / "scores.csv"
    f.write_text(gs_csv([graded("Ada", "Lovelace", "011111111", "1"),
                         graded("Grace", "Hopper", "033333333", "3")]))
    assert run(tmp_path, [f]) == 0
    assert "Alan Turing  form B  serial 2222BBBB  (not on the Gradescope roster)" \
        in capsys.readouterr().out


def test_roster_without_ids_matches_by_exact_name(tmp_path, capsys):
    m = write_exam(tmp_path, STUDENTS, roster_ids=False)
    f = tmp_path / "scores.csv"
    f.write_text(gs_csv([graded("Ada", "Lovelace", "011111111", "1"),
                         graded("Alan", "Turing", "022222222", "2"),
                         graded("Grace B.", "Hopper", "033333333", "3")]))
    assert ns.main([str(m), "--scores", str(f)]) == 0
    out = capsys.readouterr().out
    assert "2 sat, 0 no-show(s)" in out
    assert "unresolved  Grace Hopper" in out
    assert "not on the register  033333333  Grace B. Hopper" in out


def test_markdown_ledger(tmp_path, capsys):
    f = tmp_path / "scores.csv"
    f.write_text(gs_csv([graded("Ada", "Lovelace", "011111111", "1"),
                         missing("Alan", "Turing", "022222222"),
                         graded("Grace", "Hopper", "033333333", "3")]))
    out = tmp_path / "NOSHOW.md"
    assert run(tmp_path, [f], "--out", str(out)) == 0
    md = out.read_text()
    assert "visibility: private" in md
    assert "# No-show ledger · CECS 999 · fa26 · Exam 9" in md
    assert "| Alan Turing | 022222222 | Sec01 | B | `2222BBBB` |" in md


def test_markdown_with_nobody_absent():
    led = ns.Ledger(exam="X", expected=0)
    md = ns.render_markdown(led, today=date(2026, 12, 8))
    assert "None: every student on the register has a submission." in md
    assert "created: 2026-12-08" in md


def test_not_a_gradescope_csv(tmp_path, capsys):
    f = tmp_path / "scores.csv"
    f.write_text("name,score\nAda,40\n")
    assert run(tmp_path, [f]) == 2
    assert "not a Gradescope Download Grades CSV" in capsys.readouterr().err


def test_missing_register(tmp_path, capsys):
    m = tmp_path / "exam.build.yaml"
    m.write_text("course: CECS 999\nexam: Exam 9\nforms: []\n")
    f = tmp_path / "scores.csv"
    f.write_text(gs_csv([]))
    assert ns.main([str(m), "--scores", str(f)]) == 2
    assert "build the exam first" in capsys.readouterr().err


def test_missing_scores_file(tmp_path, capsys):
    assert run(tmp_path, [tmp_path / "nope.csv"]) == 2
    assert "scores file not found" in capsys.readouterr().err
