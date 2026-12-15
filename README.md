# INTERAPT – analysis

Scripts for analysing the data of the learning modules (`https://interapt.uni-goettingen.de/`). They are shared; **the data never is**: everyone pulls it from the server themselves. Why it works this way, and what the data can and can't say: `design_notes.md`.

```
pull.py             fetches the database from the server into interapt-data/raw/database/<time in UTC>/
add_survey.py       files a LimeSurvey export into interapt-data/raw/limesurvey/<label>_<survey id>/<export time>.lsa
load.py             reads both into pandas: load_pull() and load_survey(); SURVEYS lists the surveys (t1, t2)
dashboard.py        the survey answers in the browser: n, mean, SD, counts; never single responses
matching.py         which survey response belongs to which account: candidates and decisions
matching_app.py     deciding the matches in the browser
analysis.ipynb      the analysis (so far: what there is)
.streamlit/         keeps the two browser apps on this computer, without usage statistics
interapt-data/      the data (gitignored, only on your computer)
```


## Setup (once per computer)

Python 3.11 or newer. With [uv](https://docs.astral.sh/uv/):

```bash
uv venv .venv_interapt
uv pip install --python .venv_interapt/bin/python -r requirements.txt
source .venv_interapt/bin/activate
nbstripout --install        # git then commits notebooks without their outputs
python pull.py              # makes your personal key
```

The last command prints one line. It goes into `export_keys` in `api/config.php` on the server; whoever looks after the server (Carlo) adds it. The line holds only the key's hash and may be sent. The key itself is in `~/.config/interapt/config.toml` and stays there.


## Use

```bash
python pull.py
```

Each run is a complete, new copy of the database. The surveys can't be pulled: in LimeSurvey, export the **survey archive** (*Export → Survey archive (.lsa)*), then

```bash
python add_survey.py ~/Downloads/survey_archive_925571.lsa
```

It moves the file (no copy stays in the downloads) to `interapt-data/raw/limesurvey/t1_925571/`, named after the time of the export. A new survey (t2) is refused until its id is added to `SURVEYS` in `load.py`: one line, `"<id>": "t2"`. In Python:

```python
from load import load_pull, load_survey

data = load_pull()              # the database, latest pull; load_pull('2026-12-14T090000Z') for a certain one
data['question_attempts']

survey = load_survey('t1')      # the latest export of t1 (also by id: load_survey('925571'))
survey['responses']             # one row per response, columns by question code (KIM_KIM1, CodeB, ...)
survey['codebook']              # per column: question, page, type, texts, condition, answer labels
```

The database's tables are explained in the portal's `api/schema.sql`. All times are in UTC (LimeSurvey's are converted from German time).


## The browser apps

Started from this directory (so `.streamlit/config.toml` applies), each opens in the browser and runs on this computer only:

```bash
streamlit run dashboard.py          # how each question was answered: group numbers only
streamlit run matching_app.py       # deciding which response belongs to which account
```

**The dashboard** shows, per question and filtered by Versuch, Lernmodul/Praktikumsbuch and date, n, mean and SD, and how often each answer option was chosen; the paired Lernmodul and Praktikumsbuch items side by side; the time per survey page. Small groups are shown too, with their n: a "mean" with n = 1 is one person's answer. Free texts, codes and single responses are never shown.

**The matching** lists each response with the accounts whose code fits (all five characters, the first four, or one character off) and the evidence: activity in that module before the response, logged against reported minutes, the guide pages visited against the variant named. Decide per response (an account, no account, unclear); responses with exactly one fitting, active candidate can be accepted in one go. The decisions go to `interapt-data/matching/decisions.csv` (one row per decision, the latest counts) and are read with `from matching import matches`.


## Rules for the data

- **Never commit or pass on `interapt-data/`.** Share the project through git, not as a copy of the folder: a zip or a synced folder would include the data.
- **Clear notebook outputs** before sending a notebook any other way than git.
- **When a student withdraws:** delete them on the server and in LimeSurvey, then delete all older pulls and survey exports on every computer, pull again and export the survey again.
