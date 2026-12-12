"""Reads a pull (pull.py) into pandas: one DataFrame per table, with proper types and nothing else changed.

    from load import load_pull
    data = load_pull()                  # the latest pull; load_pull("2026-12-14T090000Z") for a certain one
    data["page_visits"]

Times are in UTC. `module` is the module's name ('pohl', ...) beside module_id. users has no usernames, they never
leave the server; user_id links the other tables to users.id.
"""

import json
from pathlib import Path

import pandas as pd

RAW_DIR = Path(__file__).resolve().parent / "interapt-data" / "raw"

# The tables' columns (interapt-portal/api/schema.sql) and how to read them. Needed for tables that are still empty,
# and because the files hold times, decimals and JSON as text. A column missing here is kept as it comes.
COLUMNS = {
    "modules": {"id": "int", "name": "text", "created_at": "time"},
    "users": {
        "id": "int", "cohort": "text", "codename": "text", "consent_at": "time", "created_at": "time",
        "last_active": "time",
    },
    "page_visits": {
        "id": "int", "user_id": "int", "module_id": "int", "route": "text", "subpage": "text", "query": "text",
        "duration_s": "float", "started_at": "time", "received_at": "time",
    },
    "question_attempts": {
        "id": "int", "user_id": "int", "module_id": "int", "kind": "text", "unit_id": "text", "question_id": "text",
        "attempt_no": "int", "is_correct": "bool", "points_awarded": "int", "max_points": "int", "answer": "json",
        "correct_answer": "json", "texts": "json", "answered_at": "time", "received_at": "time",
    },
    "effort_ratings": {
        "id": "int", "user_id": "int", "module_id": "int", "unit_id": "text", "rating": "int", "shown_at": "time",
        "answered_at": "time", "context": "json", "received_at": "time",
    },
    "mark_events": {
        "id": "int", "user_id": "int", "module_id": "int", "event_id": "text", "mark_id": "text", "action": "text",
        "kind": "text", "route": "text", "subpage": "text", "anchor": "json", "event_at": "time",
        "received_at": "time",
    },
    "glossary_views": {
        "id": "int", "user_id": "int", "module_id": "int", "event_id": "text", "term": "text", "source": "text",
        "searched": "bool", "resumed": "bool", "route": "text", "subpage": "text", "opened_at": "time",
        "duration_s": "float", "received_at": "time",
    },
}

CONVERT = {
    "int": lambda s: s.astype("Int64"),         # nullable: a rating without an answer stays missing, not 0 or NaN
    "float": lambda s: pd.to_numeric(s).astype("float64"),
    "bool": lambda s: s.astype("Int64").astype("boolean"),
    "text": lambda s: s.astype("string"),
    # DATETIME(3) has milliseconds, TIMESTAMP has none
    "time": lambda s: pd.to_datetime(s, utc=True, format="ISO8601"),
    "json": lambda s: s.map(lambda v: json.loads(v) if isinstance(v, str) else None).astype("object"),
}


def pulls(raw_dir: Path = RAW_DIR) -> list[str]:
    """The names of all pulls, oldest first."""
    return sorted(p.parent.name for p in Path(raw_dir).glob("[0-9]*/manifest.json"))


def load_pull(name: str | None = None, raw_dir: Path = RAW_DIR) -> dict[str, pd.DataFrame]:
    """All tables of one pull, by default the latest."""
    if name is None:
        names = pulls(raw_dir)
        if not names:
            raise FileNotFoundError(f"no pull in {raw_dir}: run pull.py first")
        name = names[-1]
    folder = Path(raw_dir) / name
    data = {table: _read_table(folder / f"{table}.jsonl", columns) for table, columns in COLUMNS.items()}

    names_by_id = data["modules"].set_index("id")["name"]
    for table, df in data.items():
        if "module_id" in df:
            df.insert(df.columns.get_loc("module_id") + 1, "module", df["module_id"].map(names_by_id).astype("string"))
    return data


def _read_table(path: Path, columns: dict[str, str]) -> pd.DataFrame:
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    df = pd.DataFrame(rows, columns=None if rows else list(columns), dtype="object")
    for column, kind in columns.items():
        df[column] = CONVERT[kind](df[column])
    return df
