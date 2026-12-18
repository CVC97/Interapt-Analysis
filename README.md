# INTERAPT – analysis

Scripts for analysing the data of the learning modules (`https://interapt.uni-goettingen.de/`). They are shared; **the data never is**: everyone pulls it from the server themselves. Why it works this way, and what the data can and can't say: `design_notes.md`.

```
pull.py             fetches the database from the server into interapt-data/raw/database/<time in UTC>/
dashboard.py        the survey answers in the browser: n, mean, SD, counts; never single responses
analysis.ipynb      the analysis: calls the helpers and shows the results
helpers/            the code behind them, imported, never run directly:
  load.py             reads the database pulls and the survey archives into pandas: load_pull(), load_survey()
  scales.py           Lernmodul vs. Praktikumsbuch per scale (Rehfeldt, ICAP, CogLoad, KIM): scores, tests, figure
  engagement.py       ICAP from the module logs: per unit passive, active, constructive; a profile per student
.streamlit/         keeps the dashboard on this computer, without usage statistics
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

Each run is a complete, new copy of the database. The surveys can't be pulled: in LimeSurvey, export the **survey archive** (*Export → Survey archive (.lsa)*) and move it into the survey's folder, `interapt-data/raw/limesurvey/<label>_<survey id>/`:

```
interapt-data/raw/limesurvey/t1_925571/survey_archive_925571.lsa
interapt-data/raw/limesurvey/t2_<id>/...
```

The file name doesn't matter: the newest archive in a folder (by the time LimeSurvey made it) is read. An archive of another survey in the folder is refused. Move rather than copy, so no copy stays in the downloads. In Python:

```python
from helpers.load import load_pull, load_survey

data = load_pull(exclude_users=[8])   # the database, latest pull, without mock/test accounts; or load_pull('2026-12-14T090000Z')
data['question_attempts']

survey = load_survey('t1')      # the newest archive of t1 (also by id: load_survey('925571'))
survey['responses']             # one row per response, columns by question code (KIM_KIM1, CodeB, ...)
survey['codebook']              # per column: question, page, type, texts, condition, answer labels
```

The database's tables are explained in the portal's `api/schema.sql`. All times are in UTC (LimeSurvey's are converted from German time).


## The dashboard

Started from this directory (so `.streamlit/config.toml` applies), it opens in the browser and runs on this computer only:

```bash
streamlit run dashboard.py          # how each question was answered: group numbers only
```

It shows, per question and filtered by Versuch, Lernmodul/Praktikumsbuch and date, n, mean and SD, and how often each answer option was chosen; the paired Lernmodul and Praktikumsbuch items side by side; the time per survey page. Small groups are shown too, with their n: a "mean" with n = 1 is one person's answer. Free texts, codes and single responses are never shown.


## Rules for the data

- **Never commit or pass on `interapt-data/`.** Share the project through git, not as a copy of the folder: a zip or a synced folder would include the data.
- **Clear notebook outputs** before sending a notebook any other way than git.
- **When a student withdraws:** delete them on the server and in LimeSurvey, then delete all older pulls and survey exports on every computer, pull again and export the survey again.
