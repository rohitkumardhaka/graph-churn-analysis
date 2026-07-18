"""
Phase 2 — per-persona Markov transition matrices.

Design: one hand-authored BASE transition graph (roughly a "smooth_booker"-shaped
user), then each other persona is derived by applying targeted multiplicative
boosts to specific (from_state, to_state) edges and renormalizing each row.
This keeps 5 x 15-state matrices maintainable instead of hand-writing ~75 rows
from scratch, while still letting each persona's loop-relevant edges be tuned
independently.

Boosts only reweight edges that already exist in BASE_TRANSITIONS — personas
don't introduce new edges, only emphasize/de-emphasize existing ones.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "schema"))
from event_taxonomy import ALL_EVENTS  # noqa: E402

END = "SESSION_END"
STATES = ALL_EVENTS + [END]

# Each row must sum to 1.0 (validated at import time below).
BASE_TRANSITIONS = {
    "app_open": {
        "route_entered": 0.85,
        "location_permission_denied": 0.05,
        "app_background": 0.05,
        END: 0.05,
    },
    "route_entered": {
        "fares_loaded": 0.80,
        "fares_load_failed": 0.08,
        "no_cabs_available": 0.05,
        "route_edited": 0.02,
        "app_background": 0.03,
        END: 0.02,
    },
    "fares_loaded": {
        "fare_compared": 0.75,
        "surge_shown": 0.10,
        "no_cabs_available": 0.03,
        "app_background": 0.05,
        END: 0.07,
    },
    "fare_compared": {
        "provider_selected": 0.55,
        "route_edited": 0.10,
        "surge_shown": 0.05,
        "app_background": 0.10,
        END: 0.20,
    },
    "provider_selected": {
        "deeplink_clicked": 0.70,
        "fare_compared": 0.10,
        "app_background": 0.05,
        END: 0.15,
    },
    "deeplink_clicked": {
        "booking_confirmed": 0.55,
        "fare_mismatch_on_provider": 0.15,
        "app_background": 0.10,
        END: 0.20,
    },
    "booking_confirmed": {
        "app_background": 0.10,
        END: 0.90,
    },
    "fares_load_failed": {
        "route_entered": 0.35,
        "app_background": 0.30,
        END: 0.35,
    },
    "no_cabs_available": {
        "route_edited": 0.40,
        "app_background": 0.25,
        END: 0.35,
    },
    "surge_shown": {
        "fare_compared": 0.50,
        "route_edited": 0.15,
        "app_background": 0.10,
        END: 0.25,
    },
    "fare_mismatch_on_provider": {
        "route_entered": 0.40,
        "app_background": 0.25,
        END: 0.35,
    },
    "location_permission_denied": {
        "app_open": 0.30,
        "app_background": 0.30,
        END: 0.40,
    },
    "route_edited": {
        "fares_loaded": 0.75,
        "app_background": 0.10,
        END: 0.15,
    },
    "app_background": {
        END: 1.0,
    },
}

assert set(BASE_TRANSITIONS.keys()) == set(ALL_EVENTS), "every event needs an outgoing row"
for state, row in BASE_TRANSITIONS.items():
    total = sum(row.values())
    assert abs(total - 1.0) < 1e-9, f"row {state} sums to {total}, not 1.0"

# Multiplicative boosts per persona: {(from_state, to_state): multiplier}
# Only edges present in BASE_TRANSITIONS may be boosted.
PERSONA_BOOSTS = {
    "smooth_booker": {},  # base matrix as-is
    "surge_sensitive_comparer": {
        ("fares_loaded", "surge_shown"): 1.8,
        ("fares_loaded", "no_cabs_available"): 1.6,
        ("no_cabs_available", "route_edited"): 1.5,
        ("route_edited", "fares_loaded"): 1.1,
        ("no_cabs_available", END): 0.6,
    },
    "permission_blocked": {
        ("app_open", "location_permission_denied"): 3.5,
        ("app_open", "route_entered"): 0.55,
        ("location_permission_denied", "app_open"): 1.8,
        ("location_permission_denied", END): 0.5,
    },
    "mismatch_burned": {
        ("deeplink_clicked", "fare_mismatch_on_provider"): 2.5,
        ("deeplink_clicked", "booking_confirmed"): 0.55,
        ("fare_mismatch_on_provider", "route_entered"): 1.6,
        ("fare_mismatch_on_provider", END): 0.5,
    },
    "casual_checker": {
        ("fares_loaded", END): 2.0,
        ("fare_compared", END): 1.8,
        ("fare_compared", "provider_selected"): 0.5,
        ("provider_selected", "deeplink_clicked"): 0.7,
    },
}


def build_persona_matrix(persona: str) -> dict:
    """Apply persona boosts to BASE_TRANSITIONS and renormalize each row."""
    boosts = PERSONA_BOOSTS[persona]
    matrix = {}
    for state, row in BASE_TRANSITIONS.items():
        new_row = dict(row)
        for (frm, to), mult in boosts.items():
            if frm == state and to in new_row:
                new_row[to] *= mult
        total = sum(new_row.values())
        matrix[state] = {k: v / total for k, v in new_row.items()}
    return matrix


def build_release_boosted_matrix(matrix: dict, effect_event: str, from_event: str, multiplier: float) -> dict:
    """
    Return a copy of `matrix` with the (from_event -> effect_event) edge boosted,
    used to model the v2.3.0 release-day regression (Phase 2 realism layer).
    """
    boosted = {state: dict(row) for state, row in matrix.items()}
    row = boosted[from_event]
    if effect_event in row:
        row[effect_event] *= multiplier
        total = sum(row.values())
        boosted[from_event] = {k: v / total for k, v in row.items()}
    return boosted


if __name__ == "__main__":
    for persona in PERSONA_BOOSTS:
        m = build_persona_matrix(persona)
        for state, row in m.items():
            assert abs(sum(row.values()) - 1.0) < 1e-9
    print("All persona matrices valid (rows sum to 1.0).")
