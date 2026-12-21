"""Keep a class note's exam and lab entries in step with Canvas grading.

The class note (``classes/<course>/<num>-<sec>-<term>.md``) lists each exam
under ``## ✓ Exams administered`` and each lab under ``## ▲ Labs
administered``, one line per item, written by hand when the item ships. Those
lines were never updated after grading, so lectern does it: after reg-canvas
pushes or posts grades, it writes one status segment onto the matching line.

The segment is lectern's and ends in the Obsidian comment ``%%reg-canvas%%``,
which reading view hides. A later run replaces it in place, so the rest of the
hand-written line is never touched. A graded item with no line yet gets a new
line under the right heading.

Pure text functions, plus :func:`update_note`, which reads and writes the file.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from lectern.vault_notes import set_frontmatter_fields

MARKER = "%%reg-canvas%%"
SECTIONS = {"exam": "Exams administered", "lab": "Labs administered"}

# "Exam 2", "Lab 1 - Threads", "Lab 2 - Concurrent Processing, …", "Final Exam".
_ITEM = re.compile(r"^\s*(exam|lab)\s*(\d+)\b", re.IGNORECASE)
_FINAL = re.compile(r"^\s*final(\s+exam)?\b", re.IGNORECASE)
# Every head render_segment can write: "**grades entered/posted …" and
# "**partly graded, N of M**". A head missing here is never replaced.
_SEGMENT = re.compile(r"(?: · )?[^·\n]*?\*\*(?:grades? |partly graded, \d)[^\n]*?"
                      + re.escape(MARKER))


@dataclass(frozen=True)
class Item:
    """One exam or lab, as the class note names it."""

    kind: str      # 'exam' | 'lab'
    key: str       # the bold label at the start of its line, e.g. "Exam 2"


def item_for(assignment_name: str) -> Item | None:
    """Map a Canvas assignment name to the class-note item it belongs to.

    ``Exam N`` and ``Lab N`` (with any suffix) map; a bare ``Final`` or
    ``Final Exam`` maps to the key ``Final``. Anything else (discussions,
    readings, extra credit) has no line in the class note and maps to None.
    """
    m = _ITEM.match(assignment_name or "")
    if m:
        return Item(m.group(1).lower(), f"{m.group(1).capitalize()} {m.group(2)}")
    if _FINAL.match(assignment_name or ""):
        return Item("exam", "Final")
    return None


@dataclass(frozen=True)
class Status:
    """What Canvas holds for one assignment."""

    assignment_id: int
    points: float | None
    scores: tuple[float, ...]   # graded, not excused
    excused: int
    hidden: int                 # graded or excused, not yet visible to students
    ungraded: int
    graded_on: date | None = None   # latest grade entered (local date)
    posted_on: date | None = None   # latest grade shown to students (local date)


def _local_date(stamp) -> date | None:
    """Canvas ISO timestamp (UTC, ``Z``) → the local calendar date."""
    if not stamp:
        return None
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).astimezone().date()
    except ValueError:
        return None


def status_from_submissions(assignment: dict, submissions) -> Status:
    """Summarize an assignment's submissions (scores and visibility only)."""
    scores, excused, hidden, ungraded = [], 0, 0, 0
    graded_on: list[date] = []
    posted_on: list[date] = []
    for s in submissions:
        if s.get("excused"):
            excused += 1
        elif s.get("score") is not None:
            scores.append(float(s["score"]))
        else:
            ungraded += 1
            continue
        if d := _local_date(s.get("graded_at")):
            graded_on.append(d)
        if d := _local_date(s.get("posted_at")):
            posted_on.append(d)
        else:
            hidden += 1
    pts = assignment.get("points_possible")
    return Status(int(assignment["id"]), float(pts) if pts else None, tuple(scores),
                  excused, hidden, ungraded,
                  max(graded_on, default=None), max(posted_on, default=None))


def _num(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".")


def render_segment(st: Status, today: date) -> str:
    """The status segment, ending in the marker. Empty when nothing is graded.

    Dates come from Canvas (the latest ``graded_at`` / ``posted_at``), so a
    rerun with nothing new leaves the note unchanged; ``today`` is the
    fallback when Canvas gives no timestamp."""
    n = len(st.scores)
    if not n and not st.excused:
        return ""
    entered = (st.graded_on or today).isoformat()
    posted = (st.posted_on or today).isoformat()
    if st.ungraded > n + st.excused:
        head = f"◐ **partly graded, {n + st.excused} of {n + st.excused + st.ungraded}**"
    elif st.hidden and st.hidden >= n + st.excused:
        head = f"◐ **grades entered {entered}, hidden from students**"
    elif st.hidden:
        head = f"◐ **grades posted {posted}, {st.hidden} still hidden**"
    else:
        head = f"✅ **grades posted {posted}**"
    parts = [head, f"{n} graded" + (f", {st.excused} excused" if st.excused else "")]
    if n:
        out_of = f"/{_num(st.points)}" if st.points else ""
        parts.append(f"Canvas mean {_num(statistics.fmean(st.scores))}{out_of}, "
                     f"median {_num(statistics.median(st.scores))}")
    if st.ungraded:
        parts.append(f"{st.ungraded} ungraded")
    parts.append(f"Canvas assignment {st.assignment_id} {MARKER}")
    return " · ".join(parts)


def _section_bounds(lines: list[str], heading: str) -> tuple[int, int] | None:
    """(index of the heading line, index of the next H2 or EOF)."""
    start = next((i for i, l in enumerate(lines)
                  if l.startswith("## ") and heading.lower() in l.lower()), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
               len(lines))
    return start, end


def apply_segment(text: str, item: Item, segment: str, title: str) -> tuple[str, str]:
    """Write ``segment`` onto ``item``'s line. Returns (new text, action).

    action is 'updated' (an earlier segment replaced), 'appended' (added to a
    hand-written line), 'added' (a new line), 'unchanged', or 'no-section'
    (the note has no heading for this kind of item; nothing is written).
    """
    lines = text.split("\n")
    bounds = _section_bounds(lines, SECTIONS[item.kind])
    if bounds is None:
        return text, "no-section"
    start, end = bounds
    label = re.compile(r"^- \*\*" + re.escape(item.key) + r"(?:\*\*|\s*\()", re.IGNORECASE)
    for i in range(start + 1, end):
        if label.match(lines[i]):
            old = lines[i]
            if MARKER in old:
                new = _SEGMENT.sub(lambda _: " · " + segment, old, count=1)
                action = "updated"
            else:
                new = old.rstrip() + " · " + segment
                action = "appended"
            if new == old:
                return text, "unchanged"
            lines[i] = new
            return "\n".join(lines), action
    # No line yet: add one after the last list item in the section.
    last = max((i for i in range(start + 1, end) if lines[i].startswith("- ")), default=None)
    new_line = f"- **{item.key}** — {title} · {segment}"
    if last is not None:
        lines.insert(last + 1, new_line)
        return "\n".join(lines), "added"
    # Empty section: the list goes after the heading's placeholder paragraph
    # (comments, an italic hint) if it has one, set off by blank lines.
    at = start + 1
    while at < end and not lines[at].strip():
        at += 1
    while at < end and lines[at].strip():
        at += 1
    if at == end:                      # no placeholder: right under the heading
        at = start + 1
    block = ["", new_line]
    if at >= len(lines) or lines[at].strip():
        block.append("")
    lines[at:at] = block
    return "\n".join(lines), "added"


def update_note(note: Path, assignment: dict, submissions, *, today: date | None = None,
                dry_run: bool = False) -> str:
    """Record one assignment's grading status in a class note.

    Returns the action taken ('skipped' when the assignment is not an exam or
    lab, or nothing is graded). Writes nothing when ``dry_run`` is true.
    """
    item = item_for(assignment.get("name", ""))
    if item is None or not note.exists():
        return "skipped"
    st = status_from_submissions(assignment, submissions)
    segment = render_segment(st, today or date.today())
    if not segment:
        return "skipped"
    text = note.read_text(encoding="utf-8")
    new, action = apply_segment(text, item, segment, assignment.get("name", item.key))
    if action in ("unchanged", "no-section") or dry_run:
        return action
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    note.write_text(set_frontmatter_fields(new, {"updated": now}), encoding="utf-8")
    return action
