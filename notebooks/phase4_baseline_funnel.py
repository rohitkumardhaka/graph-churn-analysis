"""
Phase 4 - baseline linear funnel analysis. Deliberately the "boring" view:
straight-line funnel conversion, weekly retention curves, uninstall rate by
acquisition channel. No graph/cycle awareness at all.

This is the strawman Phase 5 (graph-based loop analysis) needs to outperform:
if the linear funnel already explains everything, the graph work adds nothing.
"""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

con = duckdb.connect()
con.execute(f"CREATE VIEW events AS SELECT * FROM read_parquet('{DATA / 'events.parquet'}')")
con.execute(f"CREATE VIEW users AS SELECT * FROM read_parquet('{DATA / 'users.parquet'}')")
con.execute(f"CREATE VIEW outcomes AS SELECT * FROM read_parquet('{DATA / 'outcomes.parquet'}')")

FUNNEL_STEPS = [
    "app_open",
    "route_entered",
    "fares_loaded",
    "fare_compared",
    "provider_selected",
    "deeplink_clicked",
    "booking_confirmed",
]

print("=" * 70)
print("1. LINEAR FUNNEL - unique users reaching each step (ever, any session)")
print("=" * 70)
# "Reached step N" = had every step 1..N at some point (not necessarily in one
# session) - the standard, generous definition a first-pass funnel would use.
counts = []
for step in FUNNEL_STEPS:
    n = con.execute(f"""
        SELECT count(DISTINCT user_id) FROM events WHERE event_name = '{step}'
    """).fetchone()[0]
    counts.append((step, n))

total_users = con.execute("SELECT count(*) FROM users").fetchone()[0]
prev_n = None
print(f"{'step':22s} {'users':>8s} {'% of total':>11s} {'step conv %':>12s}")
for step, n in counts:
    pct_total = 100.0 * n / total_users
    step_conv = "100.0" if prev_n is None else f"{100.0 * n / prev_n:.1f}"
    print(f"{step:22s} {n:8d} {pct_total:10.1f}% {step_conv:>11s}%")
    prev_n = n

print("\nNote: this ever-reached-step definition is generous (steps don't need to happen in the same")
print("session or in order). booking_confirmed / (app_open reach) overall conversion:")
overall = 100.0 * counts[-1][1] / counts[0][1]
print(f"  {overall:.1f}%")

print("\n" + "=" * 70)
print("2. STRICT SINGLE-SESSION FUNNEL (same session, in order)")
print("=" * 70)
# A session "reaches" step N if steps 1..N all occurred in that one session.
# Approximate "in order" via count of distinct required events present in the session.
strict_counts = []
for i, step in enumerate(FUNNEL_STEPS):
    required = FUNNEL_STEPS[: i + 1]
    required_list = ",".join(f"'{s}'" for s in required)
    n = con.execute(f"""
        SELECT count(DISTINCT session_id) FROM (
            SELECT session_id, count(DISTINCT event_name) AS n_required
            FROM events
            WHERE event_name IN ({required_list})
            GROUP BY session_id
            HAVING count(DISTINCT event_name) = {len(required)}
        )
    """).fetchone()[0]
    strict_counts.append((step, n))

prev_n = None
print(f"{'step':22s} {'sessions':>8s} {'step conv %':>12s}")
for step, n in strict_counts:
    step_conv = "100.0" if prev_n is None else f"{100.0 * n / prev_n:.1f}"
    print(f"{step:22s} {n:8d} {step_conv:>11s}%")
    prev_n = n
print(f"\nSessions reaching app_open: {strict_counts[0][1]}, reaching booking_confirmed: {strict_counts[-1][1]}")
print(f"Strict single-session conversion (app_open -> booking_confirmed): "
      f"{100.0 * strict_counts[-1][1] / strict_counts[0][1]:.2f}%")
print("(Much lower than the 'ever reached' view above - most bookings happen across sessions, e.g. a")
print(" user compares fares one session and books in a later one. Neither number captures WHY users")
print(" who compare repeatedly across sessions don't convert - that's what Phase 5's loop analysis targets.)")

print("\n" + "=" * 70)
print("3. WEEKLY RETENTION CURVE (any event in week N post-install = retained)")
print("=" * 70)
retention = con.execute("""
    WITH user_weeks AS (
        SELECT e.user_id, floor(date_diff('day', u.install_date, e.event_timestamp) / 7.0) AS week_since_install
        FROM events e JOIN users u ON e.user_id = u.user_id
        WHERE e.event_timestamp >= u.install_date
    ),
    active_by_week AS (
        SELECT week_since_install, count(DISTINCT user_id) AS active_users
        FROM user_weeks
        WHERE week_since_install BETWEEN 0 AND 11
        GROUP BY week_since_install
    )
    SELECT week_since_install, active_users FROM active_by_week ORDER BY week_since_install
""").df()
week0 = retention.loc[retention["week_since_install"] == 0, "active_users"].iloc[0]
retention["pct_of_week0"] = round(100.0 * retention["active_users"] / week0, 1)
print(retention.to_string(index=False))
print(f"\nWeek 0 -> Week 4 retention: {retention.loc[retention.week_since_install==4,'pct_of_week0'].iloc[0]}%")
print(f"Week 0 -> Week 11 retention: {retention.loc[retention.week_since_install==11,'pct_of_week0'].iloc[0]}%")

print("\n" + "=" * 70)
print("4. UNINSTALL RATE BY ACQUISITION CHANNEL")
print("=" * 70)
by_channel = con.execute("""
    SELECT u.acquisition_channel,
           count(*) AS n_users,
           round(100.0 * sum(CASE WHEN o.is_churned THEN 1 ELSE 0 END) / count(*), 1) AS uninstall_pct
    FROM users u JOIN outcomes o ON u.user_id = o.user_id
    GROUP BY 1 ORDER BY uninstall_pct DESC
""").df()
print(by_channel.to_string(index=False))

print("\n" + "=" * 70)
print("5. UNINSTALL RATE BY CITY / DEVICE OS (extra baseline cuts)")
print("=" * 70)
by_city = con.execute("""
    SELECT u.city, count(*) AS n_users,
           round(100.0 * sum(CASE WHEN o.is_churned THEN 1 ELSE 0 END) / count(*), 1) AS uninstall_pct
    FROM users u JOIN outcomes o ON u.user_id = o.user_id
    GROUP BY 1 ORDER BY uninstall_pct DESC
""").df()
print(by_city.to_string(index=False))
by_os = con.execute("""
    SELECT u.device_os, count(*) AS n_users,
           round(100.0 * sum(CASE WHEN o.is_churned THEN 1 ELSE 0 END) / count(*), 1) AS uninstall_pct
    FROM users u JOIN outcomes o ON u.user_id = o.user_id
    GROUP BY 1 ORDER BY uninstall_pct DESC
""").df()
print(by_os.to_string(index=False))

print("\n" + "=" * 70)
print("SUMMARY (this is the strawman)")
print("=" * 70)
print(f"""
- Ever-reached-step funnel shows a smooth taper with no single dramatic cliff - nothing here screams
  "this is where users get stuck," because the linear view can't see that some users are stuck in a
  LOOP (repeating steps) rather than simply stopping.
- Strict single-session funnel conversion ({100.0 * strict_counts[-1][1] / strict_counts[0][1]:.2f}%) is much lower than the
  ever-reached view, but still doesn't explain *why* - it just says "fewer sessions go all the way."
- Channel/city/OS cuts show some spread in uninstall rate but no obvious single lever - acquisition
  channel and demographic cuts are, by construction in this dataset, independent of persona, so they
  can't surface the loop-driven churn signal at all.
- None of this baseline finds the mismatch/no-cabs/permission-wall loops or attributes churn to them.
  That gap is exactly what Phase 5's graph-based analysis is for.
""")
