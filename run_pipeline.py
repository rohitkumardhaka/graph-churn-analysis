"""
Runs the full churn/friction-loop pipeline end-to-end, in order.
Stops on the first failure so a broken phase can't silently poison the next one.

Usage:
    python run_pipeline.py
    python run_pipeline.py --skip-deliverables   # stop after Phase 7 (skip viz/deck build)
"""

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

PHASES = [
    ("Phase 2 - Generate synthetic data",        "src/generate_data.py"),
    ("Phase 3 - Data quality checks",             "notebooks/phase3_data_quality.py"),
    ("Phase 4 - Baseline linear funnel",          "notebooks/phase4_baseline_funnel.py"),
    ("Phase 5 - Graph construction & cycle discovery", "src/graph_analysis.py"),
    ("Phase 6 - Loop-to-churn attribution",        "src/attribution_analysis.py"),
    ("Phase 7 - Ground-truth validation",          "notebooks/phase7_validation.py"),
    ("Phase 8a - Interactive graph visualization",  "src/build_graph_viz.py"),
    ("Phase 8b - Static graph image",              "src/build_graph_static_image.py"),
]


def main():
    skip_deliverables = "--skip-deliverables" in sys.argv
    phases = PHASES[:-2] if skip_deliverables else PHASES

    start = time.time()
    for i, (label, script) in enumerate(phases, 1):
        header = f"[{i}/{len(phases)}] {label}"
        print("\n" + "=" * len(header))
        print(header)
        print("=" * len(header))

        phase_start = time.time()
        result = subprocess.run([sys.executable, str(ROOT / script)], cwd=ROOT)
        elapsed = time.time() - phase_start

        if result.returncode != 0:
            print(f"\nFAILED: {label} (exit code {result.returncode}, after {elapsed:.1f}s)")
            print(f"Fix the error above and rerun. Nothing after this phase executed.")
            sys.exit(result.returncode)

        print(f"\n-> {label} done in {elapsed:.1f}s")

    total = time.time() - start
    print(f"\nAll {len(phases)} phases completed successfully in {total:.1f}s.")


if __name__ == "__main__":
    main()
