"""Utility-based queue selection agent. Higher utility (0-100) is better.

Transparent weighted formula (default weights sum to 1.00):
  utility = 0.45 * wait_score
          + 0.25 * queue_score
          + 0.15 * food_score
          + 0.10 * workload_score
          + 0.05 * preference_score

This is an explainable rule-based Utility-Based AI Agent, not a trained ML model.
"""

import time

DEFAULT_WEIGHTS = {
    "wait": 0.45,
    "queue": 0.25,
    "food": 0.15,
    "workload": 0.10,
    "preference": 0.05,
}

# Rotate simulated campus rush every 10 minutes (600s) so the AI recommendation
# adapts naturally across Counter A, Counter B, and Counter C even when queues are quiet.
AI_CYCLE_INTERVAL_SEC = 600


def get_cycle_meta(now_ts=None, interval_sec=AI_CYCLE_INTERVAL_SEC):
    """Return timing metadata for the active 10-minute AI recommendation window."""
    ts = float(time.time() if now_ts is None else now_ts)
    interval = max(60, int(interval_sec))
    slot = int(ts // interval)
    elapsed = int(ts) % interval
    remaining = max(1, interval - elapsed)
    mins, secs = divmod(remaining, 60)
    return {
        "cycle_interval_sec": interval,
        "cycle_slot": slot,
        "next_update_in_sec": remaining,
        "next_update_mmss": f"{mins:02d}:{secs:02d}",
        "cycle_label": f"Updates every {interval // 60} min",
    }


def apply_ten_minute_ai_cycle(counters, now_ts=None, interval_sec=AI_CYCLE_INTERVAL_SEC):
    """Return counter copies with a 10-minute rotating campus traffic wave + real active orders.

    Real active_orders always add on top of the wave, so heavy real demand still reroutes
    students away from busy counters automatically.
    """
    if not counters:
        return []
    meta = get_cycle_meta(now_ts=now_ts, interval_sec=interval_sec)
    slot = meta["cycle_slot"]
    ordered = [dict(c) for c in counters]
    n = len(ordered)
    favored_idx = slot % n
    # Rotate calmly so each 10-minute window highlights a distinct optimal counter
    # while factoring in real live order load from the database.
    for idx, c in enumerate(ordered):
        offset = (idx - favored_idx) % n
        if offset == 0:
            wave_q = 2
        elif offset == 1:
            wave_q = 6 + (slot % 2)
        else:
            wave_q = 8 + ((slot + idx) % 2)
        real_active = max(0, int(c.get("active_orders", 0) or 0))
        c["base_queue_length"] = max(0, int(c.get("queue_length", 0) or 0))
        c["queue_length"] = real_active + wave_q
        c["ai_cycle_slot"] = slot
        c["ai_cycle_simulated"] = True
    return ordered


def _normalize_weights(weights):
    if not weights:
        return dict(DEFAULT_WEIGHTS)
    cleaned = {}
    for k, default_v in DEFAULT_WEIGHTS.items():
        try:
            cleaned[k] = max(0.0, float(weights.get(k, default_v)))
        except (TypeError, ValueError):
            cleaned[k] = default_v
    total = sum(cleaned.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    return {k: v / total for k, v in cleaned.items()}


def _workload_label(queue_length, max_capacity):
    ratio = queue_length / max(1, max_capacity)
    if ratio < 0.35:
        return "Low"
    if ratio < 0.7:
        return "Moderate"
    return "High"


def recommend_counter(counters, food_available=True, student_preference=None, weights=None, preferred_category=None):
    """Score active counters and return the highest-utility recommendation with full breakdown."""
    if not counters:
        return {
            "counter_id": None,
            "counter_name": None,
            "utility": 0.0,
            "wait_minutes": None,
            "reason": "No active counters are currently available.",
            "weights": _normalize_weights(weights),
            "ranked": [],
        }

    w = _normalize_weights(weights)
    scored = []
    for c in counters:
        q = max(0, int(c.get("queue_length", 0) or 0))
        service = max(0.5, float(c.get("avg_service_minutes", 2.0) or 2.0))
        max_cap = max(5, int(c.get("max_capacity", 20) or 20))
        active_orders = max(0, int(c.get("active_orders", q) or 0))
        specialty = (c.get("specialty") or "All").strip()

        wait = q * service
        # Normalized component scores in [0, 100]
        wait_score = max(0.0, 100.0 - min(wait, 30.0) / 30.0 * 100.0)
        queue_score = max(0.0, 100.0 - min(q, 20.0) / 20.0 * 100.0)

        # Food availability: strict 0 utility component if unavailable
        c_food_avail = bool(c.get("food_available", food_available))
        food_score = 100.0 if c_food_avail else 0.0

        # Workload uses active queue + active order load relative to capacity
        effective_load = max(q, active_orders)
        workload_score = max(0.0, 100.0 - min(effective_load, max_cap) / float(max_cap) * 100.0)

        # Preference considers explicit counter ID/name or category specialty
        if student_preference is None or str(student_preference).strip() == "":
            if preferred_category and specialty.lower() not in ("all", "general", ""):
                preference_score = 100.0 if preferred_category.lower() in specialty.lower() else 70.0
            else:
                preference_score = 100.0
        else:
            pref_str = str(student_preference).strip().lower()
            matches = (
                str(c.get("id")) == pref_str
                or pref_str == str(c.get("name", "")).strip().lower()
                or (specialty and pref_str in specialty.lower())
            )
            preference_score = 100.0 if matches else 70.0

        if not c_food_avail:
            # Do not recommend counters when required food is unavailable
            utility = 0.0
        else:
            utility = (
                w["wait"] * wait_score
                + w["queue"] * queue_score
                + w["food"] * food_score
                + w["workload"] * workload_score
                + w["preference"] * preference_score
            )

        speed_score = 0 if not c_food_avail else max(20, min(99, int(round(100 - (wait * 3.2) - (q * 1.5)))))
        if not c_food_avail:
            speed_label = "Unavailable"
        elif speed_score >= 80:
            speed_label = "Fast"
        elif speed_score >= 60:
            speed_label = "Moderate"
        else:
            speed_label = "Busy"

        entry = {
            "id": c["id"],
            "name": c.get("name", f"Counter {c['id']}"),
            "specialty": specialty or "All",
            "image": c.get("image", ""),
            "queue_length": q,
            "avg_service_minutes": round(service, 2),
            "max_capacity": max_cap,
            "wait_minutes": round(wait, 1),
            "workload_level": _workload_label(effective_load, max_cap),
            "food_available": bool(c_food_avail),
            "queue_status": "Short" if q <= 5 else ("Medium" if q <= 15 else "Long"),
            "speed_score": speed_score,
            "speed_label": speed_label,
            "is_fastest": False,
            "wait_score": round(wait_score, 1),
            "queue_score": round(queue_score, 1),
            "food_score": round(food_score, 1),
            "workload_score": round(workload_score, 1),
            "preference_score": round(preference_score, 1),
            "utility": round(utility, 2),
            "recommended": False,
        }
        scored.append(entry)

    scored.sort(key=lambda item: (item["food_available"], item["utility"], -item["wait_minutes"]), reverse=True)
    best = scored[0]
    best["recommended"] = True
    available_waits = [item["wait_minutes"] for item in scored if item["food_available"]]
    if available_waits:
        min_wait = min(available_waits)
        for item in scored:
            item["is_fastest"] = bool(item["food_available"] and item["wait_minutes"] == min_wait)

    wait_display = int(round(best["wait_minutes"])) if round(best["wait_minutes"], 1).is_integer() else best["wait_minutes"]
    display_message = f"Best Counter for You: {best['name']}. Estimated Waiting Time: {wait_display} Minutes."
    if not best["food_available"]:
        explanation = f"Food is currently unavailable at {best['name']} (utility score 0/100)."
    else:
        explanation = (
            f"{best['name']} is currently optimal with a {best['queue_status'].lower()} queue "
            f"({best['queue_length']} waiting), {wait_display} min est. wait, food in stock, "
            f"and {best['utility']:.1f}/100 utility score."
        )
    return {
        "counter_id": best["id"],
        "counter_name": best["name"],
        "utility": best["utility"],
        "wait_minutes": best["wait_minutes"],
        "display_message": display_message,
        "reason": explanation,
        "weights": {k: round(v, 3) for k, v in w.items()},
        "ranked": scored,
    }
