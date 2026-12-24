"""Deterministic, period-aware financial growth analysis."""
import math
from datetime import date, datetime
from typing import Any

METRICS = ("revenue", "net_income", "operating_income", "diluted_eps", "basic_eps")

def _valid(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))

def _date(v: Any) -> date | None:
    if isinstance(v, datetime): return v.date()
    if isinstance(v, date): return v
    if isinstance(v, str):
        try: return date.fromisoformat(v[:10])
        except ValueError: pass
    return None

def _year(p: dict) -> int | None:
    for k in ("fiscal_year", "year"):
        if isinstance(p.get(k), int): return p[k]
    try: return int(str(p.get("reporting_period", ""))[:4])
    except ValueError: return None

def _quarter(p: dict) -> int | None:
    for k in ("fiscal_quarter", "quarter"):
        if isinstance(p.get(k), int) and 1 <= p[k] <= 4: return p[k]
    text = str(p.get("reporting_period", "")).upper()
    for q in range(1, 5):
        if f"Q{q}" in text: return q
    d = _date(p.get("reporting_period"))
    return ((d.month - 1) // 3 + 1) if d else None

def _metric(records: list[dict], name: str, frequency: str) -> list[dict]:
    records = sorted(records, key=lambda r: _date(r.get("reporting_date") or r.get("reporting_period")) or date.min)
    out = []
    for r in records:
        value = (r.get("metrics") or {}).get(name)
        out.append({"reporting_period": r.get("reporting_period"), "reporting_date": r.get("reporting_date", r.get("reporting_period")), "fiscal_year": r.get("fiscal_year", _year(r)), "fiscal_quarter": r.get("fiscal_quarter", _quarter(r)), "period_type": frequency, "metric": name, "value": value, "valid": _valid(value), "currency": r.get("currency"), "unit": (r.get("units") or {}).get(name, r.get("metric_unit", "currency")) if isinstance(r.get("units"), dict) else "currency", "provider": r.get("provider"), "retrieved_at": r.get("retrieved_at"), "evidence": [{"provider": r.get("provider"), "retrieved_at": r.get("retrieved_at"), "locator": name}]})
    return out

def _period_key(point: dict, frequency: str) -> tuple:
    return (point.get("fiscal_year"), point.get("fiscal_quarter") if frequency == "quarterly" else None)

def _deduplicate(points: list[dict], frequency: str) -> tuple[list[dict], list[str]]:
    """Keep the first source record for a fiscal period; retain a limitation.

    First-record-wins is deterministic and avoids silently summing or merging
    conflicting filings. Duplicate records remain visible in the limitation.
    """
    seen, kept, warnings = set(), [], []
    for point in points:
        key = _period_key(point, frequency)
        if key in seen:
            warnings.append(f"Duplicate {frequency} fiscal period {key[0]}{('-Q' + str(key[1])) if key[1] else ''}; first record retained.")
            continue
        seen.add(key); kept.append(point)
    return kept, warnings

def _transition(current: float, previous: float) -> str:
    if previous > 0 and current > 0: return "profit_to_profit"
    if previous > 0 and current < 0: return "profit_to_loss"
    if previous < 0 and current > 0: return "loss_to_profit"
    if previous < 0 and current < previous: return "loss_to_larger_loss"
    if previous < 0 and current > previous: return "loss_to_smaller_loss"
    if previous == 0 and current > 0: return "zero_to_profit"
    if previous == 0 and current < 0: return "zero_to_loss"
    return "no_meaningful_change"

def _consecutive(a: dict, b: dict) -> bool:
    return bool(a.get("fiscal_year") is not None and a.get("fiscal_quarter") and b.get("fiscal_year") is not None and b.get("fiscal_quarter") and (a["fiscal_year"] * 4 + a["fiscal_quarter"]) == (b["fiscal_year"] * 4 + b["fiscal_quarter"]) - 1)

def _growth(current: float, previous: float, kind: str) -> dict:
    out = {"status": "unavailable", "kind": kind, "current": current, "previous": previous, "value": None}
    if previous == 0: out["reason"] = "Starting value is zero; percentage growth is undefined."
    elif previous < 0 or current < 0: out["reason"] = "Negative values require transition analysis; percentage growth is not meaningful."
    else: out.update(status="available", value=(current / previous - 1) * 100, formula="(current / previous - 1) × 100")
    return out

def _calculations(points: list[dict], frequency: str) -> list[dict]:
    out = []
    for i, point in enumerate(points):
        if not _valid(point.get("value")):
            out.append({"metric": point["metric"], "kind": "observation", "status": "unavailable", "current_period": point.get("reporting_period"), "reason": "Observation is missing or not a finite number."})
            continue
        candidates = [(points[i-1], "yoy")] if frequency == "annual" and i else []
        if frequency == "quarterly":
            if i and _consecutive(points[i-1], point): candidates.append((points[i-1], "qoq"))
            y, q = point.get("fiscal_year"), point.get("fiscal_quarter")
            prior = next((p for p in points[:i] if p.get("fiscal_year") == y - 1 and p.get("fiscal_quarter") == q), None) if y and q else None
            if prior: candidates.append((prior, "yoy"))
        for prior, kind in candidates:
            if not _valid(prior.get("value")) or point.get("currency") != prior.get("currency") or point.get("unit") != prior.get("unit"):
                item = {"status": "unavailable", "reason": "Prior observation is invalid or currency/unit is incompatible."}
            elif float(point["value"]) == 0 or float(prior["value"]) < 0 or float(point["value"]) < 0:
                item = {"status": "unavailable", "reason": "Sign-changing or zero values require profitability transition analysis.", "transition": _transition(float(point["value"]), float(prior["value"]))}
            else: item = _growth(float(point["value"]), float(prior["value"]), kind)
            out.append({"metric": point["metric"], "current_period": point.get("reporting_period"), "previous_period": prior.get("reporting_period"), "currency": point.get("currency"), "unit": point.get("unit"), "evidence": point.get("evidence", []) + prior.get("evidence", []), **item})
    return out

def _cagr(points: list[dict]) -> dict:
    valid = [p for p in points if _valid(p.get("value"))]
    if len(valid) < 2: return {"status": "unavailable", "reason": "At least two valid observations are required."}
    start, end = valid[0], valid[-1]; sd, ed = _date(start.get("reporting_date")), _date(end.get("reporting_date"))
    years = ((ed - sd).days / 365.2425) if sd and ed else None
    if not years or years <= 0: return {"status": "unavailable", "reason": "Actual elapsed reporting time is unavailable."}
    if start.get("currency") != end.get("currency") or start.get("unit") != end.get("unit"): return {"status": "unavailable", "reason": "Currency or metric units are incompatible."}
    if start["value"] <= 0 or end["value"] <= 0: return {"status": "unavailable", "reason": "CAGR requires positive starting and ending values."}
    return {"status": "available", "value": ((float(end["value"])/float(start["value"])) ** (1/years)-1)*100, "start_period": start.get("reporting_period"), "end_period": end.get("reporting_period"), "start_value": start["value"], "end_value": end["value"], "years": years, "formula": "(ending / starting)^(1 / elapsed_years) - 1"}

def _trend(points: list[dict]) -> dict:
    vals = [p["value"] for p in points if _valid(p.get("value"))]
    if len(vals) < 2: return {"status": "unavailable", "trend": None, "reason": "At least two valid observations are required."}
    changes = [b-a for a,b in zip(vals, vals[1:])]
    trend = "increasing" if all(x > 0 for x in changes) else "decreasing" if all(x < 0 for x in changes) else "stable" if all(x == 0 for x in changes) else "volatile"
    return {"status": "available", "trend": trend, "supporting_periods": [p.get("reporting_period") for p in points], "excluded_periods": [p.get("reporting_period") for p in points if not _valid(p.get("value"))], "observation_count": len(vals), "formula": "direction of consecutive valid observations; gaps are not adjacent"}

def _quality(points: list[dict], frequency: str = "annual") -> dict:
    valid = [p for p in points if _valid(p.get("value"))]
    valid = [p for i, p in enumerate(valid) if i == 0 or (frequency == "annual" and p.get("fiscal_year") == valid[i-1].get("fiscal_year", 0) + 1) or (frequency == "quarterly" and _consecutive(valid[i-1], p))]
    if len(valid) < 3: return {"status": "unavailable", "reason": "At least three valid observations are required.", "observation_count": len(valid)}
    changes = [b - a for a, b in zip((p["value"] for p in valid), (p["value"] for p in valid[1:]))]
    positive = sum(c > 0 for c in changes)
    return {"status": "available", "observation_count": len(valid), "positive_change_ratio": positive / len(changes), "classification": "consistent_growth" if positive == len(changes) else "consistent_decline" if positive == 0 else "mixed"}

def _rates(points: list[dict]) -> list[float]:
    return [(b["value"] / a["value"] - 1) * 100 for a, b in zip(points, points[1:]) if _valid(a.get("value")) and _valid(b.get("value")) and a.get("currency") == b.get("currency") and a.get("unit") == b.get("unit") and a["value"] > 0 and b["value"] > 0]

def _quality_metrics(points: list[dict], frequency: str = "annual") -> tuple[dict, dict, dict]:
    # Invalid observations and fiscal gaps break adjacency. Do not bridge them.
    valid = [p for p in points if _valid(p.get("value"))]
    valid = [p for i, p in enumerate(valid) if i == 0 or (frequency == "annual" and p.get("fiscal_year") == valid[i-1].get("fiscal_year", 0) + 1) or (frequency == "quarterly" and _consecutive(valid[i-1], p))]
    if len(valid) < 3: return ({"status": "unavailable", "reason": "At least three valid observations are required."},) * 3
    rates = _rates(valid)
    if len(rates) < 2: return ({"status": "unavailable", "reason": "At least two comparable consecutive growth rates are required."},) * 3
    mean = sum(rates) / len(rates)
    volatility = math.sqrt(sum((r - mean) ** 2 for r in rates) / (len(rates) - 1))
    streak_type = "growth" if rates[-1] > 0 else "decline" if rates[-1] < 0 else "flat"
    count = 0
    for rate in reversed(rates):
        if (streak_type == "growth" and rate > 0) or (streak_type == "decline" and rate < 0) or (streak_type == "flat" and rate == 0): count += 1
        else: break
    changes = [b - a for a, b in zip(rates, rates[1:])]
    acceleration = "accelerating" if changes[-1] > 0 else "decelerating" if changes[-1] < 0 else "unchanged"
    return ({"status": "available", "value": volatility, "formula": "sample standard deviation of comparable period growth rates", "observation_count": len(rates) + 1}, {"status": "available", "type": streak_type, "length": count, "supporting_rates": rates[-count:]}, {"status": "available", "signal": acceleration, "latest_change_in_rate_pct_points": changes[-1], "formula": "latest growth rate minus preceding comparable growth rate"})

def analyze_growth(history: dict[str, Any] | None) -> dict[str, Any]:
    history = history or {}; result = {"availability": "unavailable", "observations": [], "calculations": [], "trends": [], "consistency": [], "volatility": [], "streaks": [], "acceleration": [], "divergence": [], "seasonality": [], "profitability_transitions": [], "limitations": []}
    metric_points = {}
    for frequency in ("annual", "quarterly"):
        for metric in METRICS:
            points = _metric(history.get(frequency, []) or [], metric, frequency)
            points, duplicate_warnings = _deduplicate(points, frequency)
            identities = [(p.get("fiscal_year"), p.get("fiscal_quarter") if frequency == "quarterly" else None) for p in points]
            result["limitations"].extend(f"{warning} ({metric})" for warning in duplicate_warnings)
            metric_points[(frequency, metric)] = points
            if any(_valid(p.get("value")) for p in points):
                result["observations"].extend(points); result["calculations"].extend(_calculations(points, frequency))
                if frequency == "annual": result["calculations"].append({"metric": metric, "kind": "cagr", **_cagr(points)})
                result["trends"].append({"frequency": frequency, "metric": metric, **_trend(points)})
                result["consistency"].append({"frequency": frequency, "metric": metric, **_quality(points, frequency)})
                volatility, streak, acceleration = _quality_metrics(points, frequency)
                result["volatility"].append({"frequency": frequency, "metric": metric, **volatility})
                result["streaks"].append({"frequency": frequency, "metric": metric, **streak})
                result["acceleration"].append({"frequency": frequency, "metric": metric, **acceleration})
    for frequency in ("annual", "quarterly"):
        for metric in ("net_income", "operating_income"):
            points = metric_points[(frequency, metric)]
            for previous, current in zip(points, points[1:]):
                if _valid(previous.get("value")) and _valid(current.get("value")):
                    adjacent = frequency == "annual" and current.get("fiscal_year") == previous.get("fiscal_year", 0) + 1
                    adjacent = adjacent or frequency == "quarterly" and _consecutive(previous, current)
                    if adjacent:
                        result["profitability_transitions"].append({"status": "available", "frequency": frequency, "metric": metric, "classification": _transition(float(current["value"]), float(previous["value"])), "previous_period": previous.get("reporting_period"), "current_period": current.get("reporting_period"), "evidence": previous.get("evidence", []) + current.get("evidence", [])})
    rev, earn = metric_points.get(("annual", "revenue"), []), metric_points.get(("annual", "net_income"), [])
    if rev and earn:
        rt, et = _trend(rev).get("trend"), _trend(earn).get("trend")
        result["divergence"].append({"status": "available", "classification": "divergent" if rt != et else "aligned", "revenue_trend": rt, "earnings_trend": et})
    for metric in METRICS:
        points = metric_points.get(("quarterly", metric), [])
        valid = [p for p in points if _valid(p.get("value"))]
        if len(valid) < 8: result["seasonality"].append({"metric": metric, "status": "unavailable", "reason": "At least eight valid quarterly observations are required."}); continue
        by_q = {q: [p["value"] for p in valid if p.get("fiscal_quarter") == q] for q in range(1, 5)}
        means = {q: sum(v) / len(v) for q, v in by_q.items() if len(v) >= 2}
        result["seasonality"].append({"metric": metric, "status": "available" if len(means) >= 2 else "unavailable", "classification": "seasonal" if len(means) >= 2 and max(means.values()) != min(means.values()) else "insufficient_comparable_quarters", "quarter_means": means, "minimum_observations": 8})
    if result["observations"]: result["availability"] = "available" if result["calculations"] else "partial"
    else: result["limitations"].append("No valid revenue or earnings observations were available.")
    return result
