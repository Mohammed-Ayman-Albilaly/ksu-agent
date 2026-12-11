#!/usr/bin/env python3
"""Load a study plan table and answer level, course and prerequisite questions.

A plan is the JSON table parse_plan.py writes under data/processed/plans
(git-ignored), one file per program:

    { "program": "swe", "title": "...", "source_url": "...", "program_url": "...",
      "language": "en", "retrieved_at": "...", "source_sha256": "...",
      "levels": [ { "level": 1, "total_credits": 16, "courses": [ { "code": ...,
                    "title": ..., "credits": 3, "prerequisites": [] } ] } ] }

The table is the only source of an answer built on it: no level, course or
prerequisite is ever inferred from the model. A table whose levels are empty or
whose source_url is missing is refused, because a row from it could not be cited.

Usage:
    python backend/scripts/plans.py --program swe --level 1
    python backend/scripts/plans.py --program swe --course "MATH 101"
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PLANS_DIR = REPO_ROOT / "data" / "processed" / "plans"
# The hand-supplied CSV set: plans-meta.csv, <program>.csv, elective-pools.csv and
# course-details.csv. Git-ignored, because it is source material rather than code.
DEFAULT_INCOMING_DIR = REPO_ROOT / "data" / "incoming"

# The common first year (السنة الأولى المشتركة): one shared block of 32 hours, out of
# scope for every programme table, so it is subtracted rather than repeated seven times.
COMMON_FIRST_YEAR_CREDITS = 32

# The first-year courses a later course may require. They are out of scope for every
# programme table, so a prerequisite naming one is expected rather than dangling.
FIRST_YEAR_CODES = frozenset({"ريض 101", "تقن 101", "انجل 110", "احص 101"})

# CE runs to level 10; every other programme stops at 8. There is no summer level.
MAX_LEVEL = 10


class PlanError(ValueError):
    """A plan table that is absent, unreadable, or not fit to answer from."""


@dataclass(frozen=True)
class Course:
    """One course row of a plan."""

    code: str | None
    title: str
    credits: int
    prerequisites: tuple[str, ...]
    elective: bool = False
    # The courses a row offers when it names a choice ("take one of these").
    options: tuple[str, ...] = ()
    # required, elective, university, department or science, as the source labels it.
    kind: str = ""
    # A co-requisite is taken in the SAME term, so it is not a prerequisite and
    # never gates registration the way one does.
    co_requisites: tuple[str, ...] = ()
    # A course gated on completed hours rather than on a named course, such as a
    # graduation project that needs 95 hours. The level of such a course is a
    # suggestion: it is taken once the hours are met, often in the last term or in
    # summer, so it must never be read as a constraint.
    min_completed_hours: int | None = None

    def describe(self) -> str:
        label = self.code if self.code else "elective"
        return f"{label}  {self.title}  {self.credits} CH"


@dataclass(frozen=True)
class Level:
    """One level of a plan: its number, its courses and the stated total."""

    level: int
    courses: tuple[Course, ...]
    total_credits: int | None = None

    @property
    def credits(self) -> int:
        return sum(course.credits for course in self.courses)


@dataclass(frozen=True)
class Pool:
    """One elective pool: its name, the hours it fills, and the courses it offers.

    An elective is a pool of hours rather than a row of the plan (section 6b of the design), so
    its courses are kept here and never among `Plan.courses`.
    """

    name: str
    credits: int
    courses: tuple[Course, ...] = ()


@dataclass(frozen=True)
class Plan:
    """One program's study plan, as parsed from its source."""

    program: str
    title: str
    # The label the source is published under (plans-meta.csv's source_label), so a
    # citation can name it. A plan read from a parsed JSON table has none.
    source_label: str = ""
    source_url: str = ""
    program_url: str = ""
    language: str = "ar"
    retrieved_at: str = ""
    source_sha256: str = ""
    levels: tuple[Level, ...] = ()
    stale_risk: bool = False
    # official when KSU published the plan, sad when it comes from مبادرة صاد. The
    # answer says which, so a student is never shown an unofficial plan as the
    # university's own.
    authority: str = ""
    edition: str = ""
    # The programme's stated total, and the elective hours that are not rows. A plan
    # balances when its rows sum to total - 32 - pool_credits: the common first year
    # is out of scope, and an elective is a pool of hours rather than a course.
    total_credits: int = 0
    pool_credits: int = 0
    # The elective pools themselves, with the courses each one offers, so an electives
    # question is answered from the same table the plan's hours are checked against.
    pools: tuple[Pool, ...] = ()

    @property
    def row_credits(self) -> int:
        """The credit hours the plan's own rows carry."""
        return sum(row.credits for row in self.courses)

    @property
    def expected_row_credits(self) -> int:
        """What the rows must sum to, from the total, the first year and the pools."""
        return self.total_credits - COMMON_FIRST_YEAR_CREDITS - self.pool_credits

    @property
    def courses(self) -> tuple[Course, ...]:
        return tuple(course for level in self.levels for course in level.courses)


def plan_key(code: str) -> str:
    """The comparison key for a course code: no case, one space between parts."""
    return " ".join(str(code).split()).upper()


def _course_from_json(data: object) -> Course:
    if not isinstance(data, dict):
        raise PlanError(f"a course row is not an object: {data!r}")
    try:
        return Course(
            code=data["code"],
            title=str(data["title"]),
            credits=int(data["credits"]),
            prerequisites=tuple(str(code) for code in data.get("prerequisites", [])),
            elective=bool(data.get("elective", False)),
            options=tuple(str(code) for code in data.get("options", [])),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise PlanError(f"a course row is malformed: {exc}") from exc


def _level_from_json(data: object) -> Level:
    if not isinstance(data, dict):
        raise PlanError(f"a level is not an object: {data!r}")

    courses = tuple(_course_from_json(row) for row in data.get("courses") or [])
    try:
        number = int(data["level"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PlanError(f"a level has no number: {exc}") from exc
    if not courses:
        raise PlanError(f"level {number} has no courses")

    total = data.get("total_credits")
    return Level(
        level=number,
        courses=courses,
        total_credits=int(total) if total is not None else None,
    )


def load(program_id: str, plans_dir: Path = DEFAULT_PLANS_DIR) -> Plan:
    """Load one program's plan table.

    Raises FileNotFoundError when the table has not been parsed yet, and
    PlanError when it cannot be cited or carries no levels.
    """
    path = Path(plans_dir) / f"{program_id}.json"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found; run parse_plan.py --plan {program_id}"
        )

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PlanError(f"{path} is not readable JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise PlanError(f"{path} does not hold a plan object")

    if not str(data.get("source_url") or "").strip():
        raise PlanError(f"{path} has no source_url, so a row from it cannot be cited")

    raw_levels = data.get("levels")
    if not isinstance(raw_levels, list) or not raw_levels:
        raise PlanError(f"{path} has no levels")

    levels = tuple(_level_from_json(level) for level in raw_levels)
    return Plan(
        program=str(data.get("program") or program_id),
        title=str(data.get("title") or ""),
        source_url=str(data["source_url"]),
        program_url=str(data.get("program_url") or ""),
        language=str(data.get("language") or ""),
        retrieved_at=str(data.get("retrieved_at") or ""),
        source_sha256=str(data.get("source_sha256") or ""),
        levels=levels,
        stale_risk=bool(data.get("stale_risk", False)),
    )


def _read_csv(path: Path) -> list[dict[str, str]]:
    """Every row of one CSV, read as UTF-8 (a BOM from Excel is tolerated)."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _int_field(row: dict[str, str], name: str, *, where: str) -> int:
    """One integer column, or a PlanError naming the row."""
    text = (row.get(name) or "").strip()
    try:
        return int(text)
    except ValueError:
        raise PlanError(f"{where}: {name} is not an integer ({text!r})") from None


def _split_codes(text: str | None) -> tuple[str, ...]:
    """Course codes in one cell, separated by a semicolon; () when there are none."""
    return tuple(part.strip() for part in (text or "").split(";") if part.strip())


def _details_for(
    program_id: str, incoming_dir: Path
) -> dict[str, dict[str, str]]:
    """course-details.csv keyed by course code, or {} when the file is absent.

    Absence is not an error: a plan can list its levels without knowing which
    courses share a term or which are gated on completed hours, and the answer then
    says that rather than guessing.
    """
    path = Path(incoming_dir) / "course-details.csv"
    if not path.exists():
        return {}
    return {
        (row.get("code") or "").strip(): row
        for row in _read_csv(path)
        if (row.get("program_id") or "").strip() == program_id
    }


def _course_from_csv(
    row: dict[str, str],
    *,
    where: str,
    details: dict[str, str] | None = None,
) -> Course:
    """One CSV course row, plus its course-details row when there is one.

    A row with no code is an elective slot.
    """
    title = (row.get("title") or "").strip()
    if not title:
        raise PlanError(f"{where}: a course row has no title")
    code = (row.get("code") or "").strip()
    credits = _int_field(row, "credits", where=where)
    if credits <= 0:
        raise PlanError(f"{where}: {code or title} has {credits} credit hours")
    hours_text = (details.get("min_completed_hours") or "").strip() if details else ""
    if hours_text:
        try:
            min_completed_hours: int | None = int(hours_text)
        except ValueError:
            raise PlanError(
                f"{where}: min_completed_hours is not an integer ({hours_text!r})"
            ) from None
    else:
        min_completed_hours = None

    return Course(
        code=code or None,
        title=title,
        credits=credits,
        prerequisites=_split_codes(row.get("prerequisites")),
        elective=not code,
        kind=(row.get("kind") or "").strip(),
        co_requisites=_split_codes(details.get("corequisites") if details else None),
        min_completed_hours=min_completed_hours,
    )


def load_csv(
    program_id: str, incoming_dir: Path = DEFAULT_INCOMING_DIR
) -> Plan:
    """Read one programme's plan from the hand-supplied CSV set.

    The CSVs are the source of truth for the seven CCIS programmes. Levels come from
    the regular plan, the common first year is out of scope, and an elective is a pool
    of hours rather than a row, so a plan balances when its rows sum to
    `total - 32 - pool_credits` (see the design's section 6b).
    """
    incoming_dir = Path(incoming_dir)
    meta = {
        (row.get("program_id") or "").strip(): row
        for row in _read_csv(incoming_dir / "plans-meta.csv")
    }
    if program_id not in meta:
        known = ", ".join(sorted(name for name in meta if name))
        raise PlanError(f"{program_id} is not in plans-meta.csv; it lists {known}")
    record = meta[program_id]

    rows = _read_csv(incoming_dir / f"{program_id}.csv")
    if not rows:
        raise PlanError(f"{program_id}.csv holds no course rows")

    details = _details_for(program_id, incoming_dir)

    by_level: dict[int, list[Course]] = {}
    for row in rows:
        where = f"{program_id}: {row.get('code') or row.get('title') or 'a row'}"
        number = _int_field(row, "level", where=where)
        code = (row.get("code") or "").strip()
        by_level.setdefault(number, []).append(
            _course_from_csv(row, where=where, details=details.get(code))
        )

    # One entry per pool, in the order the file lists them, with the courses it offers: a
    # question about the electives is answered from these rows, and the hours a pool fills are
    # its `pool_credits` column, not the sum of the courses it happens to offer.
    pools: dict[str, int] = {}
    offered: dict[str, list[Course]] = {}
    for row in _read_csv(incoming_dir / "elective-pools.csv"):
        if (row.get("program_id") or "").strip() != program_id:
            continue
        name = (row.get("pool") or "").strip()
        where = f"{program_id}: pool {name or '?'}"
        pools[name] = _int_field(row, "pool_credits", where=where)
        offered.setdefault(name, []).append(
            _course_from_csv(
                row,
                where=f"{where}: {row.get('code') or row.get('title') or 'a row'}",
            )
        )

    return Plan(
        program=program_id,
        title=(record.get("title") or "").strip(),
        source_label=(record.get("source_label") or "").strip(),
        levels=tuple(
            Level(level=number, courses=tuple(courses))
            for number, courses in sorted(by_level.items())
        ),
        authority=(record.get("authority") or "").strip(),
        edition=(record.get("edition") or "").strip(),
        total_credits=_int_field(record, "total_credits", where=program_id),
        pool_credits=sum(pools.values()),
        pools=tuple(
            Pool(name=name, credits=credits, courses=tuple(offered.get(name, ())))
            for name, credits in pools.items()
        ),
    )


def program_ids(incoming_dir: Path = DEFAULT_INCOMING_DIR) -> tuple[str, ...]:
    """Every programme id plans-meta.csv lists, in the order it lists them.

    A question that names a course but no programme is answered by looking for the course in
    each of these, so the list comes from the same file the loader reads.
    """
    return tuple(
        program
        for program in (
            (row.get("program_id") or "").strip()
            for row in _read_csv(Path(incoming_dir) / "plans-meta.csv")
        )
        if program
    )


def level(plan: Plan, number: int) -> Level:
    """The level with this number, e.g. level(plan, 5)."""
    for candidate in plan.levels:
        if candidate.level == int(number):
            return candidate
    known = ", ".join(str(candidate.level) for candidate in plan.levels)
    raise PlanError(f"{plan.program} has no level {number}; the plan has {known}")


def course(plan: Plan, code: str) -> Course:
    """The course with this code, compared without case or extra spaces."""
    wanted = plan_key(code)
    for candidate in plan.courses:
        if candidate.code is not None and plan_key(candidate.code) == wanted:
            return candidate
    raise PlanError(f"{plan.program} has no course {code!r}")


def prerequisites(plan: Plan, code: str) -> list[str]:
    """The course codes this course requires; [] when it requires none."""
    return list(course(plan, code).prerequisites)


def co_requisites(plan: Plan, code: str) -> list[str]:
    """The courses taken in the same term as this one; [] when there are none.

    A co-requisite is not a prerequisite: it does not block registration, and the
    answer must not present it as one.
    """
    return list(course(plan, code).co_requisites)


def hours_gate(plan: Plan, code: str) -> int | None:
    """The completed hours this course needs, or None when it needs none.

    A course gated this way has no prerequisite course to check, so its level is only
    a suggestion: it is taken once the hours are met.
    """
    return course(plan, code).min_completed_hours


def validate(plan: Plan) -> list[str]:
    """Every problem with this plan, as sentences; an empty list when it balances.

    The checks are the ones the plans were agreed to satisfy, and each is a real
    defect rather than a style preference:

    * the rows sum to `total - 32 - pool_credits`, because the common first year is
      out of scope and an elective is a pool of hours rather than a row;
    * no course code repeats inside one level;
    * every prerequisite names a course in this plan or a common-first-year course,
      which is expected to be absent because that year is out of scope;
    * every level is between 1 and 10, and none is a summer term.
    """
    problems: list[str] = []

    if plan.row_credits != plan.expected_row_credits:
        problems.append(
            f"{plan.program}: the rows add up to {plan.row_credits} CH but "
            f"{plan.total_credits} - {COMMON_FIRST_YEAR_CREDITS} - "
            f"{plan.pool_credits} pool = {plan.expected_row_credits} CH"
        )

    for one_level in plan.levels:
        seen: dict[str, int] = {}
        for row in one_level.courses:
            if row.code is not None:
                seen[plan_key(row.code)] = seen.get(plan_key(row.code), 0) + 1
        repeated = sorted(code for code, count in seen.items() if count > 1)
        if repeated:
            problems.append(
                f"{plan.program}: level {one_level.level} repeats {', '.join(repeated)}"
            )

    known = {
        plan_key(row.code) for row in plan.courses if row.code is not None
    } | {plan_key(code) for code in FIRST_YEAR_CODES}
    for row in plan.courses:
        for required in row.prerequisites:
            if plan_key(required) not in known:
                problems.append(
                    f"{plan.program}: {row.code or row.title} requires "
                    f"{required}, which is in neither the plan nor the first year"
                )
        # A co-requisite is taken in the same term, so it must be a course the
        # plan actually offers.
        for alongside in row.co_requisites:
            if plan_key(alongside) not in known:
                problems.append(
                    f"{plan.program}: {row.code or row.title} is taken alongside "
                    f"{alongside}, which is not in the plan"
                )

    for one_level in plan.levels:
        if not 1 <= one_level.level <= MAX_LEVEL:
            problems.append(
                f"{plan.program}: level {one_level.level} is outside 1..{MAX_LEVEL}"
            )

    return problems


def _describe_plan(plan: Plan) -> str:
    lines = [f"{plan.program} — {plan.title}"]
    if plan.authority:
        lines.append(
            f"authority: {plan.authority}"
            + (f" (edition {plan.edition})" if plan.edition else "")
        )
    if plan.source_url:
        lines.append(f"source: {plan.source_url}")
    if plan.program_url and plan.program_url != plan.source_url:
        lines.append(f"page: {plan.program_url}")
    if plan.stale_risk:
        lines.append(
            "warning: this plan has not been checked against the plan in force"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read a parsed study plan: one level's courses, or one course "
        "and its prerequisites."
    )
    parser.add_argument("--program", required=True, help="program id, e.g. swe")
    parser.add_argument("--level", type=int, help="print this level's courses")
    parser.add_argument("--course", help='print this course, e.g. "MATH 101"')
    parser.add_argument(
        "--source",
        choices=("csv", "json"),
        default="csv",
        help="read the hand-supplied CSVs (default) or a parse_plan.py table",
    )
    parser.add_argument(
        "--incoming-dir",
        type=Path,
        default=DEFAULT_INCOMING_DIR,
        help=f"directory holding the CSVs (default: {DEFAULT_INCOMING_DIR})",
    )
    parser.add_argument(
        "--plans-dir",
        type=Path,
        default=DEFAULT_PLANS_DIR,
        help=f"directory holding the parsed plans (default: {DEFAULT_PLANS_DIR})",
    )
    args = parser.parse_args(argv)

    # A course title and a citation can be Arabic: do not let a redirected stdout
    # on Windows turn that into a UnicodeEncodeError.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    if (args.level is None) == (args.course is None):
        print("error: give exactly one of --level or --course", file=sys.stderr)
        return 2

    try:
        plan = (
            load_csv(args.program, args.incoming_dir)
            if args.source == "csv"
            else load(args.program, args.plans_dir)
        )
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        if args.level is not None:
            found = level(plan, args.level)
            total = (
                f"{found.total_credits} CH"
                if found.total_credits is not None
                else f"{found.credits} CH"
            )
            answer = [
                f"level {found.level}: {len(found.courses)} courses, {total}",
                *(f"  {row.describe()}" for row in found.courses),
            ]
        else:
            found_course = course(plan, args.course)
            where = next(
                candidate.level
                for candidate in plan.levels
                if found_course in candidate.courses
            )
            required = prerequisites(plan, args.course)
            alongside = co_requisites(plan, args.course)
            gate = hours_gate(plan, args.course)
            answer = [
                f"level {where}: {found_course.describe()}",
                f"  prerequisites: {', '.join(required) if required else 'none'}",
            ]
            if alongside:
                answer.append(f"  taken alongside: {', '.join(alongside)}")
            if gate is not None:
                answer.append(
                    f"  needs {gate} completed hours, so the level above is a "
                    f"suggestion and not a constraint"
                )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(_describe_plan(plan))
    print("\n".join(answer))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
