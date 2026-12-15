"""Which survey response belongs to which module account (design_notes.md, section 4).

The only link is the personal code, and it isn't unique. So a script proposes and a person decides:
candidates() lists, per response, the accounts whose code fits, with the evidence for each (activity in the module
the response is about, before it was submitted; logged against reported minutes; the guide the student said they
use against the guide pages they visited). The decisions (matching_app.py) are kept in
interapt-data/matching/decisions.csv, one row per decision, never edited: the latest per response counts.

    from matching import matches
    matches()           # survey, response id, user id of every response decided as a match
"""

import csv
import getpass
import os
from datetime import datetime, timezone

import pandas as pd

from load import DATA_DIR

DECISIONS = DATA_DIR / "matching" / "decisions.csv"
DECISION_COLUMNS = ["survey_id", "response_id", "status", "user_id", "decided_by", "decided_at", "note"]
STATUSES = {"match": "match", "none": "no account", "unclear": "unclear"}

MODULE_OF_VERSUCH = {"Pohl": "pohl", "KrslP": "precession"}     # the survey's answer → the module's name
# The guide pages of the Pohl module and the variants („Kürzel“) they offer (the survey's question Variante).
VARIANTS_OF_PAGE = {
    "/target/tar-experiment": {"E1", "E2", "E3"},
    "/target/tar-theory": {"T1", "T2"},
    "/target/tar-chaos": {"A"},
    "/target/tar-simulation": {"P"},
}
VISIT_CAP_S = 30 * 60   # a visit counts at most this long: page times include time in a hidden tab


def candidates(survey: dict, data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per response and fitting account, or one row with no account where none fits.

    code_fit: "full" (all five characters), "prefix" (the first four: the survey had no birthplace, or the account's
    fifth character differs), "near" (one of the first four characters differs, only looked for when nothing fits
    better). Activity counts only what happened before the response was submitted (or last changed).
    """
    responses, info = survey["responses"], survey["info"]
    users = data["users"].dropna(subset=["codename"])
    visits = data["page_visits"]

    rows = []
    for _, r in responses.iterrows():
        code = r.get("codename") if pd.notna(r.get("codename")) else None
        prefix = r.get("codename_prefix") if pd.notna(r.get("codename_prefix")) else None
        until = r["submitdate"] if pd.notna(r["submitdate"]) else r.get("datestamp")
        module = MODULE_OF_VERSUCH.get(r.get("Versuch"))
        base = {
            "survey": info["label"], "survey_id": info["survey_id"], "response_id": int(r["id"]),
            "submitted": r["submitdate"], "complete": bool(r["complete"]), "code": code or (prefix and prefix + "?"),
            "versuch": r.get("Versuch"), "prepared_with": r.get("Lernmodul"), "variante": r.get("Variante"),
            "reported_min": r.get("Dauer"), "worked": r.get("alleine"),
        }
        found = pd.DataFrame()
        for fit, chosen in (("full", users["codename"] == code if code else None),
                            ("prefix", users["codename"].str[:4] == prefix if prefix else None),
                            ("near", users["codename"].map(lambda c: _one_off(c[:4], prefix)) if prefix else None)):
            if chosen is not None and chosen.any():
                found = users[chosen].assign(code_fit=fit)
                break
        if found.empty:
            rows.append({**base, "candidates": 0})
            continue
        for _, u in found.iterrows():
            mine = visits[(visits["user_id"] == u["id"]) & (visits["module"] == module)]
            before = mine[mine["started_at"] <= until] if pd.notna(until) else mine.iloc[:0]
            seen = set(before["route"])
            fits = {v for page, variants in VARIANTS_OF_PAGE.items() if page in seen for v in variants}
            rows.append({
                **base, "candidates": len(found), "user_id": int(u["id"]), "cohort": u["cohort"],
                "account_code": u["codename"], "code_fit": u["code_fit"],
                "visits_before": len(before), "visits_after": len(mine) - len(before),
                "logged_min": round(before["duration_s"].clip(upper=VISIT_CAP_S).sum() / 60, 1),
                "first_visit": mine["started_at"].min(), "guide_variants_seen": "/".join(sorted(fits)) or None,
                "variante_fits": (r.get("Variante") in fits) if pd.notna(r.get("Variante")) and fits else None,
            })
    return pd.DataFrame(rows)


def _one_off(a: str, b: str | None) -> bool:
    return b is not None and len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1


def decisions() -> pd.DataFrame:
    """Every decision made, oldest first."""
    if not DECISIONS.exists():
        return pd.DataFrame(columns=DECISION_COLUMNS)
    return pd.read_csv(DECISIONS, dtype={"survey_id": str, "response_id": "Int64", "user_id": "Int64"})


def current() -> pd.DataFrame:
    """The latest decision per response."""
    return decisions().drop_duplicates(["survey_id", "response_id"], keep="last").reset_index(drop=True)


def matches() -> pd.DataFrame:
    """survey_id, response_id and user_id of every response currently decided as a match."""
    now = current()
    return now.loc[now["status"] == "match", ["survey_id", "response_id", "user_id"]].reset_index(drop=True)


def decide(survey_id: str, response_id: int, status: str, user_id: int | None = None, note: str = "",
           by: str | None = None) -> None:
    """Records a decision; it replaces earlier ones for this response (they stay in the file)."""
    if status not in STATUSES or (status == "match") != (user_id is not None):
        raise ValueError(f"{status!r} with user {user_id!r}: a match needs a user, the others none")
    DECISIONS.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    new = not DECISIONS.exists()
    with open(os.open(DECISIONS, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(DECISION_COLUMNS)
        writer.writerow([survey_id, response_id, status, "" if user_id is None else user_id,
                         by or getpass.getuser(), datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), note])
