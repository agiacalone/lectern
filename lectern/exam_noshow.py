"""reg-exam-noshow: list who did not sit an individualized exam.

An individualized build prints one paper per roster student, and its
``build/register.csv`` records who should have one. Every sheet is scanned to
Gradescope, blanks included. A student who did not sit the exam therefore
leaves two traces: their pre-printed paper stays blank in the stack, and
Gradescope has no graded submission for them.

This tool compares the register with Gradescope's *Download Grades* CSV(s)
and writes the result as a ledger:

- **no-show**: on the register, no submission in any scores file. The table
  gives the unclaimed paper's form and serial, so the physical copy can be
  found and kept.
- **not on the register**: a submission from a student the build printed no
  paper for (a late add, or a paper from another section's stack).
- **unresolved**: a register name with no student ID in the roster and no
  exact name match in Gradescope, so it cannot be checked either way.

For a Version Set (A/B), pass every form's scores CSV, or the Version Set zip.
A student is present if any one of them has a submission. Gradescope marks a
roster student with no submission ``Missing`` in each form's export, so a
student who sat form B is ``Missing`` in form A's.

See docs/design/exam-system.md §7.
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from lectern.exam_serial import canonical_name
from lectern.student_id import pad_student_id

PROG = "reg-exam-noshow"

# A row with a Submission ID is a paper that was uploaded and matched. A
# roster student with none is "Missing" in a per-form export and has a blank
# Status in a Version Set's combined export.
PRESENT_STATUSES = {"graded", "ungraded"}


class NoShowError(Exception):
    """Bad input; the CLI prints it and exits 2."""


@dataclass
class Submission:
    sid: str
    first: str
    last: str
    section: str
    status: str
    source: str  # file the row came from
    submission_id: str = ""

    @property
    def present(self) -> bool:
        if self.submission_id:
            return True
        return self.status.strip().lower() in PRESENT_STATUSES

    @property
    def identified(self) -> bool:
        return bool(self.sid)


@dataclass
class Ledger:
    exam: str
    expected: int
    sat: list[dict] = field(default_factory=list)
    no_shows: list[dict] = field(default_factory=list)
    off_register: list[Submission] = field(default_factory=list)
    unmatched: list[Submission] = field(default_factory=list)
    unresolved: list[dict] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)


# ── inputs ──────────────────────────────────────────────────────────────────

def _read_csv_text(text: str, source: str) -> list[Submission]:
    reader = csv.DictReader(io.StringIO(text))
    cols = set(reader.fieldnames or [])
    need = {"First Name", "Last Name", "SID", "Status"}
    if not need <= cols:
        raise NoShowError(
            f"{source}: not a Gradescope Download Grades CSV "
            f"(missing {', '.join(sorted(need - cols))})")
    out = []
    for r in reader:
        raw_sid = (r.get("SID") or "").strip()
        out.append(Submission(
            sid=pad_student_id(raw_sid) if raw_sid else "",
            first=(r.get("First Name") or "").strip(),
            last=(r.get("Last Name") or "").strip(),
            section=(r.get("Sections") or "").strip(),
            status=(r.get("Status") or "").strip(),
            source=source,
            submission_id=(r.get("Submission ID") or "").strip(),
        ))
    return out


def read_scores(path: Path) -> list[Submission]:
    """Rows of one Gradescope scores CSV, or of every CSV in a Version Set zip."""
    if not path.is_file():
        raise NoShowError(f"scores file not found: {path}")
    if path.suffix.lower() == ".zip":
        rows: list[Submission] = []
        with zipfile.ZipFile(path) as z:
            names = sorted(n for n in z.namelist() if n.lower().endswith(".csv"))
            if not names:
                raise NoShowError(f"{path}: no CSV inside the zip")
            for n in names:
                rows += _read_csv_text(z.read(n).decode("utf-8-sig"), f"{path.name}:{n}")
        return rows
    return _read_csv_text(path.read_text(encoding="utf-8-sig"), path.name)


def read_register(path: Path) -> list[dict]:
    if not path.is_file():
        raise NoShowError(f"register not found: {path} (build the exam first)")
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    if rows and "name" not in rows[0]:
        raise NoShowError(f"{path}: no 'name' column")
    return rows


def read_roster_ids(path: Path | None) -> dict[str, str]:
    """Roster name -> padded student ID ('' when the roster has none)."""
    if path is None or not path.is_file():
        return {}
    out = {}
    for r in csv.DictReader(path.open(encoding="utf-8")):
        name = (r.get("name") or "").strip()
        sid = (r.get("student_id") or "").strip()
        if name:
            out[name] = pad_student_id(sid) if sid else ""
    return out


def resolve_manifest(manifest: Path) -> tuple[str, Path, Path | None]:
    """(exam label, register path, roster path) from an exam.build.yaml."""
    if not manifest.is_file():
        raise NoShowError(f"manifest not found: {manifest}")
    data = yaml.safe_load(manifest.read_text()) or {}
    base = manifest.parent
    label = " · ".join(str(data[k]) for k in ("course", "term", "exam") if data.get(k))
    roster = data.get("roster")
    return label or manifest.parent.name, base / "build" / "register.csv", \
        (base / roster) if roster else None


# ── reconcile ───────────────────────────────────────────────────────────────

def _name_key(first: str, last: str) -> str:
    return canonical_name(f"{first} {last}")


def reconcile(register: list[dict], roster_ids: dict[str, str],
              subs: list[Submission], exam: str = "",
              sources: list[str] | None = None) -> Ledger:
    led = Ledger(exam=exam, expected=len(register), sources=sources or [])

    by_sid: dict[str, list[Submission]] = {}
    by_name: dict[str, list[Submission]] = {}
    for s in subs:
        if s.sid:
            by_sid.setdefault(s.sid, []).append(s)
        by_name.setdefault(_name_key(s.first, s.last), []).append(s)

    claimed: set[int] = set()
    for row in register:
        name = (row.get("name") or "").strip()
        sid = roster_ids.get(name, "")
        hits = by_sid.get(sid, []) if sid else by_name.get(canonical_name(name), [])
        entry = {
            "name": name, "sid": sid, "form": row.get("form", ""),
            "student_serial": row.get("student_serial", ""),
            "section": next((h.section for h in hits if h.section), ""),
        }
        if not hits:
            if sid:
                # Gradescope lists every roster student; an absent SID means
                # this student is not on the Gradescope roster at all.
                entry["note"] = "not on the Gradescope roster"
                led.no_shows.append(entry)
            else:
                led.unresolved.append(entry)
            continue
        claimed.update(id(h) for h in hits)
        present = [h for h in hits if h.present]
        if present:
            entry["status"] = present[0].status
            led.sat.append(entry)
        else:
            entry["note"] = ""
            led.no_shows.append(entry)

    seen: set[str] = set()
    for s in subs:
        if not s.present or id(s) in claimed:
            continue
        # A Version Set zip lists each submission twice (its form's file and
        # the combined file); count it once.
        key = s.submission_id or f"{s.sid}:{s.first}:{s.last}"
        if key in seen:
            continue
        seen.add(key)
        (led.off_register if s.identified else led.unmatched).append(s)
    return led


# ── output ──────────────────────────────────────────────────────────────────

def render_text(led: Ledger) -> str:
    lines = [f"{led.exam}: {led.expected} on the register, {len(led.sat)} sat, "
             f"{len(led.no_shows)} no-show(s)"
             + (f", {len(led.unmatched)} unmatched submission(s)" if led.unmatched else "")]
    for e in led.no_shows:
        note = f"  ({e['note']})" if e.get("note") else ""
        lines.append(f"  no-show  {e['sid'] or '-':9}  {e['name']}  "
                     f"form {e['form']}  serial {e['student_serial']}{note}")
    for s in led.off_register:
        lines.append(f"  not on the register  {s.sid or '-':9}  {s.first} {s.last}  "
                     f"[{s.status}, {s.source}]")
    for s in led.unmatched:
        lines.append(f"  unmatched submission  {s.submission_id or '-'}  "
                     f"(no student assigned in Gradescope, {s.source})")
    for e in led.unresolved:
        lines.append(f"  unresolved  {e['name']}  (no student ID in the roster, "
                     f"no exact name match in Gradescope)")
    return "\n".join(lines) + "\n"


def render_markdown(led: Ledger, today: date | None = None) -> str:
    today = today or date.today()
    out = [
        "---",
        "type: exam-noshow-ledger",
        "tags: [teaching, exam, grading, private]",
        "visibility: private",
        f"created: {today.isoformat()}",
        "---",
        f"# No-show ledger · {led.exam}",
        "",
        f"*{led.expected} papers printed (register) · {len(led.sat)} sat · "
        f"{len(led.no_shows)} no-show(s) · checked {today.isoformat()} by "
        f"`{PROG}`*",
        "",
        "Each no-show's pre-printed paper is unclaimed in the stack and was "
        "scanned blank. Keep it with the exam records; with the Gradescope "
        "scan, it shows the student did not sit the exam.",
        "",
        "## No-shows",
        "",
    ]
    if led.no_shows:
        out += ["| Student | SID | Section | Form | Paper serial | Note |",
                "| --- | --- | --- | --- | --- | --- |"]
        for e in sorted(led.no_shows, key=lambda e: e["name"]):
            out.append(f"| {e['name']} | {e['sid'] or '—'} | {e['section'] or '—'} | "
                       f"{e['form']} | `{e['student_serial']}` | {e.get('note', '')} |")
    else:
        out.append("None: every student on the register has a submission.")
    if led.off_register:
        out += ["", "## Not on the register", "",
                "Submissions from students the build printed no paper for.", "",
                "| Student | SID | Status | Source |", "| --- | --- | --- | --- |"]
        for s in led.off_register:
            out.append(f"| {s.first} {s.last} | {s.sid or '—'} | {s.status} | {s.source} |")
    if led.unmatched:
        out += ["", "## Unmatched submissions", "",
                "Scanned papers Gradescope has not assigned to a student. Match "
                "each one (its footer serial names the student; `reg-exam-verify` "
                "confirms it), then run this again.", "",
                "| Submission ID | Status | Source |", "| --- | --- | --- |"]
        for s in led.unmatched:
            out.append(f"| {s.submission_id or '—'} | {s.status} | {s.source} |")
    if led.unresolved:
        out += ["", "## Unresolved", "",
                "No student ID in the roster and no exact name match in "
                "Gradescope, so these could not be checked.", ""]
        out += [f"- {e['name']} (form {e['form']}, serial `{e['student_serial']}`)"
                for e in led.unresolved]
    if led.sources:
        out += ["", "## Sources", ""] + [f"- `{s}`" for s in led.sources]
    return "\n".join(out) + "\n"


# ── CLI ─────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=PROG,
        description="List who did not sit an individualized exam: the build "
                    "register compared with Gradescope's scores export.")
    p.add_argument("manifest", type=Path,
                   help="the exam's exam.build.yaml (finds build/register.csv and the roster)")
    p.add_argument("--scores", type=Path, nargs="+", required=True,
                   help="Gradescope Download Grades CSV(s), one per form, or a Version Set zip")
    p.add_argument("--register", type=Path, help="override build/register.csv")
    p.add_argument("--roster", type=Path, help="override the manifest's roster")
    p.add_argument("--out", type=Path,
                   help="also write the ledger as a Markdown note (e.g. NOSHOW.md)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        label, register_path, roster_path = resolve_manifest(args.manifest)
        register = read_register(args.register or register_path)
        roster_ids = read_roster_ids(args.roster or roster_path)
        subs: list[Submission] = []
        for path in args.scores:
            subs += read_scores(path)
    except NoShowError as e:
        print(f"{PROG}: {e}", file=sys.stderr)
        return 2
    led = reconcile(register, roster_ids, subs, exam=label,
                    sources=[str(p) for p in args.scores])
    sys.stdout.write(render_text(led))
    if args.out:
        args.out.write_text(render_markdown(led), encoding="utf-8")
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
