"""Deterministic financial-health scoring."""
import math
from typing import Any

DIMENSION_WEIGHTS = {"Profitability": .30, "Liquidity": .20, "Leverage and solvency": .20, "Operational efficiency": .15, "Financial stability": .15}
GROUPS = {"Profitability": ["Gross profit margin", "Operating profit margin", "Net profit margin", "Return on equity (ROE)", "Return on assets (ROA)"], "Liquidity": ["Current ratio", "Quick ratio", "Cash-to-current-liabilities ratio"], "Leverage and solvency": ["Debt-to-equity ratio", "Interest coverage ratio", "Cash-to-debt ratio", "Net debt", "Cash-flow-to-debt ratio"], "Operational efficiency": ["Asset turnover", "Inventory turnover"], "Financial stability": ["Operating cash flow", "Free cash flow"]}
_NEGATIVE_IS_BAD = {"Net debt", "Debt-to-equity ratio"}
_HISTORY_METRICS = {"revenue": "Revenue", "net_income": "Net income", "operating_income": "Operating income", "operating_cash_flow": "Operating cash flow", "total_debt": "Total debt", "current_assets": "Current assets", "current_liabilities": "Current liabilities", "diluted_eps": "Diluted EPS"}
_TREND_GROUPS = {"income": {"Revenue", "Net income", "Operating income", "Diluted EPS"}, "cash_flow": {"Operating cash flow"}, "balance_sheet": {"Total debt", "Current assets", "Current liabilities"}}

def _valid(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))

def _score(value: float, metric: str) -> float:
    signed = -value if metric in _NEGATIVE_IS_BAD else value
    return max(0.0, min(100.0, 50.0 + 50.0 * signed / (abs(signed) + 1.0)))

def _historical_trends(history: Any) -> dict:
    """Analyze chronological same-frequency observations; never fills gaps."""
    records = []
    if isinstance(history, dict):
        for frequency in ("annual", "quarterly"):
            for item in history.get(frequency, []) or []:
                if isinstance(item, dict): records.append((frequency, item))
    results, gaps, periods_seen = [], [], []
    for frequency in ("annual", "quarterly"):
        rows = [item for freq, item in records if freq == frequency]
        rows.sort(key=lambda item: str(item.get("reporting_period", "")))
        labels = [str(item.get("reporting_period")) for item in rows if item.get("reporting_period")]
        periods_seen.extend(labels)
        for left, right in zip(labels, labels[1:]):
            try:
                if frequency == "annual" and int(right[:4]) - int(left[:4]) > 1: gaps.append(f"{frequency}: gap between {left} and {right}")
                if frequency == "quarterly" and len(left) >= 7 and len(right) >= 7:
                    delta = (int(right[:4]) * 4 + int(right[5:7].replace("Q", ""))) - (int(left[:4]) * 4 + int(left[5:7].replace("Q", "")))
                    if delta > 1: gaps.append(f"{frequency}: gap between {left} and {right}")
            except (ValueError, IndexError): gaps.append(f"{frequency}: irregular periods {left}, {right}")
        for key, label in _HISTORY_METRICS.items():
            observations = [(item.get("reporting_period"), item.get("metrics", {}).get(key)) for item in rows]
            observations = [(period, value) for period, value in observations if _valid(value)]
            if len(observations) < 3: continue
            changes = [observations[i][1] - observations[i - 1][1] for i in range(1, len(observations))]
            signs = [1 if change > 0 else -1 if change < 0 else 0 for change in changes]
            if all(sign == 0 for sign in signs): classification = "Stable"
            elif all(sign >= 0 for sign in signs): classification = "Improving"
            elif all(sign <= 0 for sign in signs): classification = "Deteriorating"
            else: classification = "Mixed / unstable"
            results.append({"metric": label, "frequency": frequency, "classification": classification, "trend_score": None, "periods": [period for period, _ in observations], "values": [value for _, value in observations], "formula": "chronological sign of successive valid observations; no missing period is imputed", "reason": "Classification is based only on actual same-frequency observations.", "limitations": ["Trend direction does not imply financial health; current condition is scored separately."]})
    grouped = [{"name": name, "metrics": sorted(group), "reason": "Correlated metrics are reported together and are not added to the current-condition score."} for name, group in _TREND_GROUPS.items() if any(item["metric"] in group for item in results)]
    return {"availability": "available" if results else "unavailable", "trends": results, "correlated_groups": grouped, "missing_period_gaps": gaps, "periods": periods_seen, "limitations": [] if results else ["At least three valid observations in one frequency are required for a historical trend."]}

def calculate_financial_health(fundamental_analysis=None, financial_history=None, growth_analysis=None, risk_analysis=None) -> dict:
    source = fundamental_analysis or {}; metrics = source.get("metrics", {}) if isinstance(source, dict) else getattr(source, "metrics", {}); details = source.get("calculation_details", {}) if isinstance(source, dict) else {}; findings = {x.get("claim"): x for x in source.get("findings", [])} if isinstance(source, dict) else {}; dimensions = []
    for name, members in GROUPS.items():
        inputs, scores = [], []
        for metric in members:
            value = metrics.get(metric); available = _valid(value); classification = "Unavailable" if not available else ("Positive" if (value <= 0 if metric in _NEGATIVE_IS_BAD else value > 0) else "Negative"); current = _score(float(value), metric) if available else None
            if current is not None: scores.append(current)
            detail = details.get(metric, {}); finding = findings.get(metric, {})
            inputs.append({"metric": metric, "value": float(value) if available else None, "unit": detail.get("unit"), "period": source.get("reporting_periods", {}).get(metric), "formula": detail.get("formula"), "classification": classification, "evidence": finding.get("evidence", []), "limitation": None if available else detail.get("limitation", "Validated source inputs were unavailable.")})
        dim = sum(scores) / len(scores) if scores else None; component = {"name": "Observed metrics", "score": dim, "contribution": dim * DIMENSION_WEIGHTS[name] / 100 if dim is not None else None, "classification": "Available" if dim is not None else "Unavailable", "inputs": inputs, "formula": "mean of eligible metric scores; score = 50 + 50 × signed value/(|signed value|+1)", "reason": "Company observations were transformed without an invented benchmark." if scores else "No validated metrics available.", "evidence": [e for i in inputs for e in i["evidence"]], "limitations": [] if scores else ["Dimension unavailable."]}
        dimensions.append({"name": name, "weight": DIMENSION_WEIGHTS[name], "score": dim, "availability": "available" if dim is not None else "unavailable", "components": [component], "limitations": [] if scores else ["Dimension unavailable."]})
    eligible = [d for d in dimensions if d["score"] is not None]; coverage = sum(d["weight"] for d in eligible) * 100; score = sum(d["score"] * d["weight"] for d in eligible) / sum(d["weight"] for d in eligible) if eligible else None; availability = "available" if len(eligible) == 5 else "partial" if len(eligible) >= 3 and coverage >= 50 else "unavailable"
    trend_analysis = _historical_trends(financial_history)
    return {"availability": availability, "score": round(score, 2) if score is not None else None, "coverage_pct": round(coverage, 2), "minimum_coverage_pct": 50, "minimum_dimensions": 3, "dimension_weights": DIMENSION_WEIGHTS, "dimensions": dimensions, "metric_inputs": [i for d in dimensions for i in d["components"][0]["inputs"]], "trend_analysis": trend_analysis, "reasons": [] if score is not None else ["At least three dimensions and 50% weighted coverage are required."], "limitations": ["Current-condition score; not an industry ranking or investment recommendation.", "Historical trend analysis is distinct and does not improve a weak current condition."], "methodology": "Current condition uses validated metric observations. Historical trends use chronological, same-frequency observations only; missing periods and values remain unavailable and trends are not included in the current-condition score."}
