"""Deciding which survey response belongs to which account:  streamlit run matching_app.py

Shows single responses, codes and accounts, unlike the dashboard: for whoever does the matching only. The logic and
the decisions file are in matching.py.
"""

import getpass

import pandas as pd

from load import load_pull, load_survey, survey_exports
from matching import STATUSES, candidates, current, decide


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="INTERAPT – matching", layout="wide")
    st.title("INTERAPT – matching survey responses to accounts")

    exports = survey_exports()
    if not exports:
        st.error("No survey export yet: file one with add_survey.py.")
        return
    folder = st.sidebar.selectbox("Survey", list(exports))
    survey = load_survey(folder)
    data = load_pull()
    table = candidates(survey, data)
    survey_id = survey["info"]["survey_id"]

    now = current()
    now = now[now["survey_id"] == survey_id].set_index("response_id")
    who = st.sidebar.text_input("Decided by", getpass.getuser())
    show = st.sidebar.radio("Show", ["undecided", "unclear", "all"])
    st.sidebar.caption("Times in German time. Activity counts only what happened before the response was "
                       "submitted; logged minutes count each page visit up to 30 min.")

    taken = now[now["status"] == "match"]
    responses = table.drop_duplicates("response_id")
    status = responses["response_id"].map(now["status"]) if len(now) else pd.Series(index=responses.index)
    keep = {"undecided": status.isna(), "unclear": status == "unclear", "all": status.notna() | status.isna()}[show]
    st.markdown(f"{len(responses)} responses, {int(status.notna().sum())} decided "
                f"({int((status == 'match').sum())} matched).")

    # Proposals strong enough to accept in one go: one candidate, the code fits fully or (without birthplace) in
    # its first four characters, and the account was active in this module before the response.
    strong = table[(table["candidates"] == 1) & table["code_fit"].isin(["full", "prefix"])
                   & (table.get("visits_before", 0) > 0) & ~table["response_id"].isin(now.index)]
    if len(strong):
        st.info(f"{len(strong)} undecided responses have exactly one candidate whose code fits and who used the "
                "module before answering.")
        if st.button(f"Accept these {len(strong)} as matches"):
            for _, row in strong.iterrows():
                decide(survey_id, int(row["response_id"]), "match", int(row["user_id"]),
                       "accepted in bulk: one candidate, code fits, active before", who)
            st.rerun()

    berlin = lambda t: t.tz_convert("Europe/Berlin").strftime("%d.%m. %H:%M") if pd.notna(t) else "–"
    for _, response in responses[keep.to_numpy()].sort_values("submitted").iterrows():
        rid = int(response["response_id"])
        rows = table[table["response_id"] == rid]
        decided = now.loc[rid] if rid in now.index else None
        label = (f"#{rid} · {berlin(response['submitted'])} · {response['versuch']} · code {response['code']} · "
                 f"{int(response['candidates'])} candidate(s)"
                 + (f" · **{STATUSES[decided['status']]}**" + (f" user {decided['user_id']}" if pd.notna(decided['user_id']) else "")
                    if decided is not None else ""))
        with st.expander(label):
            facts = response[["complete", "prepared_with", "variante", "reported_min", "worked"]]
            st.dataframe(facts.to_frame().T, hide_index=True)
            options = ["none", "unclear"]
            if response["candidates"]:
                shown = rows[["user_id", "cohort", "account_code", "code_fit", "visits_before", "visits_after",
                              "logged_min", "first_visit", "guide_variants_seen", "variante_fits"]].copy()
                shown["first_visit"] = shown["first_visit"].map(berlin)
                shown["already matched"] = shown["user_id"].map(
                    lambda u: ", ".join(f"#{i}" for i in taken.index[taken["user_id"] == u] if i != rid) or "")
                st.dataframe(shown, hide_index=True)
                options = [int(u) for u in rows["user_id"]] + options
            choice = st.radio("Decision", options, key=f"choice{rid}", horizontal=True,
                              format_func=lambda o: f"user {o}" if isinstance(o, int) else STATUSES[o])
            note = st.text_input("Note (optional)", key=f"note{rid}")
            if st.button("Save", key=f"save{rid}"):
                if isinstance(choice, int):
                    decide(survey_id, rid, "match", choice, note, who)
                else:
                    decide(survey_id, rid, choice, None, note, who)
                st.rerun()


if __name__ == "__main__":
    main()
