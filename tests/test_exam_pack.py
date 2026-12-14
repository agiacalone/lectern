"""Tests for lectern.exam_pack — multi-form + Gradescope orchestration."""
import csv
import shutil
import subprocess
from pathlib import Path

import pytest

from lectern.exam_pack import (
    ExamManifest, FormSpec, OutlineRow, PackResult,
    assign_forms, emit_bubble_products, emit_gradescope_roster,
    emit_grading_note, emit_region_products, load_manifest,
    _outline_answer, parse_outline_from_tex, run,
)

FIX = Path(__file__).parent / "fixtures" / "exam_pack"


def _has_pdflatex() -> bool:
    try:
        subprocess.run(["pdflatex", "--version"], capture_output=True, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


needs_latex = pytest.mark.skipif(not _has_pdflatex(), reason="pdflatex not installed")


def test_load_manifest_single():
    m = load_manifest(FIX / "manifest_single.yaml")
    assert m.course == "CECS 378"
    assert [f.id for f in m.forms] == ["A"]
    assert m.forms[0].source == (FIX / "form_a.tex")   # resolved relative to manifest
    assert m.individualized is False
    assert m.gradescope == "none"


def test_load_manifest_ab_resolves_roster_and_sources():
    m = load_manifest(FIX / "manifest_ab.yaml")
    assert [f.id for f in m.forms] == ["A", "B"]
    assert m.individualized is True
    assert m.roster == (FIX / "roster4.csv")
    assert m.assign == "alternating"
    assert m.gradescope == "region"


def test_load_manifest_rejects_duplicate_form_ids():
    with pytest.raises(SystemExit, match="duplicate form id"):
        load_manifest(FIX / "manifest_bad_dupe.yaml")


def test_load_manifest_individualized_requires_roster(tmp_path):
    (tmp_path / "f.tex").write_text("x")
    man = tmp_path / "m.yaml"
    man.write_text(
        "course: C\nterm: t\nexam: E\nforms:\n  - {id: A, source: f.tex}\n"
        "individualized: true\n"
    )
    with pytest.raises(SystemExit, match="individualized.*roster"):
        load_manifest(man)


def test_load_manifest_missing_source(tmp_path):
    man = tmp_path / "m.yaml"
    man.write_text("course: C\nterm: t\nexam: E\nforms:\n  - {id: A, source: nope.tex}\n")
    with pytest.raises(SystemExit, match="source not found"):
        load_manifest(man)


def test_load_manifest_bad_gradescope(tmp_path):
    (tmp_path / "f.tex").write_text("x")
    man = tmp_path / "m.yaml"
    man.write_text(
        "course: C\nterm: t\nexam: E\nforms:\n  - {id: A, source: f.tex}\n"
        "gradescope: pdf\n"
    )
    with pytest.raises(SystemExit, match="gradescope must be"):
        load_manifest(man)


def test_load_manifest_seeded_random_requires_seed(tmp_path):
    (tmp_path / "f.tex").write_text("x")
    (tmp_path / "r.csv").write_text("name\nA B\n")
    man = tmp_path / "m.yaml"
    man.write_text(
        "course: C\nterm: t\nexam: E\nforms:\n  - {id: A, source: f.tex}\n"
        "individualized: true\nroster: r.csv\nassign: seeded-random\n"
    )
    with pytest.raises(SystemExit, match="seeded-random requires assign_seed"):
        load_manifest(man)


NAMES = ["Barbara Gordon", "Lucius Fox", "Kate Kane", "Pamela Isley"]


def test_assign_alternating_balanced_and_sorted():
    out = assign_forms(NAMES, ["A", "B"], "alternating", None)
    # round-robin over canonical-name-sorted order
    assert sorted(out) == sorted(NAMES)
    counts = {"A": 0, "B": 0}
    for f in out.values():
        counts[f] += 1
    assert abs(counts["A"] - counts["B"]) <= 1


def test_assign_alternating_is_deterministic():
    a = assign_forms(NAMES, ["A", "B"], "alternating", None)
    b = assign_forms(list(reversed(NAMES)), ["A", "B"], "alternating", None)
    assert a == b  # input order must not matter (sorted internally)


def test_assign_seeded_random_same_seed_same_split():
    a = assign_forms(NAMES, ["A", "B"], "seeded-random", "seed-1")
    b = assign_forms(NAMES, ["A", "B"], "seeded-random", "seed-1")
    c = assign_forms(NAMES, ["A", "B"], "seeded-random", "seed-0")
    assert a == b
    assert a != c or len(set(a.values())) == 1  # different seed => (very likely) different split


def test_assign_every_form_gives_all_forms_to_all():
    out = assign_forms(NAMES, ["A", "B"], "every-form", None)
    # every-form is represented as name -> sorted list of all form ids
    assert all(out[n] == ["A", "B"] for n in NAMES)


def test_parse_outline_extracts_points_type_answer():
    rows = parse_outline_from_tex((FIX / "form_a.tex").read_text())
    assert rows[0].q_num == 1
    assert rows[0].points == 2
    assert rows[0].type == "mc"
    assert rows[0].answer == "a"
    assert rows[1].type == "tf"
    assert rows[1].answer.lower() == "true"


def test_parse_outline_total_points():
    rows = parse_outline_from_tex((FIX / "form_a.tex").read_text())
    assert sum(r.points for r in rows) == 3


def test_parse_outline_mixed_types():
    rows = parse_outline_from_tex((FIX / "outline_sample.tex").read_text())
    assert [r.type for r in rows] == ["mc", "tf", "code", "fib"]
    assert [r.points for r in rows] == [2, 1, 2, 2]
    assert [r.q_num for r in rows] == [1, 2, 3, 4]
    assert rows[0].answer == "a"
    assert rows[1].answer.lower().startswith("false")
    assert rows[3].type == "fib"
    assert sum(r.points for r in rows) == 7


def test_parse_outline_captures_name_rubric_and_full_fib_answer():
    tex = (FIX / "annotated_sample.tex").read_text()
    rows = parse_outline_from_tex(tex)
    assert [r.q_num for r in rows] == [1, 2, 3, 4]
    # names from % name:
    assert rows[0].name == "CIA — confidentiality"
    assert rows[3].name == "FIB — Shannon goals"
    # authored rubric where present
    assert rows[0].rubric == "Correct = (a). 2 pts all-or-nothing."
    assert rows[3].rubric == "1 pt per blank."
    # type-aware answers
    assert rows[0].type == "mc" and rows[0].answer == "a"
    assert rows[1].type == "tf" and rows[1].answer == "True"
    assert rows[2].type == "code" and rows[2].answer == "False"
    # FIB keeps BOTH blanks (regression: used to truncate to "confusion;")
    assert rows[3].type == "fib" and rows[3].answer == "confusion; diffusion"


def test_missing_name_errors_with_question_number(tmp_path):
    tex = (
        "\\begin{document}\\begin{enumerate}\n"
        "\\item \\textit{(2 pts)}~No name here.\n"
        "  \\ifanswers \\textbf{Answer:} a \\fi\n"
        "\\end{enumerate}\\end{document}"
    )
    with pytest.raises(SystemExit, match="question 1"):
        parse_outline_from_tex(tex)


def test_missing_rubric_on_fib_errors(tmp_path):
    tex = (
        "\\begin{document}\\begin{enumerate}\n"
        "% name: FIB no rubric\n"
        "\\item \\textit{(2 pts)}~\\textsc{Fill in the blank.}~x \\rule[-2pt]{2cm}{0.4pt}.\n"
        "  \\ifanswers \\textbf{Answer:} foo \\fi\n"
        "\\end{enumerate}\\end{document}"
    )
    with pytest.raises(SystemExit, match="rubric.*question 1"):
        parse_outline_from_tex(tex)


SA_TEX = (
    "\\begin{document}\\begin{enumerate}\n"
    "% name: reading q1\n"
    "% rubric: 3 pts additive.\n"
    "\\item \\textit{(3 pts)}~\\textsc{Short answer.}~Why?\n"
    "  \\ifanswers \\textit{Key:} because.\n"
    "    \\begin{itemize}\\item \\textbf{+3}~Says why \\textit{(Why)}\\end{itemize}\n"
    "  \\else \\writelines{5} \\fi\n"
    "\\end{enumerate}\\end{document}"
)


def test_short_answer_is_its_own_type():
    # Regression: a written question with answer lines fell through to "mc",
    # so the grading note and the Gradescope title called it multiple choice.
    (row,) = parse_outline_from_tex(SA_TEX)
    assert row.type == "sa"


def test_answer_lines_alone_make_a_short_answer():
    tex = SA_TEX.replace("\\textsc{Short answer.}~", "")
    assert parse_outline_from_tex(tex)[0].type == "sa"


def test_mc_with_work_lines_stays_mc():
    tex = (
        "\\begin{document}\\begin{enumerate}\n"
        "% name: MC show work\n"
        "\\item \\textit{(2 pts)}~pick \\correctchoice{x} \\writelines{2}\n"
        "  \\ifanswers \\textbf{Answer:} a \\fi\n"
        "\\end{enumerate}\\end{document}"
    )
    assert parse_outline_from_tex(tex)[0].type == "mc"


def test_missing_rubric_on_short_answer_errors():
    with pytest.raises(SystemExit, match="rubric.*sa question 1"):
        parse_outline_from_tex(SA_TEX.replace("% rubric: 3 pts additive.\n", ""))


def test_mc_default_rubric_when_unannotated():
    tex = (
        "\\begin{document}\\begin{enumerate}\n"
        "% name: MC default\n"
        "\\item \\textit{(3 pts)}~pick \\correctchoice{x}\n"
        "  \\ifanswers \\textbf{Answer:} b \\fi\n"
        "\\end{enumerate}\\end{document}"
    )
    rows = parse_outline_from_tex(tex)
    assert rows[0].rubric == "Correct = b (3 pts, all-or-nothing)."



@pytest.mark.parametrize("raw,qtype,want", [
    ("True", "tf", "True"),
    ("a (True)", "tf", "True"),
    ("b (False) --- 2^128 is out of reach", "tf", "False"),
    ("F", "tf", "False"),
    ("a (True)", "code", "True"),
    ("b) false", "code", "False"),
    # a code answer that only mentions "true" later is not a verdict
    ("deadlock, since the condition stays true", "code", "deadlock,"),
    ("b", "mc", "b"),
    ("confusion; diffusion", "fib", "confusion; diffusion"),
])
def test_outline_answer_normalizes_verdicts(raw, qtype, want):
    assert _outline_answer(raw, qtype) == want


def test_letter_prefixed_tf_reveal_gets_credit_in_grading_note(tmp_path):
    tex = (
        "\\begin{document}\\begin{enumerate}\n"
        "% name: Shor vs. AES-256\n"
        "\\item \\textit{(1 pts)}~Shor breaks AES-256. \\textsc{T / F}\n"
        "  \\ifanswers \\textbf{Answer:} b (False) \\fi\n"
        "\\end{enumerate}\\end{document}"
    )
    rows = parse_outline_from_tex(tex)
    assert rows[0].type == "tf" and rows[0].answer == "False"
    text = _note(tmp_path, rows)
    assert "| 0 | `A·Q1·T` | True |" in text and "| +1 | `A·Q1·F` | False |" in text


OUTLINE = [
    OutlineRow(1, 2, "mc", "a"),
    OutlineRow(2, 1, "tf", "True"),
    OutlineRow(3, 2, "fib", "confusion; diffusion"),
]


def test_emit_bubble_products_schema(tmp_path):
    paths = emit_bubble_products("A", OUTLINE, tmp_path)
    key = tmp_path / "A_bubble_key.csv"
    assert key in paths and key.exists()
    rows = list(csv.DictReader(key.open()))
    assert rows[0] == {"version": "A", "q_num": "1", "answer": "a", "points": "2"}
    assert len(rows) == 3


def test_emit_gradescope_roster_columns(tmp_path):
    roster = tmp_path / "roster.csv"
    roster.write_text("name,student_id\nBruce Wayne,001\nDick M Grayson,002\n")
    out = emit_gradescope_roster(roster, tmp_path)
    rows = list(csv.DictReader(out.open()))
    assert list(rows[0].keys()) == ["First Name", "Last Name", "SID", "Email"]
    assert rows[0]["First Name"] == "Bruce"
    assert rows[0]["Last Name"] == "Wayne"
    assert rows[1]["First Name"] == "Dick M"     # all-but-last token = first/middle
    assert rows[1]["Last Name"] == "Grayson"
    assert rows[0]["SID"] == "001"
    assert rows[0]["Email"] == ""                # email not carried — left blank


MC_BLOCK = r"""\textit{(2 pts)} Which property?
  \begin{enumerate}[label=(\alph*)]
    \item \wrongchoice{Confidentiality}
    \item \correctchoice{Availability}
    \item \wrongchoice{Integrity \texttt{x}}
  \end{enumerate}
"""

CODE_BLOCK = r"""\textit{(3 pts)} Explain.
  \ifanswers \par\smallskip \textbf{Gradescope rubric} \textit{(additive, 3 pts):}
    \begin{itemize}[noitemsep]
      \item \textbf{+1}~Names deadlock \textit{(Outcome)}
      \item \textbf{+0}~Calls it ``starvation'' \textit{(Outcome)}
      \item \textbf{+2}~Global lock order \textit{(Fix)} \textit{(only one counts)}
      \item \textbf{+0}~Blank / off-topic \textit{(catchall)}
    \end{itemize}
  \fi
"""


def _note(tmp_path, a, b=None, orders=None):
    forms = [FormSpec("A", tmp_path / "A.tex")] + ([FormSpec("B", tmp_path / "B.tex")] if b else [])
    man = ExamManifest(course="CECS 378", term="su26", exam="Exam 1", forms=forms,
                       gradescope="region", points=4)
    outlines = {"A": a, **({"B": b} if b else {})}
    return emit_grading_note(man, outlines, {"A": 4, "B": 4}, tmp_path, orders).read_text()


def test_emit_grading_note_structure(tmp_path):
    a = [
        OutlineRow(1, 2, "mc", "b", "CIA — availability", "", block=MC_BLOCK),
        OutlineRow(2, 2, "fib", "confusion; diffusion", "FIB — Shannon", "1 pt/blank."),
    ]
    b = [OutlineRow(1, 2, "mc", "c", "CIA — availability", "")]
    text = _note(tmp_path, a, b)
    assert "type: grading-note" in text
    assert "tags: [teaching, cecs-378, exam, gradescope, answer-key, internal]" in text
    assert "## Form A" in text and "## Form B" in text
    assert "4 pts · 2 questions · 2 forms (A/B) · 4 pages/exam" in text
    assert "Version Set" in text and "length = 4 pages" in text
    assert "[!warning] Internal" in text
    # every MC choice is a row; only the keyed one carries credit
    assert "#### A·Q1 · CIA — availability · 2 pts · MC" in text
    assert "| 0 | `A·Q1·a` | (a) Confidentiality |" in text
    assert "| +2 | `A·Q1·b` | (b) Availability |" in text
    assert "| 0 | `A·Q1·c` | (c) Integrity x |" in text
    assert "| 0 | `A·Q1·none` | No answer / multiple marks |" in text
    # FIB: one credited row per blank, plus the strict-order row
    assert "*Scoring:* 1 pt/blank." in text
    assert "| +1 | `A·Q2·b1` | blank 1 = “confusion” |" in text
    assert "| +1 | `A·Q2·b2` | blank 2 = “diffusion” |" in text
    assert "`A·Q2·order`" in text


def test_grading_note_single_form_and_order_any(tmp_path):
    a = [OutlineRow(1, 2, "fib", "56; 128", "FIB — key sizes", "1 pt/blank.")]
    text = _note(tmp_path, a, orders={"A": {1: "any"}})
    assert "single form A" in text and "Version Set" not in text
    assert "`A·Q1·order`" not in text


def test_grading_note_tf_and_code_true_false(tmp_path):
    a = [OutlineRow(1, 1, "tf", "False", "T/F", ""),
         OutlineRow(2, 2, "code", "False", "Code T/F", "2 pts, all-or-nothing.")]
    text = _note(tmp_path, a)
    assert "| 0 | `A·Q1·T` | True |" in text and "| +1 | `A·Q1·F` | False |" in text
    assert "| +2 | `A·Q2·false` | False |" in text and "| 0 | `A·Q2·true` | True |" in text


def test_grading_note_uses_authored_gradescope_rubric(tmp_path):
    a = [OutlineRow(1, 3, "code", "deadlock", "Code — lock order", "3 pts additive.",
                    block=CODE_BLOCK)]
    text = _note(tmp_path, a)
    assert "| +1 | `A·Q1·r1` | Names deadlock [Outcome] |" in text
    assert "| 0 | `A·Q1·r2` | Calls it “starvation” [Outcome] |" in text
    assert "| +2 | `A·Q1·r3` | Global lock order [Fix; only one counts] |" in text
    assert "| 0 | `A·Q1·r4` | Blank / off-topic [catchall] |" in text
    assert "`A·Q1·none`" not in text   # the authored catchall replaces it
    assert "\\" not in text


def test_grading_note_short_answer(tmp_path):
    a = [OutlineRow(1, 3, "sa", "", "reading q1", "3 pts additive.", block=CODE_BLOCK)]
    text = _note(tmp_path, a)
    assert "A·Q1 · reading q1 · 3 pts · SA" in text
    assert "*Scoring:* 3 pts additive." in text
    assert "| +1 | `A·Q1·r1` | Names deadlock [Outcome] |" in text
    # with no authored rubric there is still an item to apply for credit
    bare = _note(tmp_path, [OutlineRow(1, 3, "sa", "", "essay", "Whole or nothing.")])
    assert "| +3 | `A·Q1·full` | Full credit (see Scoring) |" in bare
    assert "`A·Q1·none`" in bare


def test_grading_note_round_trips_through_stats_parser(tmp_path):
    from lectern.gradescope_stats import parse_grading_note
    a = [OutlineRow(1, 2, "mc", "b", "CIA — availability", "", block=MC_BLOCK),
         OutlineRow(2, 3, "code", "deadlock", "Code — lock order", "3 pts.", block=CODE_BLOCK)]
    _note(tmp_path, a)
    parsed = parse_grading_note(tmp_path / "GRADING_NOTE.md")
    assert parsed["A"][1]["pts"] == 2 and parsed["A"][1]["type"] == "MC"
    assert [k for _, k, _ in parsed["A"][1]["items"]] == ["A·Q1·a", "A·Q1·b", "A·Q1·c", "A·Q1·none"]
    assert len(parsed["A"][2]["items"]) == 4


def test_grading_note_writes_rubric_json(tmp_path):
    import json
    a = [OutlineRow(1, 2, "mc", "b", "CIA — availability", "", block=MC_BLOCK),
         OutlineRow(2, 3, "fib", "56; 128", "FIB — key sizes", "3 pts; see blanks."),
         OutlineRow(3, 3, "code", "deadlock", "Code — lock order", "3 pts.", block=CODE_BLOCK)]
    b = [OutlineRow(1, 2, "mc", "c", "CIA — availability", "")]
    _note(tmp_path, a, b)
    data = json.loads((tmp_path / "gradescope" / "rubric.json").read_text())
    assert data["schema"] == "lectern.gradescope-rubric/1"
    assert data["scoring"] == "positive"
    assert [f["id"] for f in data["forms"]] == ["A", "B"]
    q1 = data["forms"][0]["questions"][0]
    assert q1["label"] == "A·Q1" and q1["points"] == 2
    assert q1["title"] == "A·Q1 · CIA — availability · 2 pts · MC"
    assert [(i["key"], i["points"]) for i in q1["items"]] == [
        ("A·Q1·a", 0), ("A·Q1·b", 2), ("A·Q1·c", 0), ("A·Q1·none", 0)]
    assert q1["items"][1]["description"] == "(b) Availability"
    # uneven blanks (3 pts over 2): tiers, not per-blank shares
    q2 = data["forms"][0]["questions"][1]
    assert q2["tiered"] is True
    assert [(i["key"], i["points"]) for i in q2["items"]] == [
        ("A·Q2·all", 3), ("A·Q2·1of2", 1.5), ("A·Q2·order", 0), ("A·Q2·wrong", 0), ("A·Q2·none", 0)]
    assert q2["scoring"] == "3 pts; see blanks. Tiers: all 2 blanks correct → 3 pts; 1 of 2 → 1.5 pts."
    assert not any("reference_only" in i for q in data["forms"][0]["questions"] for i in q["items"])
    # authored rubric: items verbatim, no LaTeX
    q3 = data["forms"][0]["questions"][2]
    assert q3["items"][2] == {"key": "A·Q3·r3", "points": 2,
                              "description": "Global lock order [Fix; only one counts]"}
    # every rubric.json row is a GRADING_NOTE.md row, in the same order
    from lectern.gradescope_stats import parse_grading_note
    note = parse_grading_note(tmp_path / "GRADING_NOTE.md")
    for f in data["forms"]:
        for q in f["questions"]:
            assert [i["key"] for i in q["items"]] == \
                [k for _, k, _ in note[f["id"]][q["number"]]["items"]]


def test_uneven_fib_is_scored_in_tiers(tmp_path):
    import json
    from lectern.gradescope_stats import parse_grading_note
    # 326 Fa26: the authored caption said "1 pt per blank" on a 2-pt, 3-blank fill
    a = [OutlineRow(8, 2, "fib", "virus; worm; trojan", "FIB — malware kinds",
                    "Answer: virus ; worm ; trojan. 1 pt per blank, 0.67 each across 3 (2 pts total).")]
    text = _note(tmp_path, a)
    q = json.loads((tmp_path / "gradescope" / "rubric.json").read_text())["forms"][0]["questions"][0]
    assert [(i["key"], i["points"], i["description"]) for i in q["items"]] == [
        ("A·Q8·all", 2, "All 3 blanks correct: virus, worm, trojan"),
        ("A·Q8·2of3", 1, "2 of 3 blanks correct"),
        ("A·Q8·1of3", 0, "1 of 3 blanks correct"),
        ("A·Q8·order", 0, "Incorrect order / wrong mapping (right values, wrong blanks)"),
        ("A·Q8·wrong", 0, "Incorrect: no blank matches"),
        ("A·Q8·none", 0, "No answer / multiple marks")]
    assert q["scoring"] == ("Answer: virus ; worm ; trojan. "
                            "Tiers: all 3 blanks correct → 2 pts; 2 of 3 → 1 pt; 1 of 3 → 0 pts.")
    assert "1 pt per blank" not in text and "0.67" not in text
    assert "> [!warning] Tiers generated: 2 pts do not divide evenly across 3 blanks." in text
    # the note's tier rows parse for reg-gradescope-stats, half points included
    assert [k for _, k, _ in parse_grading_note(tmp_path / "GRADING_NOTE.md")["A"][8]["items"]] == \
        ["A·Q8·all", "A·Q8·2of3", "A·Q8·1of3", "A·Q8·order", "A·Q8·wrong", "A·Q8·none"]


def test_tier_points_rule():
    from lectern.grading_note import tier_points
    # whole or half point when the linear share is one, else rounded down to a whole point
    assert [tier_points(2, k, 3) for k in (2, 1)] == [1, 0]
    assert [tier_points(3, k, 2) for k in (1,)] == [1.5]
    assert [tier_points(5, k, 4) for k in (3, 2, 1)] == [3, 2.5, 1]


def test_even_fib_keeps_per_blank_rows_and_caption(tmp_path):
    import json
    a = [OutlineRow(1, 2, "fib", "a; b", "FIB — two", "1 pt per blank.")]
    _note(tmp_path, a)
    q = json.loads((tmp_path / "gradescope" / "rubric.json").read_text())["forms"][0]["questions"][0]
    assert [i["key"] for i in q["items"]][:2] == ["A·Q1·b1", "A·Q1·b2"]
    # a wrong answer has its own +0 item, before "No answer"; points total unchanged
    assert [(i["key"], i["points"], i["description"]) for i in q["items"]][-3:] == [
        ("A·Q1·order", 0, "Incorrect order / wrong mapping (right values, wrong blanks)"),
        ("A·Q1·wrong", 0, "Incorrect: neither blank matches"),
        ("A·Q1·none", 0, "No answer / multiple marks")]
    assert sum(i["points"] for i in q["items"]) == 2
    assert q["scoring"] == "1 pt per blank." and "tiered" not in q


def test_emit_region_products_copies_and_outlines(tmp_path):
    blank = tmp_path / "A.pdf"; blank.write_bytes(b"%PDF-1.4 blank")
    key = tmp_path / "A_key.pdf"; key.write_bytes(b"%PDF-1.4 key")
    gs = tmp_path / "gs"
    paths = emit_region_products("A", blank, key, OUTLINE, gs)
    assert (gs / "A_template.pdf").read_bytes() == b"%PDF-1.4 blank"
    assert (gs / "A_answer_key.pdf").read_bytes() == b"%PDF-1.4 key"
    assert (gs / "A_outline.csv").exists()
    assert {p.name for p in paths} == {"A_template.pdf", "A_answer_key.pdf", "A_outline.csv"}


def _manifest(tmp_path, **over):
    """Copy fixtures into tmp and write a manifest; return its path."""
    for f in ("form_a.tex", "form_b.tex", "roster4.csv"):
        shutil.copy(FIX / f, tmp_path / f)
    lines = ["course: CECS 378", "term: su26", "exam: Exam 1", "forms:",
             "  - {id: A, source: form_a.tex}"]
    if over.get("two_forms"):
        lines.append("  - {id: B, source: form_b.tex}")
    lines.append(f"individualized: {str(over.get('individualized', False)).lower()}")
    if over.get("individualized"):
        lines.append("roster: roster4.csv")
        lines.append(f"assign: {over.get('assign', 'alternating')}")
    lines.append(f"gradescope: {over.get('gradescope', 'none')}")
    if over.get("print_layout"):
        lines.append(f"print_layout: {over['print_layout']}")
    man = tmp_path / "exam.build.yaml"
    man.write_text("\n".join(lines) + "\n")
    return man


@needs_latex
def test_run_emits_grading_note(tmp_path):
    shutil.copytree(FIX, tmp_path / "fix")
    fixd = tmp_path / "fix"
    m = load_manifest(fixd / "manifest_ab.yaml")
    result = run(m, fixd)
    note = fixd / "GRADING_NOTE.md"
    assert note.exists()
    assert result.grading_note == note
    text = note.read_text()
    assert "## Form A" in text and "## Form B" in text
    assert "type: grading-note" in text


@needs_latex
def test_run_single_plain(tmp_path):
    m = load_manifest(_manifest(tmp_path))
    res = run(m, tmp_path)
    assert (res.build_dir / "A.pdf").exists()
    assert (res.build_dir / "A_key.pdf").exists()
    assert res.register_csv is None
    assert res.student_pdf_count == 0


@needs_latex
def test_run_single_individualized_register(tmp_path):
    m = load_manifest(_manifest(tmp_path, individualized=True))
    res = run(m, tmp_path)
    rows = list(csv.DictReader(res.register_csv.open()))
    assert len(rows) == 4
    assert {r["form"] for r in rows} == {"A"}
    assert res.student_pdf_count == 4


@needs_latex
def test_run_individualized_prefills_student_id(tmp_path):
    """Pack mode threads the roster's student_id onto each student's exam."""
    import pdfplumber

    m = load_manifest(_manifest(tmp_path, individualized=True))
    res = run(m, tmp_path)
    rows = list(csv.DictReader(res.register_csv.open()))
    barbara = next(r for r in rows if r["name"] == "Barbara Gordon")
    with pdfplumber.open(res.build_dir / barbara["output_pdf"]) as f:
        text = f.pages[0].extract_text() or ""
    assert "Barbara Gordon" in text, f"name missing: {text!r}"
    assert "000000001" in text, f"student_id missing: {text!r}"


@needs_latex
def test_run_ab_individualized_splits_roster(tmp_path):
    m = load_manifest(_manifest(tmp_path, two_forms=True, individualized=True))
    res = run(m, tmp_path)
    rows = list(csv.DictReader(res.register_csv.open()))
    assert len(rows) == 4                          # one copy per student
    assert {r["form"] for r in rows} == {"A", "B"} # both forms used
    counts = {"A": 0, "B": 0}
    for r in rows:
        counts[r["form"]] += 1
    assert abs(counts["A"] - counts["B"]) <= 1     # balanced split
    serials = [r["student_serial"] for r in rows]
    assert len(set(serials)) == len(serials)       # serials unique


@needs_latex
def test_run_ab_region_products(tmp_path):
    m = load_manifest(_manifest(tmp_path, two_forms=True, gradescope="region"))
    res = run(m, tmp_path)
    gs = res.gradescope_dir
    for fid in ("A", "B"):
        assert (gs / f"{fid}_template.pdf").exists()
        assert (gs / f"{fid}_answer_key.pdf").exists()
        assert (gs / f"{fid}_outline.csv").exists()


@needs_latex
def test_run_determinism_same_split(tmp_path):
    m = load_manifest(_manifest(tmp_path, two_forms=True, individualized=True))
    r1 = run(m, tmp_path)
    split1 = {row["name"]: row["form"] for row in csv.DictReader(r1.register_csv.open())}
    r2 = run(m, tmp_path)
    split2 = {row["name"]: row["form"] for row in csv.DictReader(r2.register_csv.open())}
    assert split1 == split2


@needs_latex
def test_run_register_sorted_by_surname(tmp_path):
    m = load_manifest(_manifest(tmp_path, two_forms=True, individualized=True))
    res = run(m, tmp_path)
    names = [row["name"] for row in csv.DictReader(res.register_csv.open())]
    # roster4 has no lms_name column: the last token is the surname
    assert names == ["Lucius Fox", "Barbara Gordon", "Pamela Isley", "Kate Kane"]


@needs_latex
def test_run_print_order_uses_lms_name_surname(tmp_path):
    """lms_name ("Last,First") keeps a two-word surname whole, so "Ramirez
    Wayne" files under R, not under W as the last token would put it."""
    man = _manifest(tmp_path, individualized=True)
    (tmp_path / "roster4.csv").write_text(
        "name,student_id,lms_name\n"
        "Renee Ramirez Wayne,000000001,\"Ramirez Wayne,Renee\"\n"
        "Harvey Dent,000000002,\"Dent,Harvey\"\n"
        "Selina Kyle,000000003,\"Kyle,Selina\"\n"
    )
    res = run(load_manifest(man), tmp_path)
    names = [row["name"] for row in csv.DictReader(res.register_csv.open())]
    assert names == ["Harvey Dent", "Selina Kyle", "Renee Ramirez Wayne"]


def test_emit_gradescope_roster_prefers_lms_name(tmp_path):
    roster = tmp_path / "roster.csv"
    roster.write_text('name,student_id,lms_name\n'
                      'Leslie Ann Thompkins Vale,001,"Thompkins Vale,Leslie Ann"\n')
    rows = list(csv.DictReader(emit_gradescope_roster(roster, tmp_path).open()))
    assert rows[0]["First Name"] == "Leslie Ann"
    assert rows[0]["Last Name"] == "Thompkins Vale"


@needs_latex
def test_single_layout_is_default_one_combined_pdf(tmp_path):
    """Default print_layout=single: ONE combined PDF across all forms, no
    per-form A_combined/B_combined, per-student copies tucked under build/.parts/."""
    from lectern.exam_pack import _pdf_page_count

    m = load_manifest(_manifest(tmp_path, two_forms=True, individualized=True))
    assert m.print_layout == "single"
    res = run(m, tmp_path)

    combos = sorted(res.build_dir.glob("*_combined.pdf"))
    assert len(combos) == 1, f"expected exactly one combined PDF, got {[p.name for p in combos]}"
    assert res.combined_pdf == combos[0]
    assert not (res.build_dir / "A_combined.pdf").exists()
    assert not (res.build_dir / "B_combined.pdf").exists()

    # per-student copies are intermediates under .parts/, not loose in build/
    parts = res.build_dir / ".parts"
    assert parts.is_dir()
    student_pdfs = list(parts.glob("*.pdf"))
    assert len(student_pdfs) == 4
    assert not list(res.build_dir.glob("A_*_*.pdf")), "loose per-student PDFs leaked into build/"

    # combined page count == sum of the per-student copies (all four merged)
    assert _pdf_page_count(res.combined_pdf) == sum(_pdf_page_count(p) for p in student_pdfs)

    # register is the index INTO the combined PDF: output_pdf points at .parts/, surname order
    rows = list(csv.DictReader(res.register_csv.open()))
    assert len(rows) == 4
    assert all(r["output_pdf"].startswith(".parts/") for r in rows)
    assert [r["name"] for r in rows] == ["Lucius Fox", "Barbara Gordon", "Pamela Isley", "Kate Kane"]
    # output_pdf must resolve relative to build/ (what reg-exam-verify --dir build/ does)
    assert all((res.build_dir / r["output_pdf"]).is_file() for r in rows)


@needs_latex
def test_per_form_layout_restores_legacy_stacks(tmp_path):
    """print_layout=per-form keeps the old behavior: one combined stack per form,
    per-student PDFs loose in build/, no single combined, no .parts/."""
    m = load_manifest(_manifest(tmp_path, two_forms=True, individualized=True,
                                print_layout="per-form"))
    assert m.print_layout == "per-form"
    res = run(m, tmp_path)
    assert (res.build_dir / "A_combined.pdf").exists()
    assert (res.build_dir / "B_combined.pdf").exists()
    assert res.combined_pdf is None
    assert not (res.build_dir / ".parts").exists()


def test_load_manifest_rejects_bad_print_layout(tmp_path):
    man = _manifest(tmp_path, two_forms=True, individualized=True, print_layout="bogus")
    with pytest.raises(SystemExit):
        load_manifest(man)


@needs_latex
def test_cli_dispatches_yaml_to_pack(tmp_path):
    from lectern.exam_build import main
    for f in ("form_a.tex", "roster4.csv"):
        shutil.copy(FIX / f, tmp_path / f)
    man = tmp_path / "exam.build.yaml"
    man.write_text(
        "course: C\nterm: su26\nexam: E\nforms:\n  - {id: A, source: form_a.tex}\n"
        "individualized: true\nroster: roster4.csv\ngradescope: bubble\n"
    )
    rc = main([str(man)])
    assert rc == 0
    assert (tmp_path / "build" / "register.csv").exists()
    assert (tmp_path / "gradescope" / "A_bubble_key.csv").exists()


@needs_latex
def test_cli_tex_path_unchanged(tmp_path):
    """A .tex source must still hit the legacy variant builder, not pack mode."""
    from lectern.exam_build import main
    shutil.copy(Path(__file__).parent / "fixtures" / "exam_archive" / "dummy_exam.tex",
                tmp_path / "exam.tex")
    rc = main([str(tmp_path / "exam.tex")])
    assert rc == 0
    assert (tmp_path / "exam.pdf").exists()          # legacy output location
    assert not (tmp_path / "build").exists()         # NOT pack mode


@needs_latex
def test_cli_relative_manifest_path(tmp_path, monkeypatch):
    """A relative manifest path must not crash the summary print (regression)."""
    from lectern.exam_build import main
    for f in ("form_a.tex", "roster4.csv"):
        shutil.copy(FIX / f, tmp_path / f)
    (tmp_path / "exam.build.yaml").write_text(
        "course: C\nterm: su26\nexam: E\nforms:\n  - {id: A, source: form_a.tex}\n"
        "individualized: true\nroster: roster4.csv\n"
    )
    monkeypatch.chdir(tmp_path)
    rc = main(["exam.build.yaml"])   # relative path
    assert rc == 0
    assert (tmp_path / "build" / "register.csv").exists()


def test_grading_note_only_cli_writes_note_without_pdfs(tmp_path):
    from lectern.exam_build import main as build_main
    shutil.copytree(FIX, tmp_path / "fix")
    fixd = tmp_path / "fix"
    assert build_main([str(fixd / "manifest_ab.yaml"), "--grading-note-only"]) == 0
    text = (fixd / "GRADING_NOTE.md").read_text()
    assert "## Form A" in text and "## Form B" in text
    assert "| Pts | Key | Rubric item (paste into Gradescope) |" in text
    assert (fixd / "gradescope" / "rubric.json").exists()
    assert (fixd / "gradescope" / "rubric-fill.js").exists()
    assert not (fixd / "build").exists()


def test_grading_note_sanitize_math():
    from lectern.grading_note import sanitize
    assert sanitize(r"$2^{n}$") == "2^n"
    assert sanitize(r"$2^{2n}$") == "2^(2n)"
    assert sanitize(r"$2^{n/2}$") == "2^(n/2)"
    assert sanitize(r"\texttt{fork()} returns ``0''") == "fork() returns “0”"


def test_grading_note_sanitize_keeps_arrows_and_relations():
    from lectern.grading_note import sanitize
    # 378 Fa26 Exam 2 Q21: the arrows were dropped, leaving the choices unreadable
    assert sanitize(r"Insider threat $\to$ lateral movement $\to$ ransomware") == \
        "Insider threat → lateral movement → ransomware"
    assert sanitize(r"$n \leq 2^{k}$, $a \neq b$") == "n ≤ 2^k, a ≠ b"
    assert sanitize(r"\textbf{top} $\top$") == "top"   # \to only as a whole command
