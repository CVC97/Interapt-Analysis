"""Lernmodul vs. Praktikumsbuch, one score per person and scale: Rehfeldt, ICAP, CogLoad, KIM.

Written in cells (# %%): in VS Code each runs on its own (Run Cell), and they move into analysis.ipynb as they are.
Run as a whole, python analysis.py prints the tables and shows the figure.

Each person answered the items of one side only, the one named in `Lernmodul` (LM or S, the Praktikumsbuch). Their
score on a scale is the mean of the scale's items they answered, reversed items turned round first; with fewer than
half of the items answered there is no score. The scales have different ranges (1–6, 0–10, 0–4), so each has a
figure of its own.
"""

# %% Setup
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from load import load_survey

survey = load_survey("t1")
responses, codebook = survey["responses"], survey["codebook"]

SUBMITTED_ONLY = True       # as the dashboard: responses not submitted are left out
VERSUCH = None              # None: all; or "Pohl" / "KrslP"
MIN_SHARE = 0.5             # a score needs at least this share of the scale's items answered

GROUPS = {"LM": "Lernmodul", "S": "Praktikumsbuch"}     # the answers to `Lernmodul`, in the figures' order


# %% The scales
# Per scale the questions (LimeSurvey's codes) on each side, and the items to reverse, by subquestion code: the
# same on both sides. Turning round maps x to low + high - x, from the answer labels in the codebook.
SCALES = {
    # Lernertrag (4 items) and Unterstützung durch das Material (10 items), together; all worded positively.
    "Rehfeldt": {"LM": ["RehfeldtExp", "RehfeldtSkript"], "S": ["PBRefehldtExp", "PBRehfeldtSkript"],
                 "reversed": []},
    # Higher = more engaged. SQ001 (worked through without notes: passive) is reversed. The two interactive items
    # (ICAPInteraktiv…) are left out: they were shown only to those who worked with others.
    "ICAP": {"LM": ["ICAPBasisLM"], "S": ["ICAPBasisPB"], "reversed": ["SQ001"]},
    # Higher = more load. SQ001–003 intrinsic, SQ004–006 extraneous load (both read as load), SQ007–010 germane
    # (understanding improved): reversed.
    "CogLoad": {"LM": ["CogLoadLM"], "S": ["CogLoadPB"], "reversed": ["SQ007", "SQ008", "SQ009", "SQ010"]},
    # Intrinsic motivation. KIM10–12 (pressure, tension) are reversed.
    "KIM": {"LM": ["KIM"], "S": ["PBKIM"], "reversed": ["KIM10", "KIM11", "KIM12"]},
}


def scale_items(scale: str, side: str, codebook: pd.DataFrame) -> pd.DataFrame:
    """The scale's items on one side: column, subquestion, reversed, low and high end of the answers."""
    spec = SCALES[scale]
    items = codebook[codebook["question"].isin(spec[side])].copy()
    items["reversed"] = items["subquestion"].isin(spec["reversed"])
    items["low"] = items["labels"].map(min)
    items["high"] = items["labels"].map(max)
    missing = set(spec["reversed"]) - set(items["subquestion"])
    if missing or items.empty:
        raise KeyError(f"{scale}, {side}: {', '.join(sorted(missing)) or 'no items'} not in the survey")
    return items[["column", "question", "subquestion", "reversed", "low", "high"]].reset_index(drop=True)


def item_values(scale: str, side: str, responses: pd.DataFrame, codebook: pd.DataFrame) -> pd.DataFrame:
    """One row per response, one column per item, reversed items turned round."""
    items = scale_items(scale, side, codebook)
    values = responses[items["column"]].astype("Float64")
    for _, item in items[items["reversed"]].iterrows():
        values[item["column"]] = item["low"] + item["high"] - values[item["column"]]
    return values


def scores(responses: pd.DataFrame, codebook: pd.DataFrame) -> pd.DataFrame:
    """One row per response and scale: id, group, scale, score, items answered, items in the scale."""
    rows = []
    for scale in SCALES:
        for side, group in GROUPS.items():
            chosen = responses[responses["Lernmodul"] == side]
            values = item_values(scale, side, chosen, codebook)
            answered = values.notna().sum(axis=1)
            rows.append(pd.DataFrame({
                "id": chosen["id"], "group": group, "scale": scale,
                "score": values.mean(axis=1, skipna=True).where(answered >= MIN_SHARE * values.shape[1]),
                "answered": answered, "items": values.shape[1],
            }))
    out = pd.concat(rows, ignore_index=True)
    out["group"] = pd.Categorical(out["group"], list(GROUPS.values()))
    out["scale"] = pd.Categorical(out["scale"], list(SCALES))
    return out


# %% Selection and scores
chosen = responses
if SUBMITTED_ONLY:
    chosen = chosen[chosen["complete"].fillna(False)]
if VERSUCH:
    chosen = chosen[chosen["Versuch"] == VERSUCH]

result = scores(chosen, codebook)
scored = result.dropna(subset=["score"])
print(f"{len(chosen)} responses; scores per scale and group "
      f"(too few items answered: {int(result['score'].isna().sum())} left out):")
print(scored.pivot_table(index="scale", columns="group", values="score", aggfunc="size", observed=False))


# %% Do the items fit together? Cronbach's alpha and corrected item-total correlations
# A clearly negative item-total correlation is the sign of an item reversed wrongly (or not reversed). Both sides
# are pooled here: the items are the same.

def cronbach_alpha(values: pd.DataFrame) -> float:
    """Over the responses that answered every item; NaN with fewer than 3 of them."""
    complete = values.dropna().astype(float)
    k = complete.shape[1]
    if len(complete) < 3 or k < 2:
        return np.nan
    return k / (k - 1) * (1 - complete.var(ddof=1).sum() / complete.sum(axis=1).var(ddof=1))


def item_check(scale: str, responses: pd.DataFrame, codebook: pd.DataFrame) -> tuple[float, pd.DataFrame]:
    """Alpha of the scale and, per item, its correlation with the mean of the other items (both sides pooled)."""
    sides = []
    for side in GROUPS:
        values = item_values(scale, side, responses[responses["Lernmodul"] == side], codebook)
        items = scale_items(scale, side, codebook)
        sides.append(values.set_axis(items["subquestion"].to_list(), axis=1))
    pooled = pd.concat(sides).astype(float)
    reversed_ = set(SCALES[scale]["reversed"])
    table = pd.DataFrame({
        "reversed": [item in reversed_ for item in pooled],
        "n": pooled.notna().sum().to_list(),
        "item-total r": [pooled[item].corr(pooled.drop(columns=item).mean(axis=1)) for item in pooled],
    }, index=pooled.columns)
    return cronbach_alpha(pooled), table


for scale in SCALES:
    alpha, table = item_check(scale, chosen, codebook)
    print(f"\n{scale}: alpha = {alpha:.2f}")
    print(table.round(2).to_string())


# %% Per group: n, mean, SD, median, 95 % confidence interval of the mean

def describe(values: pd.Series) -> dict:
    values = values.dropna().astype(float)
    n = len(values)
    half = stats.t.ppf(0.975, n - 1) * values.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
    return {"n": n, "mean": values.mean(), "SD": values.std(ddof=1), "median": values.median(),
            "CI low": values.mean() - half, "CI high": values.mean() + half}


summary = pd.DataFrame([
    {"scale": scale, "group": group, **describe(part["score"])}
    for (scale, group), part in result.groupby(["scale", "group"], observed=False)
]).set_index(["scale", "group"])
print(summary.round(2).to_string())


# %% Lernmodul vs. Praktikumsbuch: Welch's t-test, Mann-Whitney U, Hedges' g
# Welch's test doesn't assume equal variances (the groups differ in size a lot). Mann-Whitney doesn't assume
# normal scores. g > 0: the Lernmodul scores higher. Four scales mean four tests: one of them comes out below
# p = .05 by chance with a probability of about 19 %, even without any difference.

def compare(lm: pd.Series, pb: pd.Series) -> dict:
    lm, pb = lm.dropna().astype(float), pb.dropna().astype(float)
    n1, n2 = len(lm), len(pb)
    out = {"n LM": n1, "n PB": n2, "difference": lm.mean() - pb.mean() if n1 and n2 else np.nan,
           "t": np.nan, "p (Welch)": np.nan, "p (Mann-Whitney)": np.nan, "Hedges' g": np.nan}
    if n1 >= 2 and n2 >= 2:
        welch = stats.ttest_ind(lm, pb, equal_var=False)
        out["t"], out["p (Welch)"] = welch.statistic, welch.pvalue
        pooled_sd = np.sqrt(((n1 - 1) * lm.var(ddof=1) + (n2 - 1) * pb.var(ddof=1)) / (n1 + n2 - 2))
        if pooled_sd > 0:
            out["Hedges' g"] = (lm.mean() - pb.mean()) / pooled_sd * (1 - 3 / (4 * (n1 + n2) - 9))
    if n1 >= 1 and n2 >= 1:
        out["p (Mann-Whitney)"] = stats.mannwhitneyu(lm, pb, alternative="two-sided").pvalue
    return out


comparison = pd.DataFrame([
    {"scale": scale, **compare(part.loc[part["group"] == GROUPS["LM"], "score"],
                               part.loc[part["group"] == GROUPS["S"], "score"])}
    for scale, part in result.groupby("scale", observed=False)
]).set_index("scale")
print(comparison.round(3).to_string())


# %% The figure: one panel per scale, each person a point, mean ± SD beside them
COLORS = {"Lernmodul": "#257de0", "Praktikumsbuch": "#f47230"}
INK, INK_SECONDARY, GRID = "#191919", "#666666", "#e6e6e6"


def plot(result: pd.DataFrame, codebook: pd.DataFrame, summary: pd.DataFrame, comparison: pd.DataFrame):
    groups = list(GROUPS.values())
    fig, axes = plt.subplots(1, len(SCALES), figsize=(3.2 * len(SCALES), 4.6), layout="constrained")
    rng = np.random.default_rng(0)      # the same jitter every time
    for ax, scale in zip(np.atleast_1d(axes), SCALES):
        items = scale_items(scale, "LM", codebook)
        low, high = items["low"].min(), items["high"].max()
        for x, group in enumerate(groups):
            values = result.loc[(result["scale"] == scale) & (result["group"] == group), "score"].dropna()
            jitter = rng.uniform(-0.12, 0.12, len(values))
            ax.scatter(x - 0.08 + jitter, values, s=36, color=COLORS[group], alpha=0.7,
                       edgecolor="white", linewidth=1, zorder=3)
            row = summary.loc[(scale, group)]
            if row["n"]:
                ax.errorbar(x + 0.28, row["mean"], yerr=row["SD"] if row["n"] > 1 else None, fmt="o",
                            color=INK, markersize=6, capsize=4, linewidth=1.5, zorder=4)
        ax.set_xticks(range(len(groups)),
                      [f"{g}\nn = {int(summary.loc[(scale, g), 'n'])}" for g in groups], color=INK)
        ax.set_xlim(-0.55, len(groups) - 0.45)
        ax.set_ylim(low - 0.04 * (high - low), high + 0.04 * (high - low))
        ax.set_yticks(range(int(low), int(high) + 1, 2 if high - low > 6 else 1))
        ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
        ax.tick_params(colors=INK_SECONDARY, length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(INK_SECONDARY)
        g, p = comparison.loc[scale, "Hedges' g"], comparison.loc[scale, "p (Welch)"]
        detail = f"g = {g:.2f}, p = {p:.3f} (Welch)" if pd.notna(p) else "too few for a test"
        n_items, n_reversed = len(items), int(items["reversed"].sum())
        ax.set_title(f"{scale}\n", loc="left", fontsize=12, fontweight="bold", color=INK)
        ax.text(0, 1.02, f"{n_items} items" + (f", {n_reversed} reversed" if n_reversed else "")
                + f"; {detail}", transform=ax.transAxes, fontsize=8, color=INK_SECONDARY)
    fig.supylabel("score (mean of the items)", color=INK_SECONDARY, fontsize=10)
    fig.supxlabel("points: one person each · black: mean ± SD", x=0.99, ha="right", fontsize=8,
                  color=INK_SECONDARY)
    return fig


fig = plot(result, codebook, summary, comparison)
plt.show()
