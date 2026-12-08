"""gradescope/rubric-fill.js: generated beside rubric.json, valid JS, data embedded."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from lectern.exam_pack import ExamManifest, FormSpec, OutlineRow, emit_grading_note
from lectern.rubric_fill import render

from tests.test_exam_pack import CODE_BLOCK, MC_BLOCK

_DATA_RE = re.compile(r"^const RUBRIC = (.*);$", re.M)


def _rows():
    return [OutlineRow(1, 2, "mc", "b", "CIA — availability", "", block=MC_BLOCK),
            OutlineRow(2, 2, "fib", "virus; worm; trojan", "FIB — malware", "Answer: see blanks."),
            OutlineRow(3, 3, "code", "deadlock", "Code — lock order", "3 pts.", block=CODE_BLOCK),
            OutlineRow(4, 2, "tf", "True", "T/F — x = y", "")]


def _build(tmp_path, forms=("A",)):
    man = ExamManifest(course="CECS 378", term="fa26", exam="Exam 2",
                       forms=[FormSpec(f, tmp_path / f"{f}.tex") for f in forms],
                       gradescope="region", points=9)
    emit_grading_note(man, {f: _rows() for f in forms}, {f: 4 for f in forms}, tmp_path)
    gs = tmp_path / "gradescope"
    return json.loads((gs / "rubric.json").read_text()), (gs / "rubric-fill.js").read_text()


def test_written_beside_rubric_json_with_the_same_data(tmp_path):
    data, js = _build(tmp_path)
    assert json.loads(_DATA_RE.search(js).group(1)) == data
    assert "const RUN = 'check';" in js           # read-only by default
    assert 'const FORM = "A";' in js               # one form: preset
    for q in data["forms"][0]["questions"]:
        assert q["label"] in js
    # never types keystrokes; deletes only through the default-item path
    assert "KeyboardEvent" not in js and "execCommand" not in js
    assert js.count("RUBRIC_SEL.itemDelete") == 1  # used only by deleteDefault


def test_multi_form_requires_form(tmp_path):
    data, js = _build(tmp_path, ("A", "B"))
    assert [f["id"] for f in data["forms"]] == ["A", "B"]
    assert "const FORM = '';" in js and 'one of "A", "B"' in js
    assert json.loads(_DATA_RE.search(js).group(1)) == data


def test_line_separators_are_escaped():
    data = {"course": "C", "term": "t", "exam": "e",
            "forms": [{"id": "A", "questions": [{"label": "A·Q1", "items": [
                {"key": "A·Q1·a", "points": 1, "description": "x y"}]}]}]}
    js = render(data)
    assert " " not in js and "\\u2028" in js
    assert json.loads(_DATA_RE.search(js).group(1)) == data


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("forms", [("A",), ("A", "B")])
def test_node_parses_it(tmp_path, forms):
    _build(tmp_path, forms)
    r = subprocess.run(["node", "--check", str(tmp_path / "gradescope" / "rubric-fill.js")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr

