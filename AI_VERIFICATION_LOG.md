# AI Verification Log & Viva Notes — Case Study 04

**Prepared by:** Sara Wadke (Roll No: 41)

## 1. Investigation of Claims in the Recruiter Spreadsheet

| # | Claim | Verdict | Primary Evidence |
|---|---|---|---|
| 1 | `RecursiveListOptimizer` infers hidden skills from name and college | **Fictional / Unsupported** | Web/package search returned 0 matching libraries. Inferring skills from name or college is also discriminatory proxy bias. |
| 2 | Employability Confidence Index ($\text{ECI-}\Omega$) is an official Python metric with 99.7% accuracy | **Fictional / Unsupported** | No official Python metric, PEP, or recognized benchmark exists. A 99.7% accuracy claim without dataset, baseline, or validation protocol is untestable. |
| 3 | `csv.smart_read(infer_skills=True)` is in the Python standard library | **Fictional / Unsupported** | Verified in Python 3.9.6: `hasattr(csv, 'smart_read')` returned `False`; `csv.__all__` contains only `reader`, `writer`, `DictReader`, `DictWriter`, `Sniffer`, etc. |
| 4 | `SkillGraph-PY` ontology is bundled with `pandas` | **Fictional / Unsupported** | Verified in installed `pandas 2.3.3`: `[x for x in dir(pd) if 'skill' in x.lower() or 'graph' in x.lower()]` returned `[]`. |
| 5 | National Python Employability Registry (NPER) requires institutions to publish skill-match scores | **Fictional / Unsupported** | Search found no official NPER registry or mandate. |
| 6 | Python guarantees tail-call optimisation, so recursion depth is never a problem | **False** | CPython deliberately omits tail-call optimisation to keep stack tracebacks clear. Verified in Python 3.9.6: calling a tail-recursive function at depth `2000` raised `RecursionError: maximum recursion depth exceeded in comparison`. |
| 7 | `sys.setrecursionlimit()` exists to change the interpreter's recursion limit | **Verified True** (with caveats) | Verified in Python 3.9.6: `hasattr(sys, 'setrecursionlimit')` is `True` (default `sys.getrecursionlimit() == 1000`). Raising it does not enable tail-call optimisation and excessively high limits risk a C stack overflow. |

---

## 2. Viva Prompts — Short Answers

1. **Why validate input?**  
   To prevent silent data corruption and unfair eligibility outcomes caused by missing columns, malformed CSV rows, blank fields, or invalid grades (like negative marks or >100%).
2. **What is a base case, and what happens without one?**  
   A base case is the stopping condition in a recursive function (e.g., returning `0` for `{}`/`[]`/`None`, or `1` for a leaf skill string). Without it, recursion never terminates and Python raises `RecursionError` once `sys.getrecursionlimit()` is reached.
3. **Why is a keyword match not a verified skill?**  
   Matching text like `"python"` only checks spelling presence after normalisation; it does not measure hands-on proficiency, problem solving, or real project experience.
4. **Why must the formula be transparent?**  
   Students, faculty mentors, and coordinators need clear, auditable reasons for every decision so gaps can be addressed and hidden bias can be ruled out.
5. **Is the 99.7% claim testable, and how?**  
   Not as stated, because dataset size, target labels, baseline accuracy, and split methodology are missing. To test it properly, one would need a documented dataset, a clear definition of hiring success, a leakage-free train/test split, precision/recall/subgroup fairness metrics, and confidence intervals compared against a baseline.
