# Design notes — Analysis of the learning modules' data

How the data gets from the server to an analysis, and why it is done this way: for anyone (or any Claude session) who runs or extends it. **How to** set it up and run it is in `README.md`. The data is collected by the portal's API (`../interapt-portal/`: `api/schema.sql` is the schema, section 4 of its `design_notes.md` explains the tables) and by the LimeSurvey surveys that run beside the course (draft: `../Other/LimeSurvey/`; dates: `../Other/INTERAPT_dates.md`).


## 1 Status (2026-12-12)

The pull from the database is built (`pull.py` here, `api/export.php` in the portal) and tested locally, not yet on the server. `load.py` reads a pull into pandas with proper types. The LimeSurvey pull and the stages after raw are not built. The first survey (t1, group 2, Pohl) is on 2026-12-14.


## 2 Decisions

### Decided (Carlo, 2026-12-12)

| Decision | Why |
|---|---|
| **Data is pulled straight from the web, at any time, as often as needed** | Not one export at the end: preliminary results during the semester, and the pipeline is tuned on them. Applies to the database and to LimeSurvey. |
| **Python and pandas from the pull onwards** | |
| **Only scripts are shared; everyone who runs the analysis pulls the data themselves** | Nothing sensitive is passed around. Jasper will probably analyse the data too; how is still open. |
| **No SSH** | GWDG: „Zugang per SSH ist aus Sicherheitsgründen nicht möglich.“ So no tunnel to the database and no `mysqldump` on the server. |
| **The database is read through an export endpoint in the portal** (`GET /api/export`), not by a direct MySQL connection | Works over HTTPS without SSH. Even if the database accepted connections from outside, everyone analysing would need its credentials; the endpoint can only read, and each person gets their own key, which can be withdrawn alone. |
| **Usernames never leave the server** | Students choose them freely (even `@` is allowed), so one can be a real name. The export has `user_id`, `cohort` and `codename` instead. To be reconsidered only if the survey asks for the username (section 5). |
| **Each person's key is made on their own computer**; the server gets only its hash | The key is never sent to anyone, and one access can be withdrawn alone. |
| **Every pull is a full one, into a dated folder** | The data is small. A student deleted on the server is missing from the next pull without further work. A folder appears only once the pull is complete. |
| **The data lies in this directory, in `interapt-data/`** (Carlo, 2026-12-12) | Scripts and data in one place. As the directory is also the git repository that gets shared, `interapt-data/` is in `.gitignore`, and `pull.py` refuses to write where git wouldn't ignore it. The key stays outside, in `~/.config/interapt/config.toml`. |
| **Notebooks are committed without their outputs** (`nbstripout`, `.gitattributes`) | Outputs can show students' rows. The filter has to be installed once per clone; without it git commits the outputs. |
| **No generator for synthetic data** | The database holds only made-up data so far (Carlo, 2026-12-12), which serves for building and testing. That ends with the first students: the consent text rules out passing data to third parties, so from then on Claude sessions don't read pulled rows. |

### Proposed (to be confirmed)

| Proposal | Why |
|---|---|
| **LimeSurvey is read through its RemoteControl 2 API** (`export_responses`) | The only scripted way. Its administrator has to switch it on. Until then: a CSV exported by hand into the same folder; the steps after it are the same. |


## 3 The pipeline

| Stage | Content | Rule |
|---|---|---|
| **Raw** | one folder per pull: the database's tables, the survey answers, a manifest (time of the pull, rows per table) | never edited |
| **Processed** | one tidy table per kind of event (visits, attempts, ratings, marks, glossary), the students, the survey answers (one row per answer) | nothing is interpreted: odd rows are flagged, not dropped |
| **Analysis** | summary tables, above all one row per student × module × unit; built in notebooks or small functions | rebuilt at any time |

What counts as relevant is not known yet. So every choice that depends on the question (idle cut-offs, misclicks, scores) belongs in the last stage, where it can change without a new pull.

Lookup tables, kept with the scripts:
- **Units.** The same unit has different names: a visit has `/learning/e2-damped-oscillations` or `/test/test-e-damped`, an attempt `e2-damped-oscillations-module` or `e-damped-oscillations-test`, a rating `e2-damped-oscillations`. Two ratings cover two routes: `t2-free-oscillations` (T1 and T2) and `p3-pendulum` (p2 and p3).
- **Survey items.** Construct, scale (0–5, 1–6, 0–10 and 0–4 all occur), reversed or not, and the counterpart: most batteries exist twice, for the Lernmodul and for the Praktikumsbuch (`PB…`).

**Comparing results between people:** pulls made at different times differ. `received_at` is the server's clock, so a common cut-off on it gives everyone the same rows, apart from students deleted in between.


## 4 What the data can and can't say

- **Matching** survey and module data works only through the code (e.g. `MA07G`), the module and the date. Codes aren't unique; a shared code, and one student with two accounts, look the same. Such cases are flagged, not guessed.
- **Page times include time in a hidden tab** (`analytics.ts` ends a visit only on navigation or `pagehide`). Glossary times don't. Long visits need a cut-off in the analysis.
- **Pairs and guests:** who worked on the partner's account or as a guest has no module data and looks like someone who didn't use the module.
- **Dev mode and test accounts aren't marked** in the database.
- **The choice of guide (E1, T2, …) isn't logged**; the survey asks for it (`Variante`).
- **The modules change during the semester.** Each attempt stores its question's text, so changed questions can be found; changed page texts can't, except through the modules' git history.
- **No causal claim from Lernmodul vs. Praktikumsbuch:** the students choose, and the survey draft has no knowledge test, only self-reports.
- **Interim results** are for the pipeline and for finding data problems. The main comparisons should be written down before looking at them.


## 5 Open items

- **Export on the server:** deploy the portal, add `export_keys` to the server's `api/config.php`, first pull. A pull made before the first students can be kept as test data.
- **Consent and storage:** the consent text (`../interapt-portal/login/index.html`) promises processing „ausschließlich auf der sicheren IT-Infrastruktur der Universität Göttingen und der GWDG“. Everyone who pulls has their own copy, so this holds for each of their machines. To be confirmed with the data protection officer, who still has to agree to the text anyway.
- **Withdrawals** must reach the local copies: delete older pulls on every machine and pull again. The survey answers have to be deleted in LimeSurvey separately.
- **Sharing other than through git** (a zip, a synced folder) would include `interapt-data/` and notebook outputs.
- **LimeSurvey (Monday, 2026-12-14):** the address, who runs it, whether RemoteControl is on, and an account that may export. The final survey as `.lss` (structure and settings, no answers), to check the codes and whether answers get a timestamp: without one, module use before and after t1 can't be told apart.
- **Survey questions worth adding, if still possible:** whose account was used (own, partner's, guest), and the module username (optional).
- **Test accounts:** a course key of their own (cohort `test`) would mark them without any code.
- **Hidden tabs:** ending a visit when the tab is hidden and starting a new one on return would fix the page times without a schema change (in the modules).
- **The t2 survey** (after the protocols) isn't drafted here yet; its dates are open.
