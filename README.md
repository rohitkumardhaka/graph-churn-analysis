# Graph-Based Churn & Friction Loop Analyzer

A portfolio project for a Business Analyst Intern (data intelligence) application. Standard funnel
analysis is linear (Search → Cart → Purchase) and can't see cyclic user behavior — users retrying,
bouncing between error states, and looping before uninstalling. This project models a cab-fare-comparison
app's user journey as a **directed cyclic transition graph**, discovers behavioral loops from graph
structure alone, and quantifies which ones actually drive churn using survival analysis — all validated
against a synthetic dataset with known ground truth.

No real data was available, so everything here is **synthetically generated** with planted, known-in-advance
churn effects, which lets every stage of the pipeline be checked against ground truth rather than just
asserted.

## Headline result

Working entirely blind (without reading the planted ground truth until the very last stage), the pipeline:
- Discovered all 3 planted friction loops from raw event data using graph cycle enumeration
- Correctly ranked them by severity (matching the planted 6x > 4x > 2x hazard ordering exactly)
- Proposed a cross-method-agreement heuristic (matching + Kaplan-Meier + Cox, evaluated *before* opening
  ground truth) to separate real churn-driving loops from common-but-harmless behavior
- That heuristic, checked against ground truth: **0 of 4 candidate false positives survived it.**

See `cab_compare_churn_project_plan.md` (parent directory) for the full phase-by-phase build log,
including three real bugs found and fixed along the way (a graph-unreachable ground-truth loop, timestamp
corruption from injected dirty data, and immortal-time bias in the first churn-attribution attempt) — the
debugging narrative is arguably more interesting than the final numbers, and is meant to be read.

## Project structure

```
cab_compare_churn/
├── schema/
│   ├── schema.sql              # DuckDB DDL: users, events, outcomes, ground_truth_loops
│   └── event_taxonomy.py       # event vocabulary, personas, planted loops, realism params
├── src/
│   ├── transition_matrices.py  # per-persona Markov transition matrices
│   ├── generate_data.py        # Phase 2: synthetic data generator
│   ├── graph_analysis.py       # Phase 5: graph construction, SCC, PageRank, cycle discovery
│   ├── attribution_analysis.py # Phase 6: matching + Kaplan-Meier + time-varying Cox
│   └── build_graph_viz.py      # Phase 8: interactive PyVis visualization
├── notebooks/
│   ├── phase3_data_quality.py     # DuckDB data-quality checks
│   ├── phase4_baseline_funnel.py  # linear funnel strawman
│   ├── phase7_validation.py       # ground-truth comparison (opens ground_truth.json)
│   ├── validate_loop_activation.py # diagnostic used during bug hunting
│   └── graph_viz.html             # interactive graph (open in a browser)
└── data/                        # generated parquet/json, fully reproducible via src/generate_data.py
                                  # (seed=42). events.parquet (~32MB) is gitignored — regenerate it
                                  # locally; everything else here is small and kept committed.
```

## How it works

1. **Synthetic data generation** (`generate_data.py`) — 5 user personas, each with its own Markov
   transition matrix over a 14-event vocabulary (spine events like `fare_compared`, friction events like
   `fare_mismatch_on_provider`). Three friction loops are deliberately planted with known hazard
   multipliers (2x–6x), verified graph-reachable. A dirty-data layer (duplicate events, timestamp jitter,
   a mid-window schema break, a release-day regression) is injected on purpose — this isn't just realism
   window-dressing, it's what Phases 3, 5, and 6 each had to detect and correct for.

2. **Data quality checks** (`phase3_data_quality.py`) — DuckDB queries confirm every planted anomaly is
   detectable: the release-day regression, duplicate rows, timestamp-ordering violations, the schema break.

3. **Baseline linear funnel** (`phase4_baseline_funnel.py`) — the deliberately "boring" strawman: standard
   funnel conversion, retention curves, churn by channel/city/OS. None of it finds the loops — that's the
   point, it's what a first-pass BA analysis would produce and where it falls short.

4. **Graph construction & cycle discovery** (`graph_analysis.py`) — builds a weighted transition graph
   from real (deduped, correctly-ordered) event sequences, runs SCC decomposition, a reverse-PageRank
   seeded at a synthetic CHURN sink, betweenness centrality, and enumerates all simple cycles up to length
   6, ranked by actual traversal volume. Never reads the ground-truth file.

5. **Loop → churn attribution** (`attribution_analysis.py`) — the methodological core. Treats loop
   exposure as **time-varying** (a loop "turns on" for a user on the day it first completes) rather than a
   static snapshot, specifically to avoid immortal-time bias. Three independent methods: landmark-adjusted
   matching, landmark-adjusted Kaplan-Meier, and a time-varying Cox model.

6. **Ground-truth validation** (`phase7_validation.py`) — the only place the planted answers are opened.
   Compares recovered vs. planted hazard ratios and reports the gap honestly, then checks whether the
   cross-method-agreement heuristic (proposed before opening ground truth) actually separates real loops
   from false positives.

7. **Deliverables** (`build_graph_viz.py`, this README) — interactive graph visualization; loops are
   only highlighted using ground truth here, in the presentation layer, after validation is already done.

## Reproducing this

```bash
pip install pandas numpy pyarrow duckdb networkx lifelines pyvis
python src/generate_data.py            # writes data/*.parquet, data/ground_truth.json
python notebooks/phase3_data_quality.py
python notebooks/phase4_baseline_funnel.py
python src/graph_analysis.py           # writes data/discovered_cycles.json, user_loop_features.parquet
python src/attribution_analysis.py     # writes data/phase6_*.json
python notebooks/phase7_validation.py
python src/build_graph_viz.py          # writes notebooks/graph_viz.html
```

Everything is seeded (`SEED = 42` in `generate_data.py`) — reruns are deterministic.

## Known limitations

- Recovered hazard ratios (1.3x–1.9x) undershoot planted ones (2x–6x) — the biggest identified cause is a
  deliberate exposure-definition choice (marking exposure from a loop's 1st completion rather than the
  generator's 2nd-completion activation threshold, traded off for statistical power on rarer loops). See
  `phase7_validation.py`'s section 3 for the full breakdown.
- All data is synthetic. The methodology (matching, survival analysis, time-varying Cox, cross-method
  triangulation) is meant to transfer directly to real event data; the specific numbers obviously aren't.
- Transition probabilities, persona weights, and hazard multipliers were hand-tuned rather
  than fit to any real distribution — reasonable for demonstrating the method, not a claim about real
  cab-app user behavior.
