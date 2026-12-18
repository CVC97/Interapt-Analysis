"""ICAP from the learning modules' logs: what each student did in a module, as passive, active or constructive.

    from helpers.load import load_pull
    from helpers import engagement
    data = load_pull(exclude_users=[8])         # mock and test accounts are dropped when loading
    units = engagement.units(data)              # one row per student, module and unit, with the evidence per mode
    engagement.indicators(data)                 # per student and module: the counts behind it
    profile = engagement.profile(units)         # per student and module: P, A, C and overall, on 1–6
    engagement.prevalence(units)                # which behaviours occur in how many units: what separates
    engagement.plot(profile)

The logs show what students did, not how they thought: this is ICAP by observable behaviour (as Chi & Wylie classify
it), coarser than the mode itself, and on another scale than the survey's ICAP items. Interactive isn't visible (pair
work happens outside the module). The Praktikumsbuch logs nothing, so there is no counterpart to compare with.

The mapping (Carlo, 2026-12-18; design_notes.md):
    passive       read the unit's pages, nothing else
    active        „Wichtig“ marks; glossary terms looked up; time in a simulation (Pohl only: precession's and
                  diffusion's simulations sit inside the learning pages and gate „Weiter“, so everyone uses them)
    constructive  learning questions answered (they are voluntary in all modules); trying again after a wrong answer
                  until correct; „Unklar“ marks resolved later
A unit is one sub-page of a learning route (/learning/t2-free-oscillations, page 2) or of one of Pohl's simulation
pages: a route has 3–8 of them, so a student's shares get steps of a few per cent instead of 0, ½ or 1 (Carlo,
2026-12-18: per route nearly every score was 1 or 6). Marks carry their sub-page; answers and glossary views are
placed on the sub-page that was open at that moment. Counts grow with the amount worked through, so the profile is
per unit: in what share of their sub-pages a student showed each mode, the constructive share only among the
sub-pages that offer a question (or show constructive evidence otherwise), put on 1–6 like the survey's items (only
the range is shared: these are shares, not agreement).
Tests are left out (they measure performance, not engagement), as are decision, guide and start pages.
"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

VISIT_CAP_S = 30 * 60       # a visit counts at most this long: a hidden tab keeps the clock running
MIN_UNIT_S = 15             # a sub-page counts as worked on from this much time on it (or any evidence on it)
MIN_GLOSSARY_S = 2          # shorter glossary views are misclicks
SIM_MIN_S = 30              # time in a simulation page that counts as using it
LOOKUP_SOURCES = ("link", "mark-context", "list")      # a term opened on purpose (not the list itself, not „back“)

MODES = ["P", "A", "C"]
MODE_NAMES = {"P": "passive", "A": "active", "C": "constructive"}


def page_kind(route: pd.Series) -> pd.Series:
    """learning, simulation, test, decision, target (the guides) or start, from the route's first part."""
    kind = route.str.extract(r"^/?([^/?]*)")[0].replace("", "start")
    return kind.astype("string")


def _unit_of_question(unit_id: pd.Series) -> pd.Series:
    """A learning question's unit_id ('t2-free-oscillations-module') as its route ('/learning/t2-free-oscillations')."""
    return ("/learning/" + unit_id.str.removesuffix("-module")).astype("string")


def _visits(data: dict) -> pd.DataFrame:
    """The visits to learning and simulation pages, with capped seconds; a page without sub-pages is sub-page 1."""
    visits = data["page_visits"].copy()
    visits["kind"] = page_kind(visits["route"])
    visits = visits[visits["kind"].isin(["learning", "simulation"])].copy()
    visits["subpage"] = visits["subpage"].fillna("1").astype("string")
    visits["seconds"] = visits["duration_s"].clip(upper=VISIT_CAP_S).fillna(0)
    return visits


def _place(events: pd.DataFrame, at: str, visits: pd.DataFrame) -> pd.DataFrame:
    """Adds `subpage` to events that have a route and a time: their own where recorded, else the sub-page of the
    latest visit to that route that started before the event, else 1."""
    events = events.reset_index(drop=True)
    own = events["subpage"].astype("string") if "subpage" in events else pd.Series(pd.NA, index=events.index,
                                                                                   dtype="string")
    timed = events[events[at].notna() & events["route"].notna()].sort_values(at)
    opened = visits[["user_id", "module", "route", "started_at", "subpage"]].rename(columns={"subpage": "_open"})
    placed = pd.merge_asof(timed.reset_index(), opened.sort_values("started_at"), left_on=at, right_on="started_at",
                           by=["user_id", "module", "route"], direction="backward").set_index("index")["_open"]
    return events.drop(columns="subpage", errors="ignore").assign(
        subpage=own.fillna(placed.reindex(events.index).astype("string")).fillna("1"))


def _glossary_lookups(data: dict, visits: pd.DataFrame) -> pd.DataFrame:
    views = data["glossary_views"]
    views = views[views["term"].notna() & ~views["resumed"].fillna(False) & views["source"].isin(LOOKUP_SOURCES)
                  & (views["duration_s"] >= MIN_GLOSSARY_S)]
    return _place(views, "opened_at", visits)


def _marks(data: dict, visits: pd.DataFrame) -> pd.DataFrame:
    """One row per mark created: kind, route, sub-page, and whether it was ever resolved (only „Unklar“ marks can
    be)."""
    events = data["mark_events"]
    created = events[events["action"] == "create"][["user_id", "module", "mark_id", "kind", "route", "subpage",
                                                    "event_at"]]
    resolved = set(events.loc[events["action"] == "resolve", "mark_id"])
    return _place(created.assign(resolved=created["mark_id"].isin(resolved)), "event_at", visits)


def _questions(data: dict, visits: pd.DataFrame) -> pd.DataFrame:
    """One row per learning question a student answered: route and sub-page (where the first answer was given),
    attempts, wrong at some point, correct at last."""
    attempts = data["question_attempts"]
    attempts = attempts[attempts["kind"] == "learning"].sort_values("attempt_no")
    out = attempts.groupby(["user_id", "module", "unit_id", "question_id"], observed=True).agg(
        attempts=("attempt_no", "size"), first_at=("answered_at", "min"),
        ever_wrong=("is_correct", lambda s: bool((~s.astype(bool)).any())),
        last_correct=("is_correct", lambda s: bool(s.iloc[-1]))).reset_index()
    out["route"] = _unit_of_question(out["unit_id"])
    out["retried_to_correct"] = out["ever_wrong"] & out["last_correct"] & (out["attempts"] > 1)
    return _place(out, "first_at", visits)


def units(data: dict) -> pd.DataFrame:
    """One row per student, module and sub-page worked on: the time on it, the evidence per mode, whether it offers
    a question (`question_page`: any student answered one there), and the highest mode shown (C over A over P)."""
    keys = ["user_id", "module", "route", "subpage"]
    visits = _visits(data)
    time = visits.groupby(keys, observed=True)["seconds"].sum().rename("seconds")
    kind = visits.groupby(keys, observed=True)["kind"].first()

    marks, questions, lookups = _marks(data, visits), _questions(data, visits), _glossary_lookups(data, visits)
    evidence = [
        marks[marks["kind"] == "important"].groupby(keys).size().rename("important_marks"),
        lookups.groupby(keys, observed=True).size().rename("glossary_lookups"),
        questions.groupby(keys).size().rename("questions_answered"),
        questions.groupby(keys)["retried_to_correct"].sum().rename("retried_to_correct"),
        marks[marks["kind"] == "unclear"].groupby(keys).size().rename("unclear_marks"),
        marks[(marks["kind"] == "unclear") & marks["resolved"]].groupby(keys).size().rename("unclear_resolved"),
    ]
    out = pd.concat([time, kind, *evidence], axis=1)
    counts = [e.name for e in evidence]
    out[counts] = out[counts].fillna(0).astype(int)
    out["seconds"] = out["seconds"].fillna(0)
    out["kind"] = out["kind"].fillna(page_kind(pd.Series(out.index.get_level_values("route"), index=out.index)))
    out = out[out["kind"].isin(["learning", "simulation"])]

    out["sim_used"] = (out["kind"] == "simulation") & (out["seconds"] >= SIM_MIN_S)
    out["A"] = (out["important_marks"] > 0) | (out["glossary_lookups"] > 0) | out["sim_used"]
    out["C"] = (out["questions_answered"] > 0) | (out["retried_to_correct"] > 0) | (out["unclear_resolved"] > 0)
    any_evidence = out["A"] | out["C"] | (out["unclear_marks"] > 0)
    out = out[(out["seconds"] >= MIN_UNIT_S) | any_evidence].copy()
    with_question = set(questions.set_index(["module", "route", "subpage"]).index)
    page = pd.MultiIndex.from_arrays([out.index.get_level_values(k) for k in ("module", "route", "subpage")])
    out["question_page"] = page.isin(with_question)
    out["P"] = ~out["A"] & ~out["C"]
    out["highest"] = np.select([out["C"], out["A"]], ["C", "A"], "P")
    return out.reset_index()


def indicators(data: dict) -> pd.DataFrame:
    """Per student and module the counts behind the profile: units, minutes reading, and each behaviour."""
    u = units(data)
    learning = u[u["kind"] == "learning"]
    sims = u[u["kind"] == "simulation"]
    keys = ["user_id", "module"]
    return pd.concat([
        u.groupby(keys).size().rename("units"),
        (learning.groupby(keys)["seconds"].sum() / 60).rename("reading_min"),
        u.groupby(keys)[["important_marks", "glossary_lookups", "questions_answered", "retried_to_correct",
                         "unclear_marks", "unclear_resolved"]].sum(),
        (sims.groupby(keys)["seconds"].sum() / 60).rename("simulation_min"),
    ], axis=1).fillna({"simulation_min": 0, "reading_min": 0})


SCALE = (1, 6)                  # the scores' range, as the survey's ICAP items (only the range: not agreement)
LEVEL = {"P": 1, "A": 2, "C": 3}


def _to_scale(fraction: pd.Series) -> pd.Series:
    """0 … 1 onto SCALE: 0 → 1, 1 → 6."""
    low, high = SCALE
    return low + (high - low) * fraction


def profile(units: pd.DataFrame, min_units: int = 1) -> pd.DataFrame:
    """Per student and module, each on 1–6:
    P, A: the share of their sub-pages with that mode, 1 = none, 6 = all. P is the sub-pages with neither A nor C.
    C: the share of the sub-pages that gave the chance (a question, or constructive evidence otherwise) on which
        they took it. A and C can both hold on one sub-page.
    overall: each sub-page counted once by its highest mode (P = 1, A = 2, C = 3), averaged and put on 1–6: 1 = all
        passive, 3.5 = all active, 6 = all constructive.
    units / c_units: how many sub-pages the scores rest on (all, and those with the chance to be constructive)."""
    keys = [units["user_id"], units["module"]]
    possible = units["question_page"] | units["C"]
    level = units["highest"].map(LEVEL).groupby(keys).mean()
    out = pd.concat([
        units.groupby(keys).size().rename("units"),
        possible.groupby(keys).sum().rename("c_units"),
        _to_scale(units[["P", "A"]].groupby(keys).mean()),
        _to_scale(units["C"].where(possible).groupby(keys).mean()).rename("C"),
        _to_scale((level - 1) / 2).rename("overall"),
    ], axis=1)
    return out[out["units"] >= min_units][["units", "c_units", "P", "A", "C", "overall"]]


def prevalence(units: pd.DataFrame) -> pd.DataFrame:
    """Per module, in how many of the units worked on each behaviour occurs. A behaviour found in (nearly) every
    unit tells students apart no better than one found in none: it shows which signs carry the separation."""
    signs = {
        "important_marks": units["important_marks"] > 0, "glossary_lookups": units["glossary_lookups"] > 0,
        "sim_used": units["sim_used"], "questions_answered": units["questions_answered"] > 0,
        "retried_to_correct": units["retried_to_correct"] > 0, "unclear_resolved": units["unclear_resolved"] > 0,
        "A": units["A"], "C": units["C"], "P": units["P"], "question_page": units["question_page"],
    }
    table = pd.DataFrame(signs).groupby(units["module"]).mean().T
    table.loc["(units)"] = units.groupby("module").size()
    return table.rename_axis("share of units with")


COLORS = {"P": "#257de0", "A": "#f47230", "C": "#00b894", "overall": "#4d4d4d"}
INK, INK_SECONDARY, GRID = "#191919", "#666666", "#e6e6e6"
COLUMNS = [*MODES, "overall"]
LABELS = {**MODE_NAMES, "overall": "overall"}


def plot(profile: pd.DataFrame) -> plt.Figure:
    """One panel per module: per mode and for the overall score a box over the students, each student a point."""
    modules = sorted(profile.index.get_level_values("module").unique())
    fig, axes = plt.subplots(1, max(len(modules), 1), figsize=(4.2 * max(len(modules), 1), 4.6),
                             layout="constrained", squeeze=False)
    rng = np.random.default_rng(0)
    low, high = SCALE
    for ax, module in zip(axes[0], modules):
        part = profile.xs(module, level="module")
        for x, column in enumerate(COLUMNS):
            values = part[column].dropna().astype(float).to_numpy()
            if len(values):
                color = COLORS[column]
                ax.boxplot(values, positions=[x], widths=0.5, showfliers=False, patch_artist=True, zorder=2,
                           boxprops={"facecolor": color + "26", "edgecolor": color, "linewidth": 1.5},
                           medianprops={"color": INK, "linewidth": 2},
                           whiskerprops={"color": color, "linewidth": 1.5},
                           capprops={"color": color, "linewidth": 1.5})
                ax.scatter(x + rng.uniform(-0.15, 0.15, len(values)), values, s=30, color=color,
                           alpha=0.75, edgecolor="white", linewidth=1, zorder=3)
        ax.axvline(len(MODES) - 0.5, color=GRID, linewidth=1.5, zorder=1)     # the modes | the overall score
        ax.set_xticks(range(len(COLUMNS)), [LABELS[c] for c in COLUMNS])
        ax.set_xlim(-0.6, len(COLUMNS) - 0.4)
        ax.set_ylim(low - 0.04 * (high - low), high + 0.04 * (high - low))
        ax.set_yticks(range(low, high + 1))
        ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
        ax.tick_params(colors=INK_SECONDARY, length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(INK_SECONDARY)
        ax.set_title(f"{module}\n", loc="left", fontsize=12, fontweight="bold", color=INK)
        n, n_units = len(part), int(part["units"].sum())
        ax.text(0, 1.02, f"n = {n} student{'s' * (n != 1)}, {n_units} unit{'s' * (n_units != 1)}",
                transform=ax.transAxes, fontsize=8, color=INK_SECONDARY)
    fig.supylabel("score (1–6)", color=INK_SECONDARY, fontsize=10)
    fig.supxlabel("modes: 1 = in none of the student's units, 6 = in all · overall: 1 = all passive, "
                  "3.5 = all active, 6 = all constructive · points: one student each",
                  x=0.99, ha="right", fontsize=8, color=INK_SECONDARY)
    return fig
