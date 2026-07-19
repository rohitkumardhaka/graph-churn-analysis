"""
Phase 8 - interactive graph visualization (PyVis).

Rebuilds the same cleaned aggregate transition graph as Phase 5 (dedup +
row_seq ordering + noise-edge threshold - see graph_analysis.py for why each
step is necessary), then renders it as an interactive HTML page:
  - node color/size = reverse-PageRank "feeds churn" score (Phase 5, section 3)
  - edge width = log-scaled transition volume
  - the 3 validated loops (Phase 7) are highlighted in red; everything else
    is neutral gray/blue - this is a presentation choice made AFTER
    validation, unlike every earlier phase which stayed blind to ground truth
"""

import json
import sys
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from pyvis.network import Network

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "schema"))
DATA = ROOT / "data"
MIN_EDGE_WEIGHT = 50

print("Loading and cleaning events (same steps as Phase 5)...")
events = pd.read_parquet(DATA / "events.parquet")
outcomes = pd.read_parquet(DATA / "outcomes.parquet")
events["row_seq"] = np.arange(len(events))
events = events.drop_duplicates(subset=["user_id", "session_id", "event_name", "event_timestamp"], keep="first")
events = events.sort_values(["user_id", "session_id", "row_seq"]).reset_index(drop=True)
events["next_event"] = events.groupby("session_id")["event_name"].shift(-1)
edge_counts = (
    events.dropna(subset=["next_event"]).groupby(["event_name", "next_event"]).size().reset_index(name="count")
)
edge_counts = edge_counts[edge_counts["count"] >= MIN_EDGE_WEIGHT]

G = nx.DiGraph()
for _, row in edge_counts.iterrows():
    G.add_edge(row["event_name"], row["next_event"], weight=int(row["count"]))

print("Computing reverse-PageRank (churn-feeding score)...")
churned = outcomes[outcomes["is_churned"]]
churned_last_events = (
    events[events["user_id"].isin(churned["user_id"])].sort_values(["user_id", "row_seq"]).groupby("user_id").tail(1)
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

print("Identifying validated loop edges (Phase 7 ground truth, presentation only)...")
with open(DATA / "ground_truth.json") as f:
    ground_truth = json.load(f)
loop_edges = set()
loop_names_by_edge = {}
for gt_id, spec in ground_truth.items():
    seq = spec["sequence"]
    for a, b in zip(seq, seq[1:] + seq[:1]):
        if G.has_edge(a, b):
            loop_edges.add((a, b))
            loop_names_by_edge[(a, b)] = spec["name"]

# =====================================================================
# Build the PyVis network
# =====================================================================
print("Building interactive visualization...")


def risk_color(score, lo, hi):
    # green (low) -> yellow -> red (high), based on reverse-PageRank score
    t = 0.0 if hi == lo else (score - lo) / (hi - lo)
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        r, g, b = int(510 * t), 200, 60
    else:
        r, g, b = 255, int(200 * (1 - (t - 0.5) * 2)), 60
    return f"#{r:02x}{g:02x}{b:02x}"


scores = {n: s for n, s in rev_pagerank.items() if n != "CHURN"}
lo, hi = min(scores.values()), max(scores.values())

net = Network(height="850px", width="100%", directed=True, bgcolor="#111318", font_color="#e8e8e8")
net.barnes_hut(gravity=-4000, central_gravity=0.3, spring_length=180, spring_strength=0.02, damping=0.5)

for node in G.nodes():
    score = scores.get(node, 0)
    size = 18 + 55 * (0 if hi == lo else (score - lo) / (hi - lo))
    net.add_node(
        node,
        label=node,
        title=f"{node}<br>reverse-PageRank (feeds churn): {score:.4f}",
        color=risk_color(score, lo, hi),
        size=size,
        shape="dot",
        font={"size": 14, "color": "#e8e8e8"},
    )

max_w = edge_counts["count"].max()
for _, row in edge_counts.iterrows():
    a, b, w = row["event_name"], row["next_event"], int(row["count"])
    is_loop = (a, b) in loop_edges
    width = 1 + 7 * (np.log1p(w) / np.log1p(max_w))
    net.add_edge(
        a, b,
        value=width,
        color="#ff4d4d" if is_loop else "#4d79ff",
        title=(f"{a} -> {b}: {w} transitions" + (f"<br><b>{loop_names_by_edge[(a,b)]}</b>" if is_loop else "")),
        arrows="to",
    )

net.set_options("""
{
  "edges": {"smooth": {"type": "dynamic"}},
  "interaction": {"hover": true, "tooltipDelay": 100}
}
""")

out_path = DATA.parent / "notebooks" / "graph_viz.html"
net.write_html(str(out_path), open_browser=False, notebook=False)
print(f"Saved interactive graph -> {out_path}")
print("Node color/size = reverse-PageRank churn-feeding score (green=low, red=high).")
print("Red edges = the 3 validated ground-truth loops (Phase 7); blue = everything else, width = log(volume).")
