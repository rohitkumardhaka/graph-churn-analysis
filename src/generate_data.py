"""
Phase 2 — synthetic data generator for the Cab Compare churn project.

Produces (under ../data/):
  users.parquet, events.parquet, outcomes.parquet, ground_truth.json

Design notes:
- Each user is simulated day-by-day from install_date to the observation window
  end. On days with a session, events are sampled by walking that user's
  persona transition matrix (see transition_matrices.py).
- Loop exposure is tracked online (per session, contiguous match against each
  planted loop's event sequence). Once a loop completes twice, its planted
  hazard_ratio multiplies the user's daily uninstall hazard from that day on.
  This is what "bakes in" the ground-truth effect Phase 6/7 must recover.
- Dirty-data / structural-breakage layer is applied as a final pass over the
  assembled events table, not during simulation, so it doesn't interact with
  the loop-detection logic above.
"""

import json
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "schema"))
sys.path.append(str(ROOT / "src"))

from event_taxonomy import (  # noqa: E402
    GROUND_TRUTH_LOOPS,
    PERSONAS,
    REALISM_PARAMS,
)
from transition_matrices import (  # noqa: E402
    build_persona_matrix,
    build_release_boosted_matrix,
)

SEED = 42
EPOCH = date(2026, 1, 1)

OBS_DAYS = REALISM_PARAMS["observation_days"]
RELEASE_DAY = REALISM_PARAMS["release_day"]
RELEASE_EFFECT_EVENT = REALISM_PARAMS["release_effect_event"]
RELEASE_MULT = REALISM_PARAMS["release_effect_multiplier"]
SCHEMA_BREAK_DAY = REALISM_PARAMS["schema_break_day"]
DIRTY_PCT = REALISM_PARAMS["dirty_row_pct"]
N_USERS = REALISM_PARAMS["n_users"]

BASELINE_HAZARD = {
    "smooth_booker": 0.0035,
    "surge_sensitive_comparer": 0.0060,
    "permission_blocked": 0.0130,
    "mismatch_burned": 0.0080,
    "casual_checker": 0.0055,
}

SESSION_DAY_BASE_RATE = {
    "smooth_booker": 0.35,
    "surge_sensitive_comparer": 0.45,
    "permission_blocked": 0.20,
    "mismatch_burned": 0.40,
    "casual_checker": 0.15,
}

LOOP_COMPLETIONS_TO_ACTIVATE = 2
MAX_WALK_STEPS = 25

EVENT_TO_SCREEN = {
    "app_open": "home",
    "route_entered": "search",
    "fares_loaded": "results",
    "fare_compared": "results",
    "provider_selected": "results",
    "deeplink_clicked": "results",
    "booking_confirmed": "confirmation",
    "fares_load_failed": "results",
    "no_cabs_available": "results",
    "surge_shown": "results",
    "fare_mismatch_on_provider": "provider_webview",
    "location_permission_denied": "permission_prompt",
    "route_edited": "search",
    "app_background": None,
}

CHANNELS = ["organic", "paid_social", "referral", "app_store_search", "influencer"]
CHANNEL_WEIGHTS = [0.35, 0.25, 0.15, 0.20, 0.05]
CITIES = ["Delhi", "Mumbai", "Bengaluru", "Pune", "Hyderabad", "Chennai"]
CITY_WEIGHTS = [0.22, 0.20, 0.20, 0.14, 0.14, 0.10]
OS_CHOICES = ["android", "ios"]
OS_WEIGHTS = [0.75, 0.25]

# Commute-hour-weighted hour-of-day distribution (weekday) vs flatter weekend one.
_WEEKDAY_HOUR_WEIGHTS = np.array(
    [0.5, 0.3, 0.2, 0.2, 0.3, 0.8, 1.5, 2.5, 4.0, 3.0, 1.5, 1.2,
     1.5, 1.2, 1.0, 1.0, 1.3, 2.0, 4.0, 3.5, 2.5, 2.0, 1.2, 0.8]
)
_WEEKEND_HOUR_WEIGHTS = np.array(
    [0.8, 0.5, 0.3, 0.2, 0.2, 0.3, 0.5, 0.8, 1.2, 1.8, 2.2, 2.5,
     2.5, 2.3, 2.0, 2.0, 2.0, 2.0, 2.2, 2.3, 2.0, 1.8, 1.4, 1.0]
)
_WEEKDAY_HOUR_P = _WEEKDAY_HOUR_WEIGHTS / _WEEKDAY_HOUR_WEIGHTS.sum()
_WEEKEND_HOUR_P = _WEEKEND_HOUR_WEIGHTS / _WEEKEND_HOUR_WEIGHTS.sum()


def sample_hour(rng: np.random.Generator, is_weekend: bool) -> int:
    p = _WEEKEND_HOUR_P if is_weekend else _WEEKDAY_HOUR_P
    return int(rng.choice(24, p=p))


def walk_session(rng: np.random.Generator, matrix: dict, max_steps: int = MAX_WALK_STEPS) -> list:
    seq = ["app_open"]
    current = "app_open"
    for _ in range(max_steps):
        row = matrix[current]
        keys = list(row.keys())
        probs = list(row.values())
        nxt = rng.choice(keys, p=probs)
        if nxt == "SESSION_END":
            break
        seq.append(nxt)
        current = nxt
    return seq


def event_properties(event_name: str, rng: np.random.Generator) -> dict:
    if event_name in ("fare_compared", "provider_selected", "deeplink_clicked", "fare_mismatch_on_provider"):
        base_fare = float(rng.integers(80, 650))
        props = {"fare_amount": round(base_fare, 2), "provider": rng.choice(["ProviderA", "ProviderB", "ProviderC"])}
        if event_name == "fare_mismatch_on_provider":
            props["fare_amount"] = round(base_fare * float(rng.uniform(1.15, 1.6)), 2)
        return props
    if event_name == "booking_confirmed":
        return {"fare_amount": round(float(rng.integers(80, 650)), 2), "provider": rng.choice(["ProviderA", "ProviderB", "ProviderC"])}
    if event_name == "fares_load_failed":
        return {"error_code": rng.choice(["TIMEOUT", "5XX", "PARSE_ERROR"])}
    if event_name == "surge_shown":
        return {"surge_multiplier": round(float(rng.uniform(1.2, 2.5)), 2)}
    return {}


def build_loop_matchers():
    return {loop_id: {"seq": spec["sequence"], "progress": 0, "completions": 0, "activated_day": None}
            for loop_id, spec in GROUND_TRUTH_LOOPS.items()}


def update_loop_progress(matchers: dict, session_events: list, current_day: int):
    for state in matchers.values():
        state["progress"] = 0  # loops are matched intra-session
    newly_activated = []
    for event_name in session_events:
        for loop_id, state in matchers.items():
            seq = state["seq"]
            expected = seq[state["progress"]]
            if event_name == expected:
                state["progress"] += 1
                if state["progress"] == len(seq):
                    state["completions"] += 1
                    state["progress"] = 0
                    if state["completions"] >= LOOP_COMPLETIONS_TO_ACTIVATE and state["activated_day"] is None:
                        state["activated_day"] = current_day
                        newly_activated.append(loop_id)
            else:
                state["progress"] = 1 if event_name == seq[0] else 0
    return newly_activated


def simulate_user(user_id: str, persona: str, install_day: int, matrices: dict,
                   release_matrices: dict, rng: np.random.Generator):
    matrix = matrices[persona]
    r_matrix = release_matrices[persona]
    session_rate = SESSION_DAY_BASE_RATE[persona] * float(np.clip(rng.lognormal(mean=0.0, sigma=0.5), 0.2, 3.0))
    session_rate = float(np.clip(session_rate, 0.0, 0.95))
    baseline_hazard = BASELINE_HAZARD[persona]

    matchers = build_loop_matchers()
    active_multiplier = 1.0
    events = []
    session_idx = 0
    uninstall_day = None

    day = install_day
    while day < OBS_DAYS:
        if rng.random() < session_rate:
            use_matrix = r_matrix if day >= RELEASE_DAY else matrix
            session_events = walk_session(rng, use_matrix)
            session_idx += 1
            session_id = f"{user_id}_s{session_idx:04d}"
            weekday = (EPOCH + timedelta(days=day)).weekday()
            is_weekend = weekday >= 5
            hour = sample_hour(rng, is_weekend)
            minute = int(rng.integers(0, 60))
            second = int(rng.integers(0, 60))
            session_start = pd.Timestamp(EPOCH + timedelta(days=day)) + pd.Timedelta(hours=hour, minutes=minute, seconds=second)
            elapsed_seconds = 0
            for i, ev in enumerate(session_events):
                if i > 0:
                    elapsed_seconds += int(rng.integers(3, 60))  # events within a session are seconds apart
                ts = session_start + pd.Timedelta(seconds=elapsed_seconds)
                app_version = REALISM_PARAMS["release_version"] if day >= RELEASE_DAY else "2.2.0"
                events.append({
                    "event_id": uuid.uuid4().hex,
                    "user_id": user_id,
                    "session_id": session_id,
                    "event_timestamp": ts,
                    "event_name": ev,
                    "screen": EVENT_TO_SCREEN[ev],
                    "app_version": app_version,
                    "properties": event_properties(ev, rng),
                })

            newly_activated = update_loop_progress(matchers, session_events, day)
            for loop_id in newly_activated:
                active_multiplier *= GROUND_TRUTH_LOOPS[loop_id]["planted_hazard_ratio"]

        hazard = min(baseline_hazard * active_multiplier, 0.9)
        if rng.random() < hazard:
            uninstall_day = day
            break
        day += 1

    observed_until_day = uninstall_day if uninstall_day is not None else OBS_DAYS - 1
    outcome = {
        "user_id": user_id,
        "uninstall_date": (EPOCH + timedelta(days=uninstall_day)) if uninstall_day is not None else None,
        "observed_until": EPOCH + timedelta(days=observed_until_day),
        "is_churned": uninstall_day is not None,
    }
    return events, outcome


def inject_dirty_data(events_df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    n = len(events_df)
    n_dirty_each = int(n * DIRTY_PCT / 3)  # split the 3% budget across 3 dirty mechanisms

    # 1) duplicate rows (same session/event/timestamp payload, but a fresh
    #    event_id — mirrors a real client-side double-fire, and avoids
    #    violating the event_id PRIMARY KEY in schema.sql)
    dup_idx = rng.choice(n, size=n_dirty_each, replace=False)
    dupes = events_df.iloc[dup_idx].copy()
    dupes["event_id"] = [uuid.uuid4().hex for _ in range(len(dupes))]
    events_df = pd.concat([events_df, dupes], ignore_index=True)

    # 2) null out screen
    null_idx = rng.choice(len(events_df), size=n_dirty_each, replace=False)
    events_df.loc[events_df.index[null_idx], "screen"] = None

    # 3) out-of-order timestamps: jitter timestamp backwards randomly for a sample of rows
    jitter_idx = rng.choice(len(events_df), size=n_dirty_each, replace=False)
    jitter = pd.to_timedelta(rng.integers(60, 3600, size=n_dirty_each), unit="s")
    events_df.loc[events_df.index[jitter_idx], "event_timestamp"] = (
        events_df.loc[events_df.index[jitter_idx], "event_timestamp"] - jitter.values
    )

    return events_df


def apply_schema_break(events_df: pd.DataFrame) -> pd.DataFrame:
    break_date = pd.Timestamp(EPOCH + timedelta(days=SCHEMA_BREAK_DAY))

    def maybe_break(row):
        props = row["properties"]
        if row["event_timestamp"] >= break_date and isinstance(props, dict) and "fare_amount" in props:
            props = dict(props)
            props["fare_amount"] = f"Rs.{props['fare_amount']}"
        return props

    events_df["properties"] = events_df.apply(maybe_break, axis=1)
    return events_df


def main():
    rng = np.random.default_rng(SEED)
    data_dir = ROOT / "data"
    data_dir.mkdir(exist_ok=True)

    persona_names = list(PERSONAS.keys())
    persona_weights = [PERSONAS[p]["weight"] for p in persona_names]
    matrices = {p: build_persona_matrix(p) for p in persona_names}
    release_matrices = {
        p: build_release_boosted_matrix(matrices[p], RELEASE_EFFECT_EVENT, "route_entered", RELEASE_MULT)
        for p in persona_names
    }

    users = []
    all_events = []
    outcomes = []

    personas_sampled = rng.choice(persona_names, size=N_USERS, p=persona_weights)
    install_days = rng.integers(0, OBS_DAYS - 1, size=N_USERS)
    channels = rng.choice(CHANNELS, size=N_USERS, p=CHANNEL_WEIGHTS)
    cities = rng.choice(CITIES, size=N_USERS, p=CITY_WEIGHTS)
    oses = rng.choice(OS_CHOICES, size=N_USERS, p=OS_WEIGHTS)

    for i in range(N_USERS):
        user_id = f"u_{i:06d}"
        persona = personas_sampled[i]
        install_day = int(install_days[i])

        users.append({
            "user_id": user_id,
            "persona": persona,
            "install_date": EPOCH + timedelta(days=install_day),
            "acquisition_channel": channels[i],
            "city": cities[i],
            "device_os": oses[i],
            "initial_app_version": "2.2.0" if install_day < RELEASE_DAY else REALISM_PARAMS["release_version"],
        })

        events, outcome = simulate_user(user_id, persona, install_day, matrices, release_matrices, rng)
        all_events.extend(events)
        outcomes.append(outcome)

        if (i + 1) % 2000 == 0:
            print(f"  simulated {i + 1}/{N_USERS} users, {len(all_events)} events so far")

    users_df = pd.DataFrame(users)
    events_df = pd.DataFrame(all_events).sort_values("event_timestamp").reset_index(drop=True)
    outcomes_df = pd.DataFrame(outcomes)

    events_df = inject_dirty_data(events_df, rng)
    events_df = apply_schema_break(events_df)
    events_df["properties"] = events_df["properties"].apply(json.dumps)

    users_df.to_parquet(data_dir / "users.parquet", index=False)
    events_df.to_parquet(data_dir / "events.parquet", index=False)
    outcomes_df.to_parquet(data_dir / "outcomes.parquet", index=False)

    with open(data_dir / "ground_truth.json", "w") as f:
        json.dump(GROUND_TRUTH_LOOPS, f, indent=2)

    print(f"\nDone. users={len(users_df)} events={len(events_df)} outcomes={len(outcomes_df)}")
    print(f"Churned users: {outcomes_df['is_churned'].sum()} ({outcomes_df['is_churned'].mean():.1%})")
    print(f"Written to {data_dir}")


if __name__ == "__main__":
    main()
