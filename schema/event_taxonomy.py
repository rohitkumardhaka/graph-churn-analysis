"""
Event taxonomy for the Cab Compare synthetic dataset.
Phase 1 deliverable — defines the closed vocabulary the Phase 2 generator must sample from.
"""

# --- Spine events (happy path, roughly in journey order) ---
SPINE_EVENTS = [
    "app_open",
    "route_entered",
    "fares_loaded",
    "fare_compared",
    "provider_selected",
    "deeplink_clicked",
    "booking_confirmed",
]

# --- Friction events (deviations from the spine) ---
FRICTION_EVENTS = [
    "fares_load_failed",
    "no_cabs_available",
    "surge_shown",
    "fare_mismatch_on_provider",   # the "money" event — app price vs provider price disagree
    "location_permission_denied",
    "route_edited",
    "app_background",
]

ALL_EVENTS = SPINE_EVENTS + FRICTION_EVENTS

# --- Personas driving the Phase 2 Markov-chain generator ---
# Weights are the sampling mixture proportions (must sum to 1.0)
PERSONAS = {
    "smooth_booker":          {"weight": 0.40},
    "surge_sensitive_comparer": {"weight": 0.20},
    "permission_blocked":     {"weight": 0.10},
    "mismatch_burned":        {"weight": 0.15},
    "casual_checker":         {"weight": 0.15},
}

# --- Ground-truth loops to be planted in Phase 2, validated in Phase 7 ---
# NOTE: analysis notebooks must not import this dict before Phase 7.
GROUND_TRUTH_LOOPS = {
    "loop_mismatch": {
        "name": "Mismatch loop",
        # Full valid cycle in the transition graph (verified reachable — see
        # notebooks/validate_loop_activation.py): the app shows a fare, the
        # provider shows a different one, and the user searches again.
        # The original 4-event sequence ended in fares_loaded -> deeplink_clicked,
        # which is not a direct edge (must pass through fare_compared and
        # provider_selected) so it could never complete — caught during the
        # Phase 3 review and fixed here.
        "sequence": ["fare_mismatch_on_provider", "route_entered", "fares_loaded",
                     "fare_compared", "provider_selected", "deeplink_clicked"],
        "planted_hazard_ratio": 4.0,
        "affected_persona": "mismatch_burned",
        "expected_volume": "low-medium",
    },
    "loop_permission_wall": {
        "name": "Permission wall",
        "sequence": ["location_permission_denied", "app_open"],
        "planted_hazard_ratio": 6.0,
        "affected_persona": "permission_blocked",
        "expected_volume": "low",
    },
    "loop_no_cabs": {
        "name": "No-cabs loop",
        "sequence": ["no_cabs_available", "route_edited", "fares_loaded"],
        "planted_hazard_ratio": 2.0,
        "affected_persona": "surge_sensitive_comparer",
        "expected_volume": "high",
    },
}

# --- Data realism / dirty-data parameters (used by Phase 2 generator) ---
REALISM_PARAMS = {
    "n_users": 10_000,
    "observation_days": 90,
    "release_day": 55,          # v2.3.0 ships here
    "release_version": "2.3.0",
    "release_effect_event": "fares_load_failed",
    "release_effect_multiplier": 3.0,
    "schema_break_day": 40,     # fare_amount float -> string in `properties`
    "dirty_row_pct": 0.03,
}
