"""
Diagnostic (not a Phase deliverable): replays the online loop-matcher logic
against the actually-generated events to count, per loop, how many users ever
reach the activation threshold. Used to sanity-check that planted loops are
graph-reachable and actually fire at a non-trivial rate.
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "schema"))
sys.path.append(str(ROOT / "src"))
from event_taxonomy import GROUND_TRUTH_LOOPS  # noqa: E402
from generate_data import LOOP_COMPLETIONS_TO_ACTIVATE  # noqa: E402

events = pd.read_parquet(ROOT / "data" / "events.parquet")
events = events.sort_values(["user_id", "session_id", "event_timestamp"])

activated_counts = {lid: 0 for lid in GROUND_TRUTH_LOOPS}
completions_total = {lid: 0 for lid in GROUND_TRUTH_LOOPS}

for user_id, udf in events.groupby("user_id", sort=False):
    progress = {lid: 0 for lid in GROUND_TRUTH_LOOPS}
    completions = {lid: 0 for lid in GROUND_TRUTH_LOOPS}
    for session_id, sdf in udf.groupby("session_id", sort=False):
        for lid in GROUND_TRUTH_LOOPS:
            progress[lid] = 0
        for ev in sdf["event_name"]:
            for lid, spec in GROUND_TRUTH_LOOPS.items():
                seq = spec["sequence"]
                expected = seq[progress[lid]]
                if ev == expected:
                    progress[lid] += 1
                    if progress[lid] == len(seq):
                        completions[lid] += 1
                        progress[lid] = 0
                else:
                    progress[lid] = 1 if ev == seq[0] else 0
    for lid in GROUND_TRUTH_LOOPS:
        completions_total[lid] += completions[lid]
        if completions[lid] >= LOOP_COMPLETIONS_TO_ACTIVATE:
            activated_counts[lid] += 1

print(f"{'loop_id':25s} {'total_completions':>18s} {'users_activated':>16s}")
for lid in GROUND_TRUTH_LOOPS:
    print(f"{lid:25s} {completions_total[lid]:18d} {activated_counts[lid]:16d}")
