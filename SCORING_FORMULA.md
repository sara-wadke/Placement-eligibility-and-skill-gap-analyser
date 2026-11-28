# Scoring Formula, Transparency, and Limitations

**Prepared by:** Sara Wadke (Roll No: 41)

## 1. Explicit Fields Only
The analyzer uses **only** fields explicitly present in the input files:
- **Students (`data/students.csv`):** `id`, `name`, `programme`, `percentage`, `cgpa`, `skills`.
- **Job Roles (`data/job_roles.json`):** `role_id`, `title`, `min_percentage`, `min_cgpa`, `min_skill_match`, `allowed_programmes`, `required_skills`.

`name` is used strictly for displaying results—it is never used to infer skills, background, or protected characteristics.

---

## 2. Skill-Match Formula
Let $S$ be the set of normalised skills listed by the student, and $R$ be the unique normalised skills required by the job role:

$$\text{Matched Skills} = [\, r \in R \mid r \in S \,]$$
$$\text{Missing Skills} = [\, r \in R \mid r \notin S \,]$$

$$\text{Skill-Match Score (\%)} =
\begin{cases}
100.0, & \text{if } |R| = 0 \\
\operatorname{round}\!\left(\dfrac{|\text{Matched Skills}|}{|R|} \times 100,\; 2\right), & \text{if } |R| > 0
\end{cases}$$

### Worked Example
Student **S001 (Aarav Sharma)** lists `Python; FastAPI; SQL; Git; Docker` (`82.5%`, `8.6 CGPA`, `B.Tech CSE`).  
Role **R001 (Backend Python Engineer)** requires `["Python", "Fast API", "PostgreSQL", "Git", "Docker"]` with `min_percentage = 70.0`, `min_cgpa = 7.0`, `min_skill_match = 75.0`:
- Matched (`4` of `5`): `python, fastapi, git, docker`
- Missing (`1` of `5`): `postgresql`
- Skill-Match Score: $\frac{4}{5} \times 100 = 80.00\%$
- Eligibility checks: Programme OK, Percentage `82.5% >= 70.0%`, CGPA `8.6 >= 7.0`, Skill Match `80.00% >= 75.0%` → **ELIGIBLE** (with `postgresql` noted as a skill gap).

---

## 3. Eligibility Classification Rules
A student is **ELIGIBLE** if and only if all applicable checks pass:
1. **Programme check:** `student.programme` is in `allowed_programmes` (when specified).
2. **Academic checks:** `student.percentage >= role.min_percentage` and `student.cgpa >= role.min_cgpa` (no unverified percentage-to-CGPA conversion is guessed if a required scale is missing).
3. **Skill threshold:** `skill_match_score >= role.min_skill_match`.

---

## 4. Limits of the Formula
- **A keyword match is not proof of competence:** Listing `"Python"` only proves the keyword was entered in the CSV; it does not test coding depth, project quality, or debugging skill.
- **Equal weights:** All listed required skills carry equal weight.
- **Decision-support only:** Final hiring decisions must rely on verified assessments and interviews.
