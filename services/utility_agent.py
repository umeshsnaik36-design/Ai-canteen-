"""Utility-based queue selection agent. Higher utility (0-100) is better.

Transparent weighted formula (default weights sum to 1.00):
  utility = 0.45 * wait_score
          + 0.25 * queue_score
          + 0.15 * food_score
          + 0.10 * workload_score
          + 0.05 * preference_score

This is an explainable rule-based Utility-Based AI Agent, not a trained ML model.
"""

DEFAULT_WEIGHTS = {
    "wait": 0.45,
    "queue": 0.25,
    "food": 0.15,
    "workload": 0.10,
    "preference": 0.05,
}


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

        # Per-counter food availability override if supplied
        c_food_avail = c.get("food_available", food_available)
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

        utility = (
            w["wait"] * wait_score
            + w["queue"] * queue_score
            + w["food"] * food_score
            + w["workload"] * workload_score
            + w["preference"] * preference_score
        )

        entry = {
            "id": c["id"],
            "name": c.get("name", f"Counter {c['id']}"),
            "specialty": specialty or "All",
            "queue_length": q,
            "avg_service_minutes": round(service, 2),
            "max_capacity": max_cap,
            "wait_minutes": round(wait, 1),
            "workload_level": _workload_label(effective_load, max_cap),
            "food_available": bool(c_food_avail),
            "wait_score": round(wait_score, 1),
            "queue_score": round(queue_score, 1),
            "food_score": round(food_score, 1),
            "workload_score": round(workload_score, 1),
            "preference_score": round(preference_score, 1),
            "utility": round(utility, 2),
            "recommended": False,
        }
        scored.append(entry)

    scored.sort(key=lambda item: (item["utility"], -item["wait_minutes"]), reverse=True)
    best = scored[0]
    best["recommended"] = True

    reason = (
        f"{best['name']} scored highest ({best['utility']:.1f}/100) with an estimated "
        f"{best['wait_minutes']:.1f} min wait ({best['queue_length']} in queue, {best['workload_level'].lower()} workload)."
    )
    return {
        "counter_id": best["id"],
        "counter_name": best["name"],
        "utility": best["utility"],
        "wait_minutes": best["wait_minutes"],
        "reason": reason,
        "weights": {k: round(v, 3) for k, v in w.items()},
        "ranked": scored,
    }
