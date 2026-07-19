"""
Phase 8 - static high-res render of the same cleaned graph as build_graph_viz.py,
for embedding in the deck (matplotlib gives reliable framing/resolution that a
browser screenshot of the interactive HTML doesn't).
"""

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "schema"))
DATA = ROOT / "data"
MIN_EDGE_WEIGHT = 50

events = pd.read_parquet(DATA / "events.parquet")
outcomes = pd.read_parquet(DATA / "outcomes.parquet")
events["row_seq"] = np.arange(len(events))
events = events.drop_duplicates(subset=["user_id", "session_id", "event_name", "event_timestamp"], keep="first")
events = events.sort_values(["user_id", "session_id", "row_seq"]).reset_index(drop=True)
events["next_event"] = events.groupby("session_id")["event_name"].shift(-1)
edge_counts = events.dropna(subset=["next_event"]).groupby(["event_name", "next_event"]).size().reset_index(name="count")
edge_counts = edge_counts[edge_counts["count"] >= MIN_EDGE_WEIGHT]

G = nx.DiGraph()
for _, row in edge_counts.iterrows():
    G.add_edge(row["event_name"], row["next_event"], weight=int(row["count"]))

churned = outcomes[outcomes["is_churned"]]
churned_last_events = events[events["user_id"].isin(churned["user_id"])].sort_values(
    ["user_id", "row_seq"]).groupby("user_id").tail(1)
G_aug = G.copy()
for ev in churned_last_events["event_name"]:
    if G_aug.has_edge(ev, "CHURN"):
        G_aug[ev]["CHURN"]["weight"] += 1
    else:
        G_aug.add_edge(ev, "CHURN", weight=1)
G_rev = G_aug.reverse(copy=True)
personalization = {n: (1.0 if n == "CHURN" else 0.0) for n in G_rev.nodes()}
rev_pagerank = nx.pagerank(G_rev, personalization=personalization, weight="weight")
scores = {n: s for n, s in rev_pagerank.items() if n != "CHURN"}

with open(DATA / "ground_truth.json") as f:
    ground_truth = json.load(f)
loop_edges = set()
for spec in ground_truth.values():
    seq = spec["sequence"]
    for a, b in zip(seq, seq[1:] + seq[:1]):
        if G.has_edge(a, b):
            loop_edges.add((a, b))

pos = nx.spring_layout(G, seed=7, k=1.6, iterations=200)

lo, hi = min(scores.values()), max(scores.values())
node_colors = []
node_sizes = []
for n in G.nodes():
    t = (scores[n] - lo) / (hi - lo)
    node_colors.append(plt.cm.RdYlGn_r(0.15 + 0.8 * t))
    node_sizes.append(1400 + 5000 * t)

fig, ax = plt.subplots(figsize=(13, 9), dpi=200)
fig.patch.set_facecolor("#12173A")
ax.set_facecolor("#12173A")

loop_e = [e for e in G.edges() if e in loop_edges]
other_e = [e for e in G.edges() if e not in loop_edges]
max_w = max(d["weight"] for _, _, d in G.edges(data=True))

nx.draw_networkx_edges(G, pos, edgelist=other_e, ax=ax, edge_color="#4D79FF", alpha=0.55,
                        width=[1 + 4 * np.log1p(G[a][b]["weight"]) / np.log1p(max_w) for a, b in other_e],
                        arrows=True, arrowsize=14, connectionstyle="arc3,rad=0.12")
nx.draw_networkx_edges(G, pos, edgelist=loop_e, ax=ax, edge_color="#FF4D4D", alpha=0.95,
                        width=[2 + 4 * np.log1p(G[a][b]["weight"]) / np.log1p(max_w) for a, b in loop_e],
                        arrows=True, arrowsize=18, connectionstyle="arc3,rad=0.12")
nx.draw_networkx_nodes(G, pos, ax=ax, node_color=node_colors, node_size=node_sizes,
                        edgecolors="#12173A", linewidths=2)
labels = {n: n.replace("_", " ") for n in G.nodes()}
nx.draw_networkx_labels(G, pos, labels=labels, ax=ax, font_size=10, font_color="white", font_weight="bold")

ax.set_axis_off()
plt.tight_layout()
out_path = ROOT / "notebooks" / "graph_static.png"
plt.savefig(out_path, facecolor=fig.get_facecolor(), bbox_inches="tight")
print(f"Saved -> {out_path}")
