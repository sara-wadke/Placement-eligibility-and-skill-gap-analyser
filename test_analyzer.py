"""Automated tests for Placement Eligibility and Skill-Gap Analyzer."""

import csv
import sys
import tempfile
import unittest
from pathlib import Path

from analyzer import (
    InvalidRoleDataError,
    InvalidScoreError,
    JobRole,
    MalformedRowError,
    MissingColumnError,
    MissingFileError,
    StudentProfile,
    build_parser,
    compute_skill_match,
    count_skills_in_category,
    evaluate_student_for_role,
    format_skill_tree,
    load_job_roles,
    load_students_csv,
    main as cli_main,
    normalize_skill,
    normalize_skills,
    parse_skill_field,
    run_interactive_menu,
    write_csv_report,
)


class TestSkillNormalizer(unittest.TestCase):
    def test_whitespace_case_and_aliases(self) -> None:
        self.assertEqual(normalize_skill("  Python   "), "python")
        self.assertEqual(normalize_skill("py"), "python")
        self.assertEqual(normalize_skill("Fast   API"), "fastapi")
        self.assertEqual(normalize_skill("JS"), "javascript")
        self.assertEqual(normalize_skill("  "), "")

    def test_deduplication_and_delimiters(self) -> None:
        self.assertEqual(
            normalize_skills(["Python", "py", "Fast API", "fastapi", "SQL"]),
            ["python", "fastapi", "sql"],
        )
        self.assertEqual(
            parse_skill_field("Python; Fast API | js, SQL"),
            ["python", "fastapi", "javascript", "sql"],
        )


class TestValidationAndLoading(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_missing_files_raise(self) -> None:
        with self.assertRaises(MissingFileError):
            load_students_csv(self.tmp_path / "missing.csv")
        with self.assertRaises(MissingFileError):
            load_job_roles(self.tmp_path / "missing.json")

    def test_missing_columns_raise(self) -> None:
        csv_file = self.tmp_path / "bad_header.csv"
        csv_file.write_text("id,name,percentage,skills\nS1,Alice,80,Python\n", encoding="utf-8")
        with self.assertRaises(MissingColumnError):
            load_students_csv(csv_file)

    def test_invalid_numbers_raise(self) -> None:
        for bad_row in [
            "S1,Alice,MCA,eighty,8.0,Python\n",
            "S1,Alice,MCA,105.0,8.0,Python\n",
            "S1,Alice,MCA,80.0,12.5,Python\n",
        ]:
            csv_file = self.tmp_path / "bad_num.csv"
            csv_file.write_text(
                "id,name,programme,percentage,cgpa,skills\n" + bad_row,
                encoding="utf-8",
            )
            with self.assertRaises(InvalidScoreError):
                load_students_csv(csv_file)

    def test_malformed_rows_and_json_raise(self) -> None:
        extra = self.tmp_path / "extra.csv"
        extra.write_text(
            "id,name,programme,percentage,cgpa,skills\nS1,Alice,MCA,80,8.0,Python,EXTRA\n",
            encoding="utf-8",
        )
        with self.assertRaises(MalformedRowError):
            load_students_csv(extra)

        fewer = self.tmp_path / "fewer.csv"
        fewer.write_text(
            "id,name,programme,percentage,cgpa,skills\nS1,Alice,MCA\n",
            encoding="utf-8",
        )
        with self.assertRaises(MalformedRowError):
            load_students_csv(fewer)

        bad_json = self.tmp_path / "bad.json"
        bad_json.write_text("{not valid json", encoding="utf-8")
        with self.assertRaises(MalformedRowError):
            load_job_roles(bad_json)

        bad_ext = self.tmp_path / "roles.txt"
        bad_ext.write_text("data", encoding="utf-8")
        with self.assertRaises(InvalidRoleDataError):
            load_job_roles(bad_ext)

    def test_combined_percentage_cgpa_and_csv_roles(self) -> None:
        students_csv = self.tmp_path / "combined.csv"
        students_csv.write_text(
            "ID,name,programme,percentage/CGPA,skills\n"
            "S1,Alice,MCA,82%,Python\n"
            "S2,Bob,MCA,8.4 CGPA,SQL\n",
            encoding="utf-8",
        )
        students = load_students_csv(students_csv)
        self.assertEqual(students[0].percentage, 82.0)
        self.assertEqual(students[1].cgpa, 8.4)

        roles_csv = self.tmp_path / "roles.csv"
        roles_csv.write_text(
            "role_id,title,min_percentage,min_cgpa,min_skill_match,allowed_programmes,required_skills\n"
            "R1,Dev,70,7.0,50,MCA,Python; SQL\n",
            encoding="utf-8",
        )
        roles = load_job_roles(roles_csv)
        self.assertEqual(len(roles), 1)
        self.assertEqual(roles[0].required_skills, ["python", "sql"])


class TestScorerAndCLI(unittest.TestCase):
    def test_skill_match_formula_and_empty_required(self) -> None:
        score, matched, missing = compute_skill_match(
            ["python", "sql", "git"], ["python", "fastapi", "git", "docker"]
        )
        self.assertEqual(score, 50.0)
        self.assertEqual(matched, ["python", "git"])
        self.assertEqual(missing, ["fastapi", "docker"])

        self.assertEqual(compute_skill_match(["python"], []), (100.0, [], []))

    def test_eligibility_classification_and_no_name_proxy(self) -> None:
        role = JobRole(
            role_id="R1",
            title="Backend Python Engineer",
            min_percentage=70.0,
            min_cgpa=7.0,
            min_skill_match=75.0,
            required_skills=["python", "fastapi", "postgresql", "git"],
            allowed_programmes=["B.Tech CSE", "MCA"],
        )
        eligible_student = StudentProfile(
            "S1", "Aarav", "B.Tech CSE", 80.0, 8.4, ["python", "fastapi", "git", "docker"]
        )
        res_ok = evaluate_student_for_role(eligible_student, role)
        self.assertTrue(res_ok.eligible)
        self.assertEqual(res_ok.skill_match_score, 75.0)
        self.assertEqual(res_ok.missing_skills, ["postgresql"])

        ineligible_student = StudentProfile(
            "S2", "Kabir", "B.Sc IT", 62.0, 6.4, ["python"]
        )
        res_no = evaluate_student_for_role(ineligible_student, role)
        self.assertFalse(res_no.eligible)
        self.assertEqual(
            res_no.unmet_criteria,
            ["programme", "min_percentage", "min_cgpa", "min_skill_match"],
        )

        # Identical academic/skill records with different names produce identical outcomes.
        s_a = StudentProfile("S9", "Student Alpha", "MCA", 75.0, 7.8, ["python", "fastapi", "git"])
        s_b = StudentProfile("S9", "Elite College Name", "MCA", 75.0, 7.8, ["python", "fastapi", "git"])
        self.assertEqual(
            evaluate_student_for_role(s_a, role).skill_match_score,
            evaluate_student_for_role(s_b, role).skill_match_score,
        )
        self.assertEqual(
            evaluate_student_for_role(s_a, role).eligible,
            evaluate_student_for_role(s_b, role).eligible,
        )

    def test_cli_and_interactive_menu(self) -> None:
        root = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            out_csv = Path(tmp) / "report.csv"
            code = cli_main(
                [
                    "--students",
                    str(root / "data" / "students.csv"),
                    "--roles",
                    str(root / "data" / "job_roles.json"),
                    "--output",
                    str(out_csv),
                ]
            )
            self.assertEqual(code, 0)
            with out_csv.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 18)

            args = build_parser().parse_args(
                [
                    "--students",
                    str(root / "data" / "students.csv"),
                    "--roles",
                    str(root / "data" / "job_roles.json"),
                    "--output",
                    str(out_csv),
                ]
            )
            choices = iter(["2", "S001", "3", "R002", "4", "5"])
            self.assertEqual(run_interactive_menu(args, input_fn=lambda _: next(choices)), 0)

            direct = write_csv_report(
                [evaluate_student_for_role(StudentProfile("S1", "Ana", "MCA", 80.0, None, ["python"]), JobRole("R1", "Dev", 60.0, None, 50.0, ["python"]))],
                Path(tmp) / "nested" / "out.csv",
            )
            self.assertTrue(direct.is_file())


class TestRecursiveSkillTree(unittest.TestCase):
    def test_empty_category(self) -> None:
        self.assertEqual(count_skills_in_category({}), 0)
        self.assertEqual(count_skills_in_category([]), 0)
        self.assertEqual(count_skills_in_category(None), 0)
        self.assertEqual(format_skill_tree({}), ["(empty category)"])

    def test_single_child(self) -> None:
        self.assertEqual(count_skills_in_category({"Programming": "Python"}), 1)
        self.assertEqual(count_skills_in_category({"Python": ["FastAPI"]}), 1)
        self.assertEqual(
            format_skill_tree({"Python": ["FastAPI"]}),
            ["`-- Python", "    `-- FastAPI"],
        )

    def test_several_nested_levels(self) -> None:
        tree = {
            "Programming": {
                "Python": {"Web": ["FastAPI", "Django"], "Data": ["Pandas"]},
                "Systems": ["C++"],
            },
            "Databases": {"SQL": "PostgreSQL"},
            "Empty": {},
        }
        self.assertEqual(count_skills_in_category(tree), 5)
        rendered = "\n".join(format_skill_tree(tree))
        self.assertIn("FastAPI", rendered)
        self.assertIn("Empty (empty)", rendered)

    def test_python_lacks_tail_call_optimisation(self) -> None:
        deep_tree: object = "FastAPI"
        for i in range(sys.getrecursionlimit() + 50):
            deep_tree = {f"level_{i}": deep_tree}
        with self.assertRaises(RecursionError):
            count_skills_in_category(deep_tree)


if __name__ == "__main__":
    unittest.main()
