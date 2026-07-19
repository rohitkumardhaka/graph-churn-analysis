"""
Phase 5 - graph construction & analysis.

Deliberately does NOT import event_taxonomy.GROUND_TRUTH_LOOPS or read
ground_truth.json - cycle discovery here is unsupervised, from the graph
structure and traversal volume alone. Ground truth is only opened in Phase 7
to check what this phase found against what was planted.

Produces:
  - aggregate weighted transition graph (all events, descriptive)
  - SCC decomposition
  - reverse-PageRank seeded at a synthetic CHURN sink (which states feed churn)
  - betweenness centrality
  - bounded simple-cycle enumeration, ranked by actual traversal volume
  - per-user loop-exposure features for the top discovered cycles, built ONLY
    from each user's sessions strictly before their last session (avoids
    leaking the uninstall outcome into features Phase 6 will model with)

Outputs under ../data/: discovered_cycles.json, user_loop_features.parquet
"""

import json
import sys
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "schema"))
DATA = ROOT / "data"

MAX_CYCLE_LEN = 6
SHORTLIST_SIZE = 30
TOP_N_CYCLES = 10
TOP_N_FEATURES = 5  # how many top cycles get per-user features built

print("Loading data...")
events = pd.read_parquet(DATA / "events.parquet")
outcomes = pd.read_parquet(DATA / "outcomes.parquet")

# IMPORTANT: sequence events by their original parquet row order (row_seq),
# not by event_timestamp. Phase 2's dirty-data layer deliberately jitters a
# sample of timestamps backward (Phase 3 detected ~11k such violations), so
# sorting by event_timestamp scrambles true within-session order and
# manufactures transitions that never happened (e.g. an early build of this
# script produced a "deeplink_clicked -> app_open" cycle with 22k traversals,
# even though no persona matrix has that edge - purely a jitter artifact).
# Row order is preserved end-to-end from generation (generate_data.py writes
# events sorted by their clean, pre-jitter timestamp, then only ever appends
# or mutates values in place), so it's a reliable chronological proxy - the
# same trick Phase 3's ordering-violation check relied on.
events["row_seq"] = np.arange(len(events))

# Drop exact-duplicate dirty-data rows before building transition sequences.
# Phase 2's dirty-data layer appends duplicates (same user/session/event/
# timestamp, fresh event_id) at the END of the file. Sorting by row_seq (the
# fix above) places each duplicate at the END of its session group rather
# than its true position, which manufactures edges like
# "app_background -> app_open" (503 occurrences) that never happened -
# app_background is a real session-terminal state (transitions only to
# SESSION_END in every persona matrix). Phase 3 already recommended deduping
# on (user_id, session_id, event_name, event_timestamp) before downstream
# analysis; this is where that actually needs to happen.
before = len(events)
events = events.drop_duplicates(subset=["user_id", "session_id", "event_name", "event_timestamp"], keep="first")
print(f"Deduped {before - len(events)} exact-duplicate rows before graph construction "
      f"({before} -> {len(events)}).")

events = events.sort_values(["user_id", "session_id", "row_seq"]).reset_index(drop=True)

# =====================================================================
# 1. Aggregate weighted transition graph (descriptive, uses ALL events)
# =====================================================================
print("Building aggregate transition graph...")
events["next_event"] = events.groupby("session_id")["event_name"].shift(-1)
edge_counts = (
    events.dropna(subset=["next_event"])
    .groupby(["event_name", "next_event"])
    .size()
    .reset_index(name="count")
)

# A residual sliver of dirty-data noise survives the dedup above: a small
# fraction of duplicate rows also happened to get independently
# timestamp-jittered (jitter is sampled from the post-duplication pool), so
# their timestamp no longer matches their original and drop_duplicates can't
# catch the pair. This shows up as edges with count <= 12 that no persona
# transition matrix produces (e.g. self-loops, or edges out of app_background,
# which is a terminal state in every persona). Real spine edges start at 122+
# and climb into the tens of thousands, so a support threshold well inside
# that 1000x gap cleanly separates signal from this leftover noise without
# risking any of the three planted loops' edges (all >= ~2900).
MIN_EDGE_WEIGHT = 50
noise_edges = edge_counts[edge_counts["count"] < MIN_EDGE_WEIGHT]
print(f"Dropping {len(noise_edges)} noise edges with weight < {MIN_EDGE_WEIGHT} "
      f"(total {noise_edges['count'].sum()} transitions, residual dirty-data artifacts).")
edge_counts = edge_counts[edge_counts["count"] >= MIN_EDGE_WEIGHT]

G = nx.DiGraph()
for _, row in edge_counts.iterrows():
    G.add_edge(row["event_name"], row["next_event"], weight=int(row["count"]))

print(f"Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges, "
      f"{edge_counts['count'].sum()} total transitions")

# =====================================================================
# 2. Strongly connected components
# =====================================================================
print("\n" + "=" * 70)
print("2. STRONGLY CONNECTED COMPONENTS (size > 1 = cyclic region)")
print("=" * 70)
sccs = [c for c in nx.strongly_connected_components(G) if len(c) > 1]
for i, scc in enumerate(sorted(sccs, key=len, reverse=True)):
    internal_weight = sum(
        d["weight"] for u, v, d in G.edges(data=True) if u in scc and v in scc
    )
    print(f"SCC {i+1} ({len(scc)} nodes, {internal_weight} internal transitions): {sorted(scc)}")
if not sccs:
    print("No multi-node SCCs found.")

# =====================================================================
# 3. Reverse PageRank seeded at a synthetic CHURN sink
# =====================================================================
print("\n" + "=" * 70)
print("3. REVERSE PAGERANK (which states feed churn)")
print("=" * 70)
churned = outcomes[outcomes["is_churned"]]
churned_last_events = (
    events[events["user_id"].isin(churned["user_id"])]
    .sort_values(["user_id", "row_seq"])
    .groupby("user_id")
    .tail(1)
)
G_aug = G.copy()
for ev in churned_last_events["event_name"]:
    if G_aug.has_edge(ev, "CHURN"):
        G_aug[ev]["CHURN"]["weight"] += 1
    else:
        G_aug.add_edge(ev, "CHURN", weight=1)

G_rev = G_aug.reverse(copy=True)
personalization = {n: (1.0 if n == "CHURN" else 0.0) for n in G_rev.nodes()}
rev_pagerank = nx.pagerank(G_rev, personalization=personalization, weight="weight")
ranked = sorted(rev_pagerank.items(), key=lambda kv: kv[1], reverse=True)
print(f"{'state':30s} {'reverse-PR score':>16s}")
for node, score in ranked[:12]:
    if node == "CHURN":
        continue
    print(f"{node:30s} {score:16.4f}")

# =====================================================================
# 4. Betweenness centrality (distance = 1/weight, so high-traffic edges are 'cheap')
# =====================================================================
print("\n" + "=" * 70)
print("4. BETWEENNESS CENTRALITY")
print("=" * 70)
for _, _, d in G.edges(data=True):
    d["distance"] = 1.0 / d["weight"]
betweenness = nx.betweenness_centrality(G, weight="distance")
for node, score in sorted(betweenness.items(), key=lambda kv: kv[1], reverse=True):
    print(f"{node:30s} {score:8.4f}")

# =====================================================================
# 5. Bounded simple-cycle enumeration, ranked by actual traversal volume
# =====================================================================
print("\n" + "=" * 70)
print(f"5. CYCLE DISCOVERY (simple cycles, length <= {MAX_CYCLE_LEN})")
print("=" * 70)
print("Enumerating candidate cycles...")
# Enumeration itself is cheap (tens of thousands of cycles, well under a
# second) even though a naive earlier version of this script capped it at
# 5000 via islice - that cap turned out to bind (true count ~48k) and, since
# nx.simple_cycles's enumeration order has no relationship to edge weight,
# would have silently biased the shortlist toward whatever it found first
# rather than the actually-highest-scoring cycles. Enumerate all of them.
all_cycles = list(nx.simple_cycles(G, length_bound=MAX_CYCLE_LEN))
print(f"Found {len(all_cycles)} candidate simple cycles.")


def cycle_weight_score(cycle):
    score = 1.0
    for a, b in zip(cycle, cycle[1:] + cycle[:1]):
        score *= G[a][b]["weight"]
    return score


shortlist = sorted(all_cycles, key=cycle_weight_score, reverse=True)[:SHORTLIST_SIZE]

# Build a per-session event-name list once for fast contiguous matching.
session_sequences = events.groupby("session_id")["event_name"].apply(list)


def rotations(seq):
    return [tuple(seq[i:] + seq[:i]) for i in range(len(seq))]


def count_traversals(cycle):
    targets = set(rotations(cycle))
    total = 0
    cyc_len = len(cycle)
    for seq in session_sequences:
        if len(seq) < cyc_len:
            continue
        for i in range(len(seq) - cyc_len + 1):
            if tuple(seq[i:i + cyc_len]) in targets:
                total += 1
    return total


print("Scoring shortlisted cycles by actual traversal volume (this scans all sessions per cycle)...")
scored = []
for cyc in shortlist:
    vol = count_traversals(cyc)
    if vol > 0:
        scored.append({"cycle": cyc, "traversal_volume": vol})
scored.sort(key=lambda x: x["traversal_volume"], reverse=True)

print(f"\nTop {TOP_N_CYCLES} discovered cycles by traversal volume:")
for i, entry in enumerate(scored[:TOP_N_CYCLES]):
    print(f"  {i+1}. volume={entry['traversal_volume']:5d}  {' -> '.join(entry['cycle'])}")

with open(DATA / "discovered_cycles.json", "w") as f:
    json.dump(scored[:TOP_N_CYCLES], f, indent=2)

# =====================================================================
# 6. Per-user loop-exposure features for the top discovered cycles
#    Built ONLY from each user's sessions strictly before their last session.
# =====================================================================
print("\n" + "=" * 70)
print("6. PER-USER LOOP-EXPOSURE FEATURES (pre-last-session only)")
print("=" * 70)

idx_of_max_seq = events.groupby("user_id")["row_seq"].idxmax()
last_session_ids = set(events.loc[idx_of_max_seq, "session_id"])
is_last_session = events["session_id"].isin(last_session_ids)
feature_events = events[~is_last_session].copy()
print(f"Excluded {int(is_last_session.sum())} rows belonging to each user's final session "
      f"({feature_events['user_id'].nunique()} users retain at least one prior session).")

top_cycles = [entry["cycle"] for entry in scored[:TOP_N_FEATURES]]
feature_rows = {uid: {"user_id": uid} for uid in events["user_id"].unique()}
for uid in feature_rows:
    for ci in range(len(top_cycles)):
        feature_rows[uid][f"loop{ci}_entries"] = 0
        feature_rows[uid][f"loop{ci}_time_in_loop_sec"] = 0.0

for ci, cycle in enumerate(top_cycles):
    targets = set(rotations(cycle))
    cyc_len = len(cycle)
    for (user_id, session_id), sdf in feature_events.groupby(["user_id", "session_id"]):
        seq = sdf["event_name"].tolist()
        ts = sdf["event_timestamp"].tolist()
        if len(seq) < cyc_len:
            continue
        entries = 0
        time_in_loop = 0.0
        for i in range(len(seq) - cyc_len + 1):
            if tuple(seq[i:i + cyc_len]) in targets:
                entries += 1
                time_in_loop += (ts[i + cyc_len - 1] - ts[i]).total_seconds()
        if entries:
            feature_rows[user_id][f"loop{ci}_entries"] += entries
            feature_rows[user_id][f"loop{ci}_time_in_loop_sec"] += time_in_loop

features_df = pd.DataFrame(feature_rows.values())
for ci in range(len(top_cycles)):
    features_df[f"loop{ci}_max_repeats"] = features_df[f"loop{ci}_entries"]  # simple case: entries == repeats here

features_df.to_parquet(DATA / "user_loop_features.parquet", index=False)
print(f"Saved per-user features for top {len(top_cycles)} cycles -> {DATA / 'user_loop_features.parquet'}")
print(f"Users with >=1 entry into any top cycle: "
      f"{(features_df[[c for c in features_df.columns if c.endswith('_entries')]].sum(axis=1) > 0).sum()}")

print("\nDone with Phase 5.")
