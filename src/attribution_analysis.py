"""
Phase 6 - loop -> churn attribution.

Still does NOT read ground_truth.json / GROUND_TRUTH_LOOPS, and does NOT use
the `persona` column as a covariate (a real analyst wouldn't have it - it's
the hidden generative label).

## Why this isn't a simple "compare churn rate exposed vs unexposed"

An earlier version of this script used a STATIC pre-last-session snapshot of
loop-entry counts (from Phase 5) as the exposure variable. That produced
backwards results - e.g. loop1 exposure looked *protective* (Cox hazard ratio
0.89, p<0.001) - because of immortal time bias: a user who churns after their
very first session has, by definition, zero pre-last-session sessions and
therefore zero measured loop exposure, REGARDLESS of what actually happened
to them. Measured exposure was really a proxy for "survived long enough to
have multiple sessions" (corr(duration_days, n_sessions_prelast) = 0.67), not
an independent risk factor. This is exactly the bias the Phase 0 plan warned
about ("heavy users see more of everything").

Fix: treat loop exposure as TIME-VARYING - each loop turns on for a user on
the calendar day it first completes (using their full event history, which is
fine here: a time-varying model only credits "exposed" person-time strictly
after exposure occurs, so there's no outcome leakage the way a static
end-of-observation summary would have). This also matches how Phase 2's
generator actually works (a loop's hazard multiplier switches on from its
activation day forward), so it's the correct match to the true data-generating
process, not just a bias fix.

Three methods, applied to every loop in data/discovered_cycles.json (all 10
cycles Phase 5 ranked by traversal volume - this script recomputes exposure
directly from raw events, so it isn't limited to the top-5 subset Phase 5
happened to save per-user features for):
  1. Landmark-adjusted coarsened exact matching (CEM), landmark day L=14:
     cohort = users who survived to day 14; exposed = loop completed by day 14;
     matched on early activity (sessions in the first 14 days, a FIXED window
     that isn't contaminated by total survival time).
  2. Landmark-adjusted Kaplan-Meier + log-rank test, same cohort/exposure def,
     residual survival time from day 14.
  3. Cox proportional hazards with TIME-VARYING covariates (CoxTimeVaryingFitter)
     - the primary, most rigorous result, uses the full population and each
     loop's true exposure day.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from lifelines import CoxTimeVaryingFitter, KaplanMeierFitter
from lifelines.statistics import logrank_test

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LANDMARK_DAY = 14

print("Loading data...")
users = pd.read_parquet(DATA / "users.parquet")[["user_id", "install_date"]]
outcomes = pd.read_parquet(DATA / "outcomes.parquet")
events = pd.read_parquet(DATA / "events.parquet")
cycles = pd.read_json(DATA / "discovered_cycles.json")
top_cycles = {f"loop{i}": tuple(c) for i, c in enumerate(cycles["cycle"])}

print("Preparing event log (dedup + true chronological order)...")
events["row_seq"] = np.arange(len(events))
events = events.drop_duplicates(subset=["user_id", "session_id", "event_name", "event_timestamp"], keep="first")
events = events.sort_values(["user_id", "session_id", "row_seq"]).reset_index(drop=True)

users["install_date"] = pd.to_datetime(users["install_date"])
outcomes["observed_until"] = pd.to_datetime(outcomes["observed_until"])
base = outcomes.merge(users, on="user_id")
base["duration_days"] = (base["observed_until"] - base["install_date"]).dt.days.clip(lower=1)
base["event_observed"] = base["is_churned"].astype(bool)


def rotations(seq):
    return set(tuple(seq[i:] + seq[:i]) for i in range(len(seq)))


# =====================================================================
# 1. Exposure day per user per loop: first completion, using FULL event
#    history (all sessions). Progress resets at session boundaries, same
#    convention as Phase 2/5.
# =====================================================================
print("Computing first-exposure day per user per loop (this scans every session)...")
install_lookup = users.set_index("user_id")["install_date"]
exposure_days = {lid: {} for lid in top_cycles}

for (user_id, session_id), sdf in events.groupby(["user_id", "session_id"], sort=False):
    names = sdf["event_name"].tolist()
    tss = sdf["event_timestamp"].tolist()
    install_date = install_lookup[user_id]
    for lid, cycle in top_cycles.items():
        if user_id in exposure_days[lid]:
            continue  # already have this user's first exposure from an earlier session
        targets = rotations(cycle)
        cyc_len = len(cycle)
        if len(names) < cyc_len:
            continue
        for i in range(len(names) - cyc_len + 1):
            if tuple(names[i:i + cyc_len]) in targets:
                day = (tss[i + cyc_len - 1] - install_date).days
                exposure_days[lid][user_id] = max(day, 0)
                break

for lid in top_cycles:
    base[f"{lid}_exposure_day"] = base["user_id"].map(exposure_days[lid])
    n = base[f"{lid}_exposure_day"].notna().sum()
    print(f"  {lid}: {n} users ever exposed (first completion, full history)")

# =====================================================================
# 2. Early-activity control: sessions in the first LANDMARK_DAY days of
#    tenure. Fixed window -> not contaminated by total survival time the
#    way "all pre-last-session sessions" was.
# =====================================================================
print(f"\nComputing early-activity control (sessions in first {LANDMARK_DAY} days)...")
events_with_install = events.merge(install_lookup.rename("install_date"), on="user_id")
events_with_install["tenure_day"] = (events_with_install["event_timestamp"] - events_with_install["install_date"]).dt.days
early = events_with_install[events_with_install["tenure_day"] < LANDMARK_DAY]
early_activity = early.groupby("user_id")["session_id"].nunique().rename("early_sessions")
base = base.merge(early_activity, on="user_id", how="left")
base["early_sessions"] = base["early_sessions"].fillna(0).astype(int)

# =====================================================================
# 3. Landmark-adjusted CEM (day 14)
# =====================================================================
print("\n" + "=" * 70)
print(f"3. LANDMARK-ADJUSTED COARSENED EXACT MATCHING (landmark day = {LANDMARK_DAY})")
print("=" * 70)
cohort = base[base["duration_days"] >= LANDMARK_DAY].copy()
print(f"Cohort (survived to day {LANDMARK_DAY}): {len(cohort)} / {len(base)} users "
      f"({len(base) - len(cohort)} churned before the landmark and are excluded from this method).")
cohort["activity_bucket"] = pd.qcut(cohort["early_sessions"], q=4, duplicates="drop")

cem_rows = []
for lid in top_cycles:
    exposed_by_landmark = (cohort[f"{lid}_exposure_day"].notna()) & (cohort[f"{lid}_exposure_day"] <= LANDMARK_DAY)
    cohort["_exposed"] = exposed_by_landmark.astype(int)
    weighted_diff, total_weight = 0.0, 0.0
    for bucket, cell in cohort.groupby("activity_bucket", observed=True):
        exp = cell[cell["_exposed"] == 1]
        unexp = cell[cell["_exposed"] == 0]
        if len(exp) < 5 or len(unexp) < 5:
            continue
        diff = exp["event_observed"].mean() - unexp["event_observed"].mean()
        weighted_diff += len(exp) * diff
        total_weight += len(exp)
    att = weighted_diff / total_weight if total_weight > 0 else float("nan")
    cem_rows.append({"loop": lid, "n_exposed_by_landmark": int(exposed_by_landmark.sum()),
                      "matched_weight": int(total_weight),
                      "att_churn_pct_pts": round(100 * att, 2) if total_weight > 0 else None})
cem_df = pd.DataFrame(cem_rows)
print(cem_df.to_string(index=False))
print("\natt_churn_pct_pts = (churn rate among users exposed by day 14) - (churn rate among those not),")
print("matched on early-activity quartile, weighted by exposed count per cell. Positive = more churn.")

# =====================================================================
# 4. Landmark-adjusted Kaplan-Meier + log-rank
# =====================================================================
print("\n" + "=" * 70)
print(f"4. LANDMARK-ADJUSTED KAPLAN-MEIER (residual survival from day {LANDMARK_DAY})")
print("=" * 70)
cohort["residual_days"] = cohort["duration_days"] - LANDMARK_DAY
km_rows = []
for lid in top_cycles:
    exposed_mask = (cohort[f"{lid}_exposure_day"].notna()) & (cohort[f"{lid}_exposure_day"] <= LANDMARK_DAY)
    exp = cohort[exposed_mask]
    unexp = cohort[~exposed_mask]
    if len(exp) < 5:
        km_rows.append({"loop": lid, "n_exposed": len(exp), "median_residual_exposed": None,
                         "median_residual_unexposed": None, "logrank_p": None})
        continue
    kmf_e = KaplanMeierFitter().fit(exp["residual_days"], exp["event_observed"])
    kmf_u = KaplanMeierFitter().fit(unexp["residual_days"], unexp["event_observed"])
    result = logrank_test(exp["residual_days"], unexp["residual_days"], exp["event_observed"], unexp["event_observed"])
    km_rows.append({"loop": lid, "n_exposed": len(exp),
                     "median_residual_exposed": kmf_e.median_survival_time_,
                     "median_residual_unexposed": kmf_u.median_survival_time_,
                     "logrank_p": round(result.p_value, 5)})
km_df = pd.DataFrame(km_rows)
print(km_df.to_string(index=False))

# =====================================================================
# 5. Cox with TIME-VARYING loop-exposure covariates (primary result)
# =====================================================================
print("\n" + "=" * 70)
print("5. COX PROPORTIONAL HAZARDS, TIME-VARYING EXPOSURE (primary result)")
print("=" * 70)
print("Building person-period episodes (this is the correct way to model exposure that starts")
print("partway through follow-up, avoiding the immortal-time bias from Section 0 above)...")

episode_rows = []
loop_ids = list(top_cycles.keys())
for row in base.itertuples(index=False):
    uid = row.user_id
    duration = row.duration_days
    exposure_times = sorted(
        (getattr(row, f"{lid}_exposure_day"), lid) for lid in loop_ids
        if not pd.isna(getattr(row, f"{lid}_exposure_day")) and getattr(row, f"{lid}_exposure_day") < duration
    )
    cut_points = sorted(set([0] + [t for t, _ in exposure_times] + [duration]))
    exposed_set = set()
    for start, stop in zip(cut_points[:-1], cut_points[1:]):
        if start == stop:
            continue
        for t, lid in exposure_times:
            if t <= start:
                exposed_set.add(lid)
        episode = {"user_id": uid, "start": start, "stop": stop,
                   "event_observed": row.event_observed if stop == duration else False,
                   "early_sessions": row.early_sessions}
        for lid in loop_ids:
            episode[f"{lid}_exposed"] = int(lid in exposed_set)
        episode_rows.append(episode)

episodes = pd.DataFrame(episode_rows)
episodes = episodes[episodes["start"] < episodes["stop"]]
print(f"Built {len(episodes)} person-period episodes for {episodes['user_id'].nunique()} users.")

ctv_cols = ["user_id", "start", "stop", "event_observed", "early_sessions"] + [f"{lid}_exposed" for lid in loop_ids]
ctv_df = episodes[ctv_cols].copy()
ctv_df["log_early_sessions"] = np.log1p(ctv_df["early_sessions"])
ctv_df = ctv_df.drop(columns=["early_sessions"])

ctv = CoxTimeVaryingFitter()
ctv.fit(ctv_df, id_col="user_id", event_col="event_observed", start_col="start", stop_col="stop")
summary = ctv.summary[["coef", "exp(coef)", "exp(coef) lower 95%", "exp(coef) upper 95%", "p"]]
summary = summary.rename(columns={"exp(coef)": "hazard_ratio", "exp(coef) lower 95%": "hr_lower_95",
                                   "exp(coef) upper 95%": "hr_upper_95"})
print(summary.round(4).to_string())
print("\nhazard_ratio > 1 = higher instantaneous churn risk WHILE exposed to that loop, controlling for")
print("early activity level and every other loop's exposure status. This is the headline result.")

print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)
sig = summary[summary["p"] < 0.05]
print(f"""
Loops with p < 0.05 in the time-varying Cox model:
{sig[['hazard_ratio','p']].to_string() if len(sig) else '  none'}

Cross-check against the landmark CEM/KM results above (Sections 3-4) - independent methods agreeing on
direction and significance is a much stronger attribution claim than any single method. Loop identity
(loop0..loop{len(top_cycles)-1}) maps to the actual event sequences in data/discovered_cycles.json. Phase 7
will open data/ground_truth.json for the first time and check how well these recovered hazard ratios match
what was actually planted.
""")

# =====================================================================
# Export results for Phase 7 (so it doesn't need to re-run this whole
# analysis just to compare against ground truth)
# =====================================================================
cox_export = summary.reset_index().rename(columns={"index": "covariate"})
cox_export.to_json(DATA / "phase6_cox_results.json", orient="records", indent=2)
cem_df.to_json(DATA / "phase6_cem_results.json", orient="records", indent=2)
km_df.to_json(DATA / "phase6_km_results.json", orient="records", indent=2)
print(f"Saved Cox/CEM/KM results to {DATA / 'phase6_cox_results.json'} (+ cem/km) for Phase 7.")
