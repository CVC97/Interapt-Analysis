"""The survey answers at a glance, in the browser:  streamlit run dashboard.py

Only numbers about groups: n, mean, SD and counts per answer option. No single response, no code, no free text.
Small groups are shown too (few students use the Lernmodul), so n always stands beside the numbers: with n = 1 a
"mean" is one person's answer. Runs on this computer only (.streamlit/config.toml); everyone starts it with their
own data.
"""

import pandas as pd

from helpers.load import CODE_PARTS, load_survey, survey_exports

# Never shown, not even counted: the personal code's parts.
HIDDEN_QUESTIONS = {part.split("_")[0] for part in CODE_PARTS}

# The same items for the Lernmodul and the Praktikumsbuch, side by side. Subquestions are paired by their code.
PAIRS = [
    ("Dauer", "PBDauer"),
    ("teamwork", "PBteamwork"),
    ("RehfeldtExp", "PBRefehldtExp"),           # sic: the survey's code
    ("Vorbereitet", "PBVorbereitet"),
    ("ICAPBasisLM", "ICAPBasisPB"),
    ("ICAPInteraktivLM", "ICAPInteraktivPB"),
    ("CogLoadLM", "CogLoadPB"),
    ("KIM", "PBKIM"),
    ("RehfeldtSkript", "PBRehfeldtSkript"),
]


# ── Statistics (no Streamlit here, so they can be tested) ─────────────────────────────────────────────────────────

def shown_questions(codebook: pd.DataFrame) -> list[str]:
    """The questions the dashboard shows, in the survey's order: everything but free texts and the code."""
    rows = codebook[(codebook["kind"] != "text") & ~codebook["question"].isin(HIDDEN_QUESTIONS)
                    & codebook["question"].notna()]
    return list(dict.fromkeys(rows["question"]))


def summarise(responses: pd.DataFrame, codebook: pd.DataFrame, question: str) -> pd.DataFrame:
    """One question as a table of group numbers, each with its n."""
    rows = codebook[(codebook["question"] == question) & (codebook["kind"] != "text")]    # no free text ("other")
    kind, kind_of = rows["kind"].iloc[0], rows["type"].iloc[0]
    if kind_of == "R":
        return _ranking(responses, rows)
    if kind == "bool":
        return _ticked(responses, rows)
    if kind == "category":
        return _counts(responses[rows["column"].iloc[0]], rows["labels"].iloc[0])
    return _numbers(responses, rows)


def _item(row) -> str:
    """The subquestion's text, or the question's where it has none."""
    for key in ("subtext", "subquestion", "text"):
        if isinstance(row[key], str) and row[key]:
            return row[key]
    return ""


def _numbers(responses, rows) -> pd.DataFrame:
    table = []
    for _, row in rows.iterrows():
        values = responses[row["column"]].dropna().astype(float)
        line = {"item": _item(row), "n": len(values)}
        line["mean"] = values.mean()
        line["SD"] = values.std()       # NaN for n = 1
        if isinstance(row["labels"], dict) and len(row["labels"]) <= 11:     # a scale: how often each option
            for value in row["labels"]:
                line[str(value)] = int((values == value).sum())
        table.append(line)
    return pd.DataFrame(table)


def _counts(values: pd.Series, labels: dict | None) -> pd.DataFrame:
    values = values.dropna()
    options = list(labels) if labels else sorted(values.unique())
    return pd.DataFrame([{
        "option": (labels or {}).get(option, option),
        "count": int((values == option).sum()),
        "share": (values == option).mean() if len(values) else None,
    } for option in options]).assign(n=len(values))


def _ticked(responses, rows) -> pd.DataFrame:
    table = []
    for _, row in rows.iterrows():
        values = responses[row["column"]].dropna()          # NA: the question wasn't shown
        table.append({"item": _item(row), "n": len(values), "ticked": int(values.sum()),
                      "share": values.mean() if len(values) else None})
    return pd.DataFrame(table)


def _ranking(responses, rows) -> pd.DataFrame:
    ranks = responses[list(rows["column"])]
    answered = ranks.notna().any(axis="columns")
    labels = rows["labels"].iloc[0] or {}
    table = []
    for option, label in labels.items():
        rank = ranks.eq(option).to_numpy().argmax(axis=1) + 1
        chosen = ranks.eq(option).any(axis="columns") & answered
        table.append({"option": label, "n": int(answered.sum()),
                      "ranked": int(chosen.sum()),
                      "mean rank": pd.Series(rank[chosen.to_numpy()]).mean() if chosen.any() else None})
    return pd.DataFrame(table)


def compare(responses: pd.DataFrame, codebook: pd.DataFrame) -> pd.DataFrame:
    """The paired items (PAIRS): n, mean and SD for the Lernmodul and the Praktikumsbuch side by side."""
    table = []
    for module_question, book_question in PAIRS:
        module = codebook[codebook["question"] == module_question]
        book = codebook[codebook["question"] == book_question]
        book = book.set_index(book["subquestion"].fillna(""))
        for _, row in module.iterrows():
            key = row["subquestion"] if isinstance(row["subquestion"], str) else ""
            line = {"question": module_question, "item": _item(row)}
            for side, column in (("Lernmodul", row["column"]),
                                 ("Praktikumsbuch", book.loc[key, "column"] if key in book.index else None)):
                values = responses[column].dropna().astype(float) if column in responses else pd.Series(dtype=float)
                line[f"{side}: n"] = len(values)
                line[f"{side}: mean"] = values.mean()
                line[f"{side}: SD"] = values.std()
            table.append(line)
    return pd.DataFrame(table)


def times(responses: pd.DataFrame, codebook: pd.DataFrame) -> pd.DataFrame:
    """Seconds per page of the survey (submitted responses)."""
    rows = codebook[codebook["type"] == "time"]
    table = []
    for _, row in rows.iterrows():
        values = responses.loc[responses["complete"].fillna(False), row["column"]].dropna()
        page = "whole survey" if row["column"] == "time_total" else row["group"] if isinstance(row["group"], str) else row["column"]
        table.append({"page": page, "n": len(values),
                      "median s": values.median(), "mean s": values.mean(), "SD s": values.std()})
    return pd.DataFrame(table)


# ── The page ──────────────────────────────────────────────────────────────────────────────────────────────────────

def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="INTERAPT – surveys", layout="wide")
    st.title("INTERAPT – surveys")

    exports = survey_exports()
    if not exports:
        st.error("No survey archive yet: put the .lsa into interapt-data/raw/limesurvey/<label>_<survey id>/, "
                 "e.g. t1_925571/.")
        return
    folder = st.sidebar.selectbox("Survey", list(exports))
    survey = st.cache_data(load_survey)(folder)
    responses, codebook, info = survey["responses"], survey["codebook"], survey["info"]

    st.sidebar.caption(f"{info['title']}\n\nExport: {info['file'].rsplit('/', 1)[-1]}")
    complete_only = st.sidebar.checkbox("Submitted responses only", value=True)
    chosen = responses[responses["complete"].fillna(False)] if complete_only else responses
    for question, title in (("Versuch", "Versuch"), ("Lernmodul", "Prepared with")):
        if question in chosen:
            labels = codebook.loc[codebook["question"] == question, "labels"].iloc[0] or {}
            options = st.sidebar.multiselect(title, list(labels), default=list(labels),
                                             format_func=lambda code, labels=labels: labels.get(code, code))
            chosen = chosen[chosen[question].isin(options)]
    days = chosen["startdate"].dt.tz_convert("Europe/Berlin").dt.date
    if days.notna().any():
        first, last = days.min(), days.max()
        period = st.sidebar.date_input("Started between", (first, last), min_value=first, max_value=last)
        if isinstance(period, tuple) and len(period) == 2:
            chosen = chosen[days.loc[chosen.index].between(*period)]

    st.markdown(f"**{len(chosen)} responses** in this selection. Mind the n beside each number: some groups are "
                "very small. Free texts and the personal code are never shown.")
    if chosen.empty:
        st.warning("No responses in this selection.")
        return

    number = {"mean": "{:.2f}", "SD": "{:.2f}", "share": "{:.0%}", "mean rank": "{:.1f}"}
    style = lambda table: table.style.format({c: f for c, f in number.items() if c in table}, na_rep="")

    questions, pairs, page_times = st.tabs(["Questions", "Lernmodul vs. Praktikumsbuch", "Time per page"])
    with questions:
        shown = shown_questions(codebook)
        for (page, group), rows in codebook[codebook["question"].isin(shown)].groupby(
                ["group_order", "group"], sort=True):
            with st.expander(f"{int(page)}. {group}"):
                for question in dict.fromkeys(rows["question"]):
                    first = rows[rows["question"] == question].iloc[0]
                    st.markdown(f"**{question}** – {first['text']}")
                    if first["relevance"] not in ("", "1", None):
                        st.caption(f"Shown only if: {first['relevance']}")
                    st.dataframe(style(summarise(chosen, codebook, question)), hide_index=True)
    with pairs:
        st.caption("Each side counts those who answered it; some items were shown only to one group "
                   "(conditions in the Questions tab).")
        table = compare(chosen, codebook)
        st.dataframe(table.style.format({c: "{:.2f}" for c in table if c.endswith(("mean", "SD"))}, na_rep=""),
                     hide_index=True)
    with page_times:
        table = times(chosen, codebook)
        st.dataframe(table.style.format({c: "{:.0f}" for c in table if c.endswith(" s")}, na_rep=""),
                     hide_index=True)


if __name__ == "__main__":
    main()
