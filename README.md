# Placement Eligibility and Skill-Gap Analyzer

**Case Study 04**  
**Name:** Sara Wadke  
**Roll No:** 41  

---

## What This Project Does
This terminal-based Python tool helps placement coordinators, students, and faculty mentors check job eligibility fairly and transparently. It reads student profiles (`data/students.csv`) and job requirements (`data/job_roles.json` or a CSV file), compares them using only explicitly listed skills and marks, and generates a clear CSV report (`output/eligibility_report.csv`) showing:
- Whether the student is **ELIGIBLE** or **NOT ELIGIBLE**
- **Skill-Match Score (%)**
- **Matched Skills** and **Missing Skills**
- **Unmet Criteria** and exact human-readable **Reasons**

It never guesses hidden skills from names, colleges, or background proxies.

---

## Simple Folder Structure (8 Files Total)
```text
placement_eligibility_analyzer/
├── analyzer.py                 # Main program + CLI + interactive menu
├── test_analyzer.py            # Automated unit tests
├── README.md                   # This easy guide
├── SCORING_FORMULA.md          # Formula, worked example & limitations
├── AI_VERIFICATION_LOG.md      # Fact-check of spreadsheet claims + Viva answers
├── data/
│   ├── students.csv            # Sample student records
│   └── job_roles.json          # Sample job roles + nested skill categories
└── output/
    └── eligibility_report.csv  # Generated eligibility & skill-gap report
```

---

## How to Run in Terminal (Requires Python 3.9+, No Extra Installs)

Open your terminal inside the `placement_eligibility_analyzer` folder:

### 1. Run the analyzer and generate the CSV report
```bash
python3 analyzer.py
```
This prints the full eligibility summary and recursive skill tree in the terminal, and saves the report to `output/eligibility_report.csv`.

### 2. Run in interactive terminal menu mode
```bash
python3 analyzer.py --interactive
```
Menu options let you:
1. Run full analysis and export the CSV report
2. Look up a single student by ID (e.g., `S001`)
3. Look up a single job role by ID (e.g., `R001`)
4. Display and count nested skill categories
5. Exit

### 3. Use your own CSV/JSON files (optional)
```bash
python3 analyzer.py --students path/to/students.csv --roles path/to/roles.json --output path/to/report.csv
```
*(You can also pass a `.csv` file to `--roles`.)*

### 4. Run all automated tests
```bash
python3 -m unittest test_analyzer.py -v
```

---

## Key Features Covered
- **Input Validation & Exception Handling:** Catches missing files (`MissingFileError`), missing columns (`MissingColumnError`), invalid/out-of-range numbers (`InvalidScoreError`), and malformed rows (`MalformedRowError`).
- **Skill Normalisation:** Maps surface variants like `py` → `python`, `fast api` → `fastapi`, `js` → `javascript`.
- **Recursive Skill Tree:** `count_skills_in_category()` and `format_skill_tree()` traverse nested categories (`Programming -> Python -> FastAPI`) with clear base cases for empty categories and leaf skills.
- **Fairness & Verification:** See [SCORING_FORMULA.md](SCORING_FORMULA.md) and [AI_VERIFICATION_LOG.md](AI_VERIFICATION_LOG.md).
