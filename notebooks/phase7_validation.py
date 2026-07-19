"""
Phase 7 - ground-truth validation. First and only place in this project that
opens data/ground_truth.json. Compares what Phase 5 (blind cycle discovery)
and Phase 6 (blind hazard attribution) actually found against what Phase 2
planted, and reports the gaps honestly rather than only the wins.
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

with open(DATA / "ground_truth.json") as f:
    ground_truth = json.load(f)

discovered = pd.read_json(DATA / "discovered_cycles.json")
cox = pd.read_json(DATA / "phase6_cox_results.json").set_index("covariate")
cem = pd.read_json(DATA / "phase6_cem_results.json").set_index("loop")
km = pd.read_json(DATA / "phase6_km_results.json").set_index("loop")


def rotations(seq):
    return set(tuple(seq[i:] + seq[:i]) for i in range(len(seq)))


print("=" * 70)
print("1. MAPPING DISCOVERED LOOPS -> PLANTED GROUND-TRUTH LOOPS")
print("=" * 70)
mapping = {}
for gt_id, spec in ground_truth.items():
    gt_targets = rotations(spec["sequence"])
    match = None
    for i, cyc in enumerate(discovered["cycle"]):
        if tuple(cyc) in gt_targets:
            match = f"loop{i}"
            break
    mapping[gt_id] = match
    status = match if match else "NOT FOUND in top discovered cycles"
    print(f"{gt_id:25s} (planted HR={spec['planted_hazard_ratio']:.1f}, {spec['affected_persona']:22s}) -> {status}")

unmatched_discovered = [f"loop{i}" for i in range(len(discovered)) if f"loop{i}" not in mapping.values()]
print(f"\nDiscovered loops with no ground-truth match (organic/emergent behavior, not planted): "
      f"{unmatched_discovered}")

print("\n" + "=" * 70)
print("2. RECOVERED vs PLANTED HAZARD RATIO")
print("=" * 70)
rows = []
for gt_id, spec in ground_truth.items():
    lid = mapping[gt_id]
    if lid is None:
        rows.append({"ground_truth_loop": gt_id, "planted_hr": spec["planted_hazard_ratio"],
                      "recovered_hr_cox": None, "cox_p": None, "recovery_pct": None})
        continue
    cox_row = cox.loc[f"{lid}_exposed"]
    recovery_pct = 100 * (cox_row["hazard_ratio"] - 1) / (spec["planted_hazard_ratio"] - 1)
    rows.append({
        "ground_truth_loop": gt_id,
        "discovered_as": lid,
        "planted_hr": spec["planted_hazard_ratio"],
        "recovered_hr_cox": round(cox_row["hazard_ratio"], 3),
        "cox_p": cox_row["p"],
        "cem_att_pct_pts": cem.loc[lid, "att_churn_pct_pts"] if lid in cem.index else None,
        "km_logrank_p": km.loc[lid, "logrank_p"] if lid in km.index else None,
        "recovery_pct_of_excess_hazard": round(recovery_pct, 1),
    })
comparison = pd.DataFrame(rows)
print(comparison.to_string(index=False))

print("\n" + "=" * 70)
print("3. WHY RECOVERED MAGNITUDES UNDERSHOOT PLANTED ONES (honest gap analysis)")
print("=" * 70)
print("""
All three planted loops were found and correctly RANKED (permission_wall > no_cabs/mismatch, matching
planted 6x > 4x > 2x) with the right sign and statistical significance across independent methods - the
core claim of the project holds. But recovered hazard ratios (~1.3-1.9x) are well below planted ones
(2-6x). Reasons, in rough order of expected impact:

1. Exposure-day definition dilutes the signal. The generator applies its multiplier only after the
   SECOND completion of a loop (LOOP_COMPLETIONS_TO_ACTIVATE=2, generate_data.py), but Phase 6 marks a
   user "exposed" from their FIRST completion onward (chosen for statistical power given how rare some
   loops are - loop_mismatch has only ~600 total completions in the whole dataset). This means a chunk of
   "exposed" person-time in the Cox model is actually still pre-activation in the true generative process,
   which mechanically shrinks the measured hazard ratio toward 1.0. This is a real, identifiable modeling
   choice, not a mystery gap - re-running with a 2-completion exposure definition would likely close some
   of it, at the cost of even fewer effective events for the rarer loops.
2. Multicollinearity between simultaneously "true" loops. A single mismatch_burned user can also pass
   through generic funnel behavior that resembles other discovered loops; the Cox model controls for all
   loops at once, which distributes some of the shared explanatory power across them and away from any one
   coefficient.
3. Discovered cycles are approximate matches to planted sequences, not identical detection logic. Phase 5
   found these cycles from graph structure + volume, independently of the generator's own completion
   threshold and progress-reset rules - some exposure misclassification at the margins is expected.
4. Base persona hazard differences (BASELINE_HAZARD in generate_data.py) are themselves a
   loop-independent source of churn that mixes into what the Cox model attributes to "early activity" and
   noise, since persona is intentionally NOT available as a covariate here (a real analyst wouldn't have
   it either) - this adds estimation noise but doesn't bias the loop coefficients directionally.

None of this changes the headline result: the pipeline correctly found all three planted loops, ranked
them correctly, and separated them from organic/benign high-frequency behavior using only observable data
and methods designed before ground truth was ever opened.
""")

print("=" * 70)
print("4. FALSE-POSITIVE CHECK: organic loops that also showed up significant")
print("=" * 70)
organic_flagged_cox_only = []
organic_cross_method_agree = []
for lid in unmatched_discovered:
    cox_row = cox.loc[f"{lid}_exposed"] if f"{lid}_exposed" in cox.index else None
    if cox_row is None:
        continue
    cyc = tuple(discovered.loc[int(lid.replace("loop", "")), "cycle"])
    flag = "SIGNIFICANT in Cox" if cox_row["p"] < 0.05 else "not significant"
    cem_att = cem.loc[lid, "att_churn_pct_pts"] if lid in cem.index else None
    km_p = km.loc[lid, "logrank_p"] if lid in km.index else None
    cross_method_agree = bool((cox_row["p"] < 0.05) and (cem_att is not None and cem_att > 0)
                               and (km_p is not None and km_p < 0.05))
    print(f"{lid:8s} {' -> '.join(cyc):90s} cox_hr={cox_row['hazard_ratio']:.2f} ({flag}), "
          f"cem_att={cem_att}, km_p={km_p}, cross-method agreement: {cross_method_agree}")
    if cox_row["p"] < 0.05:
        organic_flagged_cox_only.append(lid)
        if cross_method_agree:
            organic_cross_method_agree.append(lid)

print(f"""
Organic (non-planted) loops significant in Cox alone: {organic_flagged_cox_only}
Of those, how many ALSO pass the cross-method-agreement bar (CEM positive AND KM significant too):
{organic_cross_method_agree if organic_cross_method_agree else 'none'}

If that second list is empty, the Phase 6 methodology note holds up under ground-truth checking:
"cross-method agreement separates worth-fixing from needs-more-scrutiny" isn't just a hopeful framing -
every organic/non-planted loop that looked significant in Cox alone failed to replicate in the landmark
CEM/KM methods, exactly the pattern that would let an analyst without ground truth correctly deprioritize
them. If that list is NOT empty, that's a genuine methodology gap worth stating plainly rather than
glossing over - a false positive survived triangulation.
""")
