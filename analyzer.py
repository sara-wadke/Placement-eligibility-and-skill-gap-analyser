"""Placement Eligibility and Skill-Gap Analyzer (Case Study 04).

A transparent, dependency-free Python CLI tool using only explicit input fields.
"""

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple, Union


# ---------------------------------------------------------------------------
# 1. Custom Exceptions
# ---------------------------------------------------------------------------


class AnalyzerError(Exception):
    """Base exception for all placement analyzer errors."""


class MissingFileError(AnalyzerError):
    """Raised when a required CSV or JSON file does not exist."""


class MissingColumnError(AnalyzerError):
    """Raised when a CSV or JSON input is missing required columns/fields."""


class MalformedRowError(AnalyzerError):
    """Raised when a CSV row or JSON payload has structural errors."""


class InvalidScoreError(AnalyzerError):
    """Raised when percentage or CGPA is non-numeric or out of valid bounds."""


class InvalidRoleDataError(AnalyzerError):
    """Raised when a job role entry has invalid fields or file format."""


# ---------------------------------------------------------------------------
# 2. Data Models (Explicit Input Fields Only)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StudentProfile:
    """Student record built strictly from explicit CSV fields."""

    student_id: str
    name: str
    programme: str
    percentage: Optional[float]
    cgpa: Optional[float]
    skills: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class JobRole:
    """Job role requirements built strictly from explicit JSON/CSV fields."""

    role_id: str
    title: str
    min_percentage: Optional[float]
    min_cgpa: Optional[float]
    min_skill_match: float
    required_skills: List[str] = field(default_factory=list)
    allowed_programmes: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class EvaluationResult:
    """Transparent eligibility outcome for one student-role pair."""

    student_id: str
    student_name: str
    programme: str
    role_id: str
    role_title: str
    eligible: bool
    skill_match_score: float
    matched_skills: List[str]
    missing_skills: List[str]
    unmet_criteria: List[str]
    reasons: List[str]


# ---------------------------------------------------------------------------
# 3. Skill Normalisation (Surface Variants Only, No Hidden Inference)
# ---------------------------------------------------------------------------

SKILL_ALIASES: Dict[str, str] = {
    "py": "python",
    "python3": "python",
    "fast api": "fastapi",
    "js": "javascript",
    "ts": "typescript",
    "postgres": "postgresql",
    "structured query language": "sql",
    "ml": "machine learning",
    "ds": "data structures",
    "dsa": "data structures and algorithms",
    "oop": "object-oriented programming",
    "oops": "object-oriented programming",
    "git/github": "git",
    "rest api": "rest apis",
    "restful apis": "rest apis",
    "html5": "html",
    "css3": "css",
}

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_skill(raw_skill: str) -> str:
    """Normalise casing, whitespace, and explicit surface aliases for one skill."""
    if not isinstance(raw_skill, str):
        return ""
    cleaned = _WHITESPACE_RE.sub(" ", raw_skill.strip().lower())
    if not cleaned:
        return ""
    return SKILL_ALIASES.get(cleaned, cleaned)


def normalize_skills(raw_skills: Iterable[str]) -> List[str]:
    """Normalise an iterable of skill strings while preserving order and uniqueness."""
    seen = set()
    result: List[str] = []
    for item in raw_skills:
        norm = normalize_skill(item)
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result


def parse_skill_field(raw_value: str) -> List[str]:
    """Split a delimited skill cell (';', '|', or ',') and normalise each entry."""
    if not raw_value or not raw_value.strip():
        return []
    return normalize_skills(re.split(r"[;|,]", raw_value))


# ---------------------------------------------------------------------------
# 4. Validation & File Loaders
# ---------------------------------------------------------------------------

REQUIRED_STUDENT_BASE_COLUMNS = ("id", "name", "programme", "skills")


def _ensure_file_exists(file_path: Union[str, Path], label: str) -> Path:
    path = Path(file_path)
    if not path.is_file():
        raise MissingFileError(f"{label} file not found: {path}")
    return path


def parse_bounded_float(
    raw_value: str, field_name: str, min_val: float, max_val: float, row_num: int
) -> float:
    """Parse a float and enforce inclusive [min_val, max_val] bounds."""
    try:
        value = float(str(raw_value).strip())
    except (ValueError, TypeError) as exc:
        raise InvalidScoreError(
            f"Row {row_num}: invalid numeric value for '{field_name}': {raw_value!r}"
        ) from exc
    if not (min_val <= value <= max_val):
        raise InvalidScoreError(
            f"Row {row_num}: '{field_name}' value {value} is outside [{min_val}, {max_val}]."
        )
    return value


def validate_student_headers(headers: Optional[Iterable[str]]) -> List[str]:
    """Ensure required student CSV columns are present."""
    if headers is None:
        raise MissingColumnError("Student CSV file is empty or missing a header row.")
    normalized = [h.strip().lower() for h in headers if h is not None]
    missing = [col for col in REQUIRED_STUDENT_BASE_COLUMNS if col not in normalized]
    if not any(col in normalized for col in ("percentage", "cgpa", "percentage/cgpa")):
        missing.append("percentage or cgpa (or percentage/cgpa)")
    if missing:
        raise MissingColumnError(
            f"Student CSV is missing required column(s): {', '.join(missing)}"
        )
    return normalized


def _parse_combined_academic_cell(
    raw_value: str, row_num: int
) -> Tuple[Optional[float], Optional[float]]:
    """Parse a combined 'percentage/cgpa' cell such as '82%' or '8.4 CGPA'."""
    text = raw_value.strip().lower()
    if not text:
        raise InvalidScoreError(f"Row {row_num}: academic score cannot be blank.")
    if text.endswith("%") or "percent" in text:
        num = text.replace("%", "").replace("percentage", "").replace("percent", "").strip()
        return parse_bounded_float(num, "percentage", 0.0, 100.0, row_num), None
    if "cgpa" in text:
        num = text.replace("cgpa", "").strip()
        return None, parse_bounded_float(num, "cgpa", 0.0, 10.0, row_num)
    val = parse_bounded_float(text, "percentage/cgpa", 0.0, 100.0, row_num)
    return (None, val) if val <= 10.0 else (val, None)


def validate_student_row(row: dict, row_num: int) -> StudentProfile:
    """Validate one CSV dictionary row and return a StudentProfile."""
    if None in row:
        raise MalformedRowError(
            f"Row {row_num}: extra column values found beyond header columns: {row[None]!r}"
        )
    lowered = {
        k.strip().lower(): (v.strip() if isinstance(v, str) else v)
        for k, v in row.items()
        if k is not None
    }
    for key, val in lowered.items():
        if val is None:
            raise MalformedRowError(
                f"Row {row_num}: missing value for column '{key}' (fewer columns than header)."
            )

    student_id = lowered.get("id", "")
    name = lowered.get("name", "")
    programme = lowered.get("programme", "")
    if not student_id or not name or not programme:
        raise MalformedRowError(
            f"Row {row_num}: 'id', 'name', and 'programme' must all be non-empty."
        )

    percentage: Optional[float] = None
    cgpa: Optional[float] = None
    if lowered.get("percentage", ""):
        percentage = parse_bounded_float(lowered["percentage"], "percentage", 0.0, 100.0, row_num)
    if lowered.get("cgpa", ""):
        cgpa = parse_bounded_float(lowered["cgpa"], "cgpa", 0.0, 10.0, row_num)
    if percentage is None and cgpa is None and lowered.get("percentage/cgpa", ""):
        percentage, cgpa = _parse_combined_academic_cell(lowered["percentage/cgpa"], row_num)
    if percentage is None and cgpa is None:
        raise InvalidScoreError(
            f"Row {row_num}: at least one valid 'percentage' or 'cgpa' value is required."
        )

    return StudentProfile(
        student_id=student_id,
        name=name,
        programme=programme,
        percentage=percentage,
        cgpa=cgpa,
        skills=parse_skill_field(lowered.get("skills", "")),
    )


def validate_job_role(raw_role: dict, index: int) -> JobRole:
    """Validate one raw job role dict (from JSON or CSV) into a JobRole."""
    if not isinstance(raw_role, dict):
        raise InvalidRoleDataError(f"Role entry {index} must be a JSON object or CSV row.")
    if None in raw_role:
        raise MalformedRowError(
            f"Role row {index}: extra column values found beyond header columns."
        )

    lowered = {str(k).strip().lower(): v for k, v in raw_role.items() if k is not None}
    for req in ("role_id", "title", "required_skills"):
        if req not in lowered:
            raise MissingColumnError(f"Role entry {index} is missing required field '{req}'.")

    role_id = str(lowered["role_id"]).strip()
    title = str(lowered["title"]).strip()
    if not role_id or not title:
        raise InvalidRoleDataError(f"Role entry {index}: 'role_id' and 'title' cannot be blank.")

    min_percentage = (
        parse_bounded_float(str(lowered["min_percentage"]), "min_percentage", 0.0, 100.0, index)
        if lowered.get("min_percentage") not in (None, "")
        else None
    )
    min_cgpa = (
        parse_bounded_float(str(lowered["min_cgpa"]), "min_cgpa", 0.0, 10.0, index)
        if lowered.get("min_cgpa") not in (None, "")
        else None
    )
    raw_match = lowered.get("min_skill_match", 60.0)
    min_skill_match = parse_bounded_float(
        str(60.0 if raw_match in (None, "") else raw_match),
        "min_skill_match",
        0.0,
        100.0,
        index,
    )

    raw_skills = lowered["required_skills"]
    if isinstance(raw_skills, list):
        required_skills = normalize_skills(str(s) for s in raw_skills)
    elif isinstance(raw_skills, str):
        required_skills = parse_skill_field(raw_skills)
    else:
        raise InvalidRoleDataError(
            f"Role entry {index}: 'required_skills' must be a list or delimited string."
        )

    raw_progs = lowered.get("allowed_programmes", [])
    if raw_progs in (None, ""):
        allowed_programmes: List[str] = []
    elif isinstance(raw_progs, list):
        allowed_programmes = [str(p).strip() for p in raw_progs if str(p).strip()]
    elif isinstance(raw_progs, str):
        allowed_programmes = [p.strip() for p in raw_progs.split(";") if p.strip()]
    else:
        raise InvalidRoleDataError(
            f"Role entry {index}: 'allowed_programmes' must be a list or semicolon string."
        )

    return JobRole(
        role_id=role_id,
        title=title,
        min_percentage=min_percentage,
        min_cgpa=min_cgpa,
        min_skill_match=min_skill_match,
        required_skills=required_skills,
        allowed_programmes=allowed_programmes,
    )


def load_students_csv(file_path: Union[str, Path]) -> List[StudentProfile]:
    """Read and validate student profiles from a CSV file."""
    path = _ensure_file_exists(file_path, "Student CSV")
    students: List[StudentProfile] = []
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            validate_student_headers(reader.fieldnames)
            for row_num, row in enumerate(reader, start=2):
                if None not in row and all(
                    (v is None or v.strip() == "") for k, v in row.items() if k is not None
                ):
                    continue
                students.append(validate_student_row(row, row_num))
    except csv.Error as exc:
        raise MalformedRowError(f"Malformed CSV syntax in {path}: {exc}") from exc
    return students


def load_job_roles(
    file_path: Union[str, Path], file_format: Optional[str] = None
) -> List[JobRole]:
    """Load job roles from either a JSON or CSV file."""
    path = _ensure_file_exists(file_path, "Job roles")
    fmt = (file_format or path.suffix.lstrip(".")).lower()
    if fmt == "json":
        try:
            raw_data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise MalformedRowError(f"Malformed JSON in {path}: {exc}") from exc
        if isinstance(raw_data, dict) and "roles" in raw_data:
            items = raw_data["roles"]
        elif isinstance(raw_data, list):
            items = raw_data
        else:
            raise InvalidRoleDataError(
                f"JSON role file {path} must be a list or an object containing 'roles'."
            )
        if not isinstance(items, list):
            raise InvalidRoleDataError(f"'roles' in {path} must be a JSON array.")
        return [validate_job_role(item, idx) for idx, item in enumerate(items, start=1)]

    if fmt == "csv":
        roles: List[JobRole] = []
        try:
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None:
                    raise MissingColumnError(f"Job roles CSV {path} is empty or missing headers.")
                headers = [h.strip().lower() for h in reader.fieldnames if h is not None]
                for req in ("role_id", "title", "required_skills"):
                    if req not in headers:
                        raise MissingColumnError(
                            f"Job roles CSV {path} is missing required column '{req}'."
                        )
                for row_num, row in enumerate(reader, start=2):
                    if None not in row and all(
                        (v is None or v.strip() == "") for k, v in row.items() if k is not None
                    ):
                        continue
                    if any(v is None for k, v in row.items() if k is not None):
                        raise MalformedRowError(
                            f"Role row {row_num}: fewer columns than header in {path}."
                        )
                    roles.append(validate_job_role(row, row_num))
        except csv.Error as exc:
            raise MalformedRowError(f"Malformed CSV syntax in {path}: {exc}") from exc
        return roles

    raise InvalidRoleDataError(
        f"Unsupported job roles format {fmt!r}; expected 'json' or 'csv'."
    )


def load_skill_tree_json(file_path: Union[str, Path]) -> Optional[Dict[str, Any]]:
    """Load nested skill categories from a JSON file (supports 'skill_categories' key)."""
    path = _ensure_file_exists(file_path, "Skill tree JSON")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MalformedRowError(f"Malformed JSON in {path}: {exc}") from exc
    if isinstance(data, dict) and "skill_categories" in data:
        tree = data["skill_categories"]
        if not isinstance(tree, dict):
            raise MalformedRowError(f"'skill_categories' in {path} must be a JSON object.")
        return tree
    if isinstance(data, dict) and "roles" not in data:
        return data
    return None


# ---------------------------------------------------------------------------
# 5. Transparent Scoring & Eligibility Classification
# ---------------------------------------------------------------------------


def compute_skill_match(
    student_skills: List[str], required_skills: List[str]
) -> Tuple[float, List[str], List[str]]:
    """Compute transparent skill-match percentage: (matched / required) * 100.

    Keyword matching is not proof of competence; it only compares explicitly
    listed normalised skills.
    """
    if not required_skills:
        return 100.0, [], []
    student_set = set(student_skills)
    matched: List[str] = []
    missing: List[str] = []
    for skill in required_skills:
        if skill in student_set:
            matched.append(skill)
        else:
            missing.append(skill)
    score = round((len(matched) / len(required_skills)) * 100.0, 2)
    return score, matched, missing


def evaluate_student_for_role(student: StudentProfile, role: JobRole) -> EvaluationResult:
    """Classify one student against one job role using explicit rules only."""
    unmet_criteria: List[str] = []
    reasons: List[str] = []

    if role.allowed_programmes:
        allowed_lower = {p.lower() for p in role.allowed_programmes}
        if student.programme.lower() not in allowed_lower:
            unmet_criteria.append("programme")
            reasons.append(
                f"Programme '{student.programme}' not in allowed list "
                f"({', '.join(role.allowed_programmes)})"
            )

    if role.min_percentage is not None:
        if student.percentage is not None:
            if student.percentage < role.min_percentage:
                unmet_criteria.append("min_percentage")
                reasons.append(
                    f"Percentage {student.percentage:.2f}% < required {role.min_percentage:.2f}%"
                )
        elif role.min_cgpa is None:
            unmet_criteria.append("min_percentage_unavailable")
            reasons.append(
                f"Role requires percentage >= {role.min_percentage:.2f}%, "
                "but student profile only lists CGPA (no unverified scale conversion applied)"
            )

    if role.min_cgpa is not None:
        if student.cgpa is not None:
            if student.cgpa < role.min_cgpa:
                unmet_criteria.append("min_cgpa")
                reasons.append(f"CGPA {student.cgpa:.2f} < required {role.min_cgpa:.2f}")
        elif role.min_percentage is None:
            unmet_criteria.append("min_cgpa_unavailable")
            reasons.append(
                f"Role requires CGPA >= {role.min_cgpa:.2f}, "
                "but student profile only lists percentage (no unverified scale conversion applied)"
            )

    skill_score, matched_skills, missing_skills = compute_skill_match(
        student.skills, role.required_skills
    )
    if skill_score < role.min_skill_match:
        unmet_criteria.append("min_skill_match")
        reasons.append(
            f"Skill-match score {skill_score:.2f}% < required {role.min_skill_match:.2f}% "
            f"(missing: {', '.join(missing_skills) if missing_skills else 'none'})"
        )

    eligible = len(unmet_criteria) == 0
    if eligible:
        if missing_skills:
            reasons.append(
                f"Meets all explicit criteria (skill match {skill_score:.2f}%; "
                f"remaining skill gaps: {', '.join(missing_skills)})"
            )
        else:
            reasons.append("Meets all explicit academic, programme, and skill criteria")

    return EvaluationResult(
        student_id=student.student_id,
        student_name=student.name,
        programme=student.programme,
        role_id=role.role_id,
        role_title=role.title,
        eligible=eligible,
        skill_match_score=skill_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        unmet_criteria=unmet_criteria,
        reasons=reasons,
    )


def evaluate_all(
    students: List[StudentProfile], roles: List[JobRole]
) -> List[EvaluationResult]:
    """Evaluate every student against every job role using nested loops."""
    results: List[EvaluationResult] = []
    for student in students:
        for role in roles:
            results.append(evaluate_student_for_role(student, role))
    return results


# ---------------------------------------------------------------------------
# 6. Recursive Skill-Category Traversal (With Base Cases Explained)
# ---------------------------------------------------------------------------


def count_skills_in_category(category_node: Any) -> int:
    """Recursively count leaf skills in a nested category tree.

    Base cases:
        1. ``None`` or an empty container (``{}``, ``[]``) returns ``0``.
        2. A non-empty ``str`` leaf skill returns ``1``.

    Without a base case, recursion continues until Python raises ``RecursionError``
    at ``sys.getrecursionlimit()`` (Python does not do tail-call optimisation).
    """
    if category_node is None:
        return 0
    if isinstance(category_node, str):
        return 1 if category_node.strip() else 0
    if isinstance(category_node, Mapping):
        if not category_node:
            return 0
        return sum(count_skills_in_category(child) for child in category_node.values())
    if isinstance(category_node, (list, tuple, set)):
        if not category_node:
            return 0
        return sum(count_skills_in_category(item) for item in category_node)
    raise TypeError(f"Unsupported skill tree node type: {type(category_node).__name__}")


def format_skill_tree(
    category_node: Any, prefix: str = "", is_root: bool = True
) -> List[str]:
    """Recursively render nested skill categories as tree lines.

    Base cases:
        - Empty container or ``None`` stops recursion immediately.
        - A string leaf node formats a single line and returns.
    """
    if category_node is None:
        return ["(empty category)"] if is_root else []
    if isinstance(category_node, str):
        text = category_node.strip()
        return [f"{prefix}- {text}"] if text else []
    if isinstance(category_node, Mapping):
        if not category_node:
            return ["(empty category)"] if is_root else []
        lines: List[str] = []
        items = list(category_node.items())
        for idx, (name, child) in enumerate(items):
            is_last = idx == len(items) - 1
            connector = "`-- " if is_last else "|-- "
            child_prefix = prefix + ("    " if is_last else "|   ")
            is_empty = child is None or (
                isinstance(child, (Mapping, list, tuple, set)) and len(child) == 0
            )
            if is_empty:
                lines.append(f"{prefix}{connector}{name} (empty)")
            elif isinstance(child, str):
                lines.append(f"{prefix}{connector}{name}: {child}")
            else:
                lines.append(f"{prefix}{connector}{name}")
                lines.extend(format_skill_tree(child, prefix=child_prefix, is_root=False))
        return lines
    if isinstance(category_node, (list, tuple, set)):
        if not category_node:
            return ["(empty category)"] if is_root else []
        lines = []
        items = list(category_node)
        for idx, item in enumerate(items):
            is_last = idx == len(items) - 1
            connector = "`-- " if is_last else "|-- "
            child_prefix = prefix + ("    " if is_last else "|   ")
            if isinstance(item, str):
                lines.append(f"{prefix}{connector}{item}")
            else:
                lines.extend(format_skill_tree(item, prefix=child_prefix, is_root=False))
        return lines
    raise TypeError(f"Unsupported skill tree node type: {type(category_node).__name__}")


# ---------------------------------------------------------------------------
# 7. CSV Report Writer & Terminal CLI
# ---------------------------------------------------------------------------

REPORT_COLUMNS = [
    "student_id",
    "student_name",
    "programme",
    "role_id",
    "role_title",
    "eligible",
    "skill_match_score",
    "matched_skills",
    "missing_skills",
    "unmet_criteria",
    "reasons",
]


def write_csv_report(results: List[EvaluationResult], output_path: Union[str, Path]) -> Path:
    """Write evaluation results to a CSV file."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        for res in results:
            writer.writerow(
                {
                    "student_id": res.student_id,
                    "student_name": res.student_name,
                    "programme": res.programme,
                    "role_id": res.role_id,
                    "role_title": res.role_title,
                    "eligible": "ELIGIBLE" if res.eligible else "NOT ELIGIBLE",
                    "skill_match_score": f"{res.skill_match_score:.2f}",
                    "matched_skills": "; ".join(res.matched_skills),
                    "missing_skills": "; ".join(res.missing_skills),
                    "unmet_criteria": "; ".join(res.unmet_criteria),
                    "reasons": " | ".join(res.reasons),
                }
            )
    return path


def format_console_summary(results: List[EvaluationResult]) -> str:
    """Format a readable terminal report for coordinators, students, and mentors."""
    eligible_count = sum(1 for r in results if r.eligible)
    lines = [
        "Placement Eligibility & Skill-Gap Summary",
        "=========================================",
        f"Total evaluations : {len(results)}",
        f"Eligible matches  : {eligible_count}",
        f"Not eligible      : {len(results) - eligible_count}",
        "",
    ]
    for r in results:
        status = "ELIGIBLE" if r.eligible else "NOT ELIGIBLE"
        lines.append(
            f"[{status}] {r.student_id} ({r.student_name}, {r.programme}) -> "
            f"{r.role_id} {r.role_title} | Score: {r.skill_match_score:.2f}%"
        )
        lines.append(
            f"    Matched: {', '.join(r.matched_skills) if r.matched_skills else 'none'}"
        )
        lines.append(
            f"    Missing: {', '.join(r.missing_skills) if r.missing_skills else 'none'}"
        )
        lines.append(f"    Reasons: {' | '.join(r.reasons)}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Build command-line arguments."""
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Transparent Placement Eligibility and Skill-Gap Analyzer."
    )
    parser.add_argument(
        "--students",
        default=str(root / "data" / "students.csv"),
        help="Path to student profiles CSV.",
    )
    parser.add_argument(
        "--roles",
        default=str(root / "data" / "job_roles.json"),
        help="Path to job roles JSON or CSV.",
    )
    parser.add_argument(
        "--roles-format",
        choices=["json", "csv"],
        default=None,
        help="Explicit format of job roles file (defaults to file extension).",
    )
    parser.add_argument(
        "--output",
        default=str(root / "output" / "eligibility_report.csv"),
        help="Output CSV report path.",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Launch interactive terminal menu.",
    )
    return parser


def run_analysis(
    students_path: str,
    roles_path: str,
    roles_format: Optional[str],
    output_path: str,
) -> None:
    """Run full eligibility analysis, print summary + skill tree, and export CSV."""
    students = load_students_csv(students_path)
    roles = load_job_roles(roles_path, file_format=roles_format)
    results = evaluate_all(students, roles)
    report_path = write_csv_report(results, output_path)

    print(format_console_summary(results))
    print(f"\nCSV report written to: {report_path}")

    if Path(roles_path).suffix.lower() == ".json":
        tree = load_skill_tree_json(roles_path)
        if tree is not None:
            print(f"\nNested Skill Categories ({count_skills_in_category(tree)} leaf skills):")
            for line in format_skill_tree(tree):
                print(line)


def run_interactive_menu(
    args: argparse.Namespace, input_fn: Callable[[str], str] = input
) -> int:
    """Interactive terminal menu for placement coordinators, students, and mentors."""
    students_path, roles_path = args.students, args.roles
    roles_format, output_path = args.roles_format, args.output

    while True:
        print("\n=== Placement Eligibility & Skill-Gap Analyzer (Terminal Menu) ===")
        print("1. Run full eligibility analysis & export CSV report")
        print("2. Lookup results by Student ID")
        print("3. Lookup results by Job Role ID")
        print("4. Display & count nested skill categories")
        print("5. Exit")

        choice = input_fn("Select an option (1-5): ").strip()
        if choice == "1":
            try:
                run_analysis(students_path, roles_path, roles_format, output_path)
            except AnalyzerError as exc:
                print(f"Input/Validation Error: {exc}", file=sys.stderr)
        elif choice == "2":
            target_id = input_fn("Enter Student ID (e.g., S001): ").strip().lower()
            try:
                results = evaluate_all(
                    load_students_csv(students_path),
                    load_job_roles(roles_path, file_format=roles_format),
                )
                filtered = [r for r in results if r.student_id.lower() == target_id]
                print(
                    format_console_summary(filtered)
                    if filtered
                    else f"No student found with ID '{target_id}'."
                )
            except AnalyzerError as exc:
                print(f"Input/Validation Error: {exc}", file=sys.stderr)
        elif choice == "3":
            target_role = input_fn("Enter Job Role ID (e.g., R001): ").strip().lower()
            try:
                results = evaluate_all(
                    load_students_csv(students_path),
                    load_job_roles(roles_path, file_format=roles_format),
                )
                filtered = [r for r in results if r.role_id.lower() == target_role]
                print(
                    format_console_summary(filtered)
                    if filtered
                    else f"No job role found with ID '{target_role}'."
                )
            except AnalyzerError as exc:
                print(f"Input/Validation Error: {exc}", file=sys.stderr)
        elif choice == "4":
            try:
                tree = load_skill_tree_json(roles_path)
                if tree is None:
                    print("No 'skill_categories' tree found in the JSON file.")
                else:
                    print(
                        f"\nNested Skill Categories ({count_skills_in_category(tree)} leaf skills):"
                    )
                    for line in format_skill_tree(tree):
                        print(line)
            except AnalyzerError as exc:
                print(f"Input/Validation Error: {exc}", file=sys.stderr)
        elif choice == "5":
            print("Exiting Placement Eligibility Analyzer.")
            return 0
        else:
            print("Invalid choice. Please enter 1-5.")


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.interactive:
        return run_interactive_menu(args)
    try:
        run_analysis(args.students, args.roles, args.roles_format, args.output)
        return 0
    except AnalyzerError as exc:
        print(f"Input/Validation Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
