# INTERAPT – analysis

Scripts for analysing the data of the learning modules (`https://interapt.uni-goettingen.de/`). They are shared; **the data never is**: everyone pulls it from the server themselves. Why it works this way, and what the data can and can't say: `design_notes.md`.

```
pull.py             fetches all data from the server into interapt-data/raw/<time in UTC>/
load.py             reads a pull into pandas, one DataFrame per table
analysis.ipynb      the analysis (so far: rows and students per table)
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

Each run is a complete, new copy. In Python:

```python
from load import load_pull, pulls

data = load_pull()              # the latest pull; load_pull('2026-12-14T090000Z') for a certain one
data['question_attempts']
```

The tables and their columns are explained in the portal's `api/schema.sql`. All times are in UTC.


## Rules for the data

- **Never commit or pass on `interapt-data/`.** Share the project through git, not as a copy of the folder: a zip or a synced folder would include the data.
- **Clear notebook outputs** before sending a notebook any other way than git.
- **When a student withdraws:** delete them on the server, then delete all older pulls on every computer and pull again.
