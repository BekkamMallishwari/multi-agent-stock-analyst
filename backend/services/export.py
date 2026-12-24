from typing import Any


def export_payload(report_record: Any) -> dict[str, Any]:
    """Combine the legacy response with persisted structured research metadata."""

    payload = dict(report_record.response_json or {})
    task = report_record.research_task
    payload["structured_findings"] = []
    for agent_result in task.agent_results:
        for finding in agent_result.findings:
            payload["structured_findings"].append({
                "id": finding.stable_id,
                "agent_name": agent_result.agent_name,
                "claim": finding.claim,
                "kind": finding.kind,
                "value": finding.value_json,
                "unit": finding.unit,
                "interpretation": finding.interpretation,
                "confidence": finding.confidence_json,
                "limitations": finding.limitations or [],
                "uncertainty": finding.uncertainty_json,
                "evidence": [{
                    "id": reference.stable_id,
                    "url": reference.url,
                    "provider": reference.provider,
                    "retrieved_at": reference.retrieved_at,
                    "locator": reference.locator,
                } for reference in finding.evidence_references],
            })
    coordination = task.cross_agent_analysis
    payload["cross_agent_analysis"] = {
        "agreements": coordination.agreements or [],
        "disagreements": coordination.disagreements or [],
        "compatible_signals": coordination.compatible_signals or [],
        "unresolved_signals": coordination.unresolved_signals or [],
    } if coordination else {}
    payload["structured_failures"] = [
        {"agent_name": item.agent_name, "status": item.status, "attempts": item.attempts, **(item.failure_details or {})}
        for item in task.agent_results if item.failure_details
    ]
    payload["report_generation"] = {
        "status": report_record.validation_status,
        "warnings": report_record.validation_warnings or [],
        **(report_record.validation_metadata or {}),
    }
    payload["dcf_valuation"] = report_record.dcf_json
    payload["comparable_valuation"] = report_record.comparable_json
    return payload


def _value(value: Any) -> str:
    return "Unavailable" if value is None else str(value)


def report_markdown(report: dict[str, Any]) -> str:
    company = report.get("company_info", {})
    source = report.get("source_information", {})
    fundamentals = report.get("fundamental_analysis")
    technical = report.get("technical_analysis")
    news = report.get("news_and_sentiment")
    risk = report.get("risk_analysis")
    growth = report.get("growth_analysis")
    health = report.get("financial_health")
    prices = [item for item in report.get("prices", []) if item.get("close") is not None]
    latest = prices[-1] if prices else None
    lines = [
        f"# Stock Research Report: {report.get('ticker', 'Unavailable')}",
        "", "## Company information", f"- Name: {_value(company.get('name'))}",
        f"- Ticker: {_value(company.get('ticker'))}", f"- Exchange: {_value(company.get('exchange'))}",
        f"- Sector: {_value(company.get('sector'))}", f"- Industry: {_value(company.get('industry'))}",
        f"- Currency: {_value(company.get('currency'))}", f"- Latest available close: {_value(latest.get('close') if latest else None)}",
        "", "## Fundamental analysis",
    ]
    if fundamentals:
        lines += [f"- Availability: {fundamentals.get('availability', 'Unavailable')}" ]
        lines += [f"- {key}: {value}" for key, value in fundamentals.get("metrics", {}).items()]
        lines += ["", "Missing information:"] + [f"- {item}" for item in fundamentals.get("missing_information", [])]
        lines += ["", "Observations:"] + [f"- {item}" for item in fundamentals.get("observations", [])]
    else: lines.append("Unavailable.")
    lines += ["", "## Financial Health Score"]
    if health:
        lines += [f"- Score: {_value(health.get('score'))} / 100", f"- Availability: {_value(health.get('availability'))}", f"- Coverage: {_value(health.get('coverage_pct'))}%", f"- Minimum coverage requirement: {_value(health.get('minimum_coverage_pct'))}%"]
        trend = health.get("trend_analysis", {})
        lines += ["", "### Historical financial trends", f"- Availability: {_value(trend.get('availability'))}"]
        for item in trend.get("trends", []):
            lines.append(f"- {_value(item.get('metric'))} ({_value(item.get('frequency'))}): {_value(item.get('classification'))}; periods {_value(', '.join(str(x) for x in item.get('periods', [])))}; values {_value(item.get('values'))}; formula {_value(item.get('formula'))}; limitation {_value('; '.join(item.get('limitations', [])))}")
        lines += [f"- Gap: {gap}" for gap in trend.get("missing_period_gaps", [])]
        for dimension in health.get("dimensions", []):
            lines.append(f"- {dimension.get('name')}: weight {_value(dimension.get('weight'))}; score {_value(dimension.get('score'))}; availability {_value(dimension.get('availability'))}")
            for component in dimension.get("components", []):
                lines.append(f"  - {_value(component.get('name'))}: {_value(component.get('classification'))}; formula {_value(component.get('formula'))}; reason {_value(component.get('reason'))}")
                for item in component.get("inputs", []): lines.append(f"    - {_value(item.get('metric'))}: {_value(item.get('value'))}; classification {_value(item.get('classification'))}; formula {_value(item.get('formula'))}; limitation {_value(item.get('limitation'))}")
        lines += [f"- Reason: {item}" for item in health.get("reasons", [])] + [f"- Limitation: {item}" for item in health.get("limitations", [])]
    else: lines.append("Unavailable; this report predates Financial Health scoring.")
    lines += ["", "## Financial Growth Analysis"]
    if growth:
        lines.append(f"- Availability: {_value(growth.get('availability'))}")
        lines += ["", "### Annual and quarterly observations", "| Period | Frequency | Metric | Value | Currency |", "|---|---|---|---:|---|"]
        for item in growth.get("observations", []):
            lines.append(f"| {_value(item.get('reporting_period'))} | {_value(item.get('period_type'))} | {_value(item.get('metric'))} | {_value(item.get('value') if item.get('valid', True) else None)} | {_value(item.get('currency'))} |")
        lines += ["", "### Calculations", "| Metric | Kind | Status | Value | Reason |", "|---|---|---|---:|---|"]
        for item in growth.get("calculations", []):
            lines.append(f"| {_value(item.get('metric'))} | {_value(item.get('kind'))} | {_value(item.get('status'))} | {_value(item.get('value'))} | {_value(item.get('reason'))} |")
        for heading in ("trends", "consistency", "volatility", "streaks", "acceleration", "divergence", "profitability_transitions", "seasonality"):
            lines += ["", f"### {heading.replace('_', ' ').title()}"]
            for item in growth.get(heading, []): lines.append(f"- {_value(item.get('frequency'))} {_value(item.get('metric'))}: status {_value(item.get('status'))}; trend {_value(item.get('trend'))}; classification {_value(item.get('classification'))}; signal {_value(item.get('signal'))}; value {_value(item.get('value'))}; reason {_value(item.get('reason'))}")
        for item in growth.get("limitations", []): lines.append(f"- Limitation: {item}")
    else: lines.append("Unavailable.")
    lines += ["", "## Technical indicators"]
    if technical:
        lines += [f"- Availability: {technical.get('availability', 'Unavailable')}"]
        lines += [f"- {key}: {value}" for key, value in technical.get("calculated_indicators", {}).items()]
        lines += [f"- Interpretation: {_value(technical.get('interpretation'))}"]
    else: lines.append("Unavailable.")
    lines += ["", "## News and sentiment"]
    if news:
        lines += [f"- Availability: {news.get('availability', 'Unavailable')}", f"- Method: {_value(news.get('method'))}"]
        for article in news.get("articles", []): lines += [f"- {article.get('title', 'Unavailable')} — {article.get('sentiment', 'unknown')} ({_value(article.get('url'))})"]
    else: lines.append("Unavailable.")
    lines += ["", "## Risk analysis"]
    if risk:
        lines += [f"- Availability: {risk.get('availability', 'Unavailable')}", f"- Annualized volatility: {_value(risk.get('annualized_volatility_pct'))}", f"- Maximum drawdown: {_value(risk.get('maximum_drawdown_pct'))}"]
        for heading in ("risk_factors", "uncertainty", "conflicting_findings"):
            lines += [f"", heading.replace("_", " ").title() + ":"] + [f"- {item}" for item in risk.get(heading, [])]
    else: lines.append("Unavailable.")
    lines += ["", "## AI-generated summary", _value(report.get("ai_summary") or report.get("consolidated_report")), "", "## Agent execution statuses"]
    lines += [f"- {name}: {status.get('status', 'Unavailable')} ({status.get('attempts', 0)} attempts)" for name, status in report.get("agent_statuses", {}).items()]
    lines += ["", "## Sources and retrieval", f"- Provider: {_value(source.get('provider'))}", f"- Retrieved at: {_value(source.get('retrieved_at'))}"]
    lines += [f"- {_value(url)}" for url in source.get("source_urls", [])]
    lines += ["", "## Warnings and limitations"] + [f"- {item}" for item in source.get("warnings", [])]
    findings = report.get("structured_findings", [])
    lines += ["", "## Structured agent findings"]
    if findings:
        for finding in findings:
            lines += [f"### {finding.get('agent_name', 'Unknown agent')}: {finding.get('id', 'Unknown finding')}", f"- Claim: {_value(finding.get('claim'))}", f"- Kind: {_value(finding.get('kind'))}", f"- Value: {_value(finding.get('value'))}"]
            if finding.get("unit"): lines.append(f"- Unit: {finding['unit']}")
            if finding.get("interpretation"): lines.append(f"- Interpretation: {finding['interpretation']}")
            for item in finding.get("limitations") or []: lines.append(f"- Limitation: {item}")
            for item in finding.get("uncertainty", {}).get("reasons", []) if isinstance(finding.get("uncertainty"), dict) else []: lines.append(f"- Uncertainty: {item}")
            evidence = finding.get("evidence", [])
            lines.append("- Evidence:")
            lines += [f"  - {item.get('id', 'Unknown evidence')}: {_value(item.get('url'))} (retrieved {_value(item.get('retrieved_at'))})" for item in evidence] or ["  - Unavailable."]
    else:
        lines.append("Structured findings unavailable for this report.")
    coordination = report.get("cross_agent_analysis", {})
    for key, title in (("agreements", "Cross-agent agreements"), ("disagreements", "Cross-agent disagreements"), ("compatible_signals", "Compatible signals"), ("unresolved_signals", "Unresolved signals")):
        lines += ["", f"## {title}"]
        items = coordination.get(key, []) if isinstance(coordination, dict) else []
        lines += [f"- {item.get('explanation') or item.get('reason') or item}" for item in items] or ["- None recorded or unavailable."]
    lines += ["", "## Agent failures"]
    failures = report.get("structured_failures", [])
    lines += [f"- {item.get('agent_name')}: {item.get('category', 'Unavailable')} after {item.get('attempts', 0)} attempt(s): {_value(item.get('message'))}" for item in failures] or ["- None recorded."]
    generation = report.get("report_generation", {})
    lines += ["", "## Gemini validation"]
    lines.append(f"- Status: {_value(generation.get('status'))}")
    lines += [f"- Warning: {item}" for item in generation.get("warnings", [])]
    dcf = report.get("dcf_valuation")
    if dcf:
        lines += ["", "## DCF valuation"]
        lines.append(f"- Status: {_value(dcf.get('status'))}")
        lines.append(f"- Currency: {_value(dcf.get('currency'))}")
        for name, calculation in (dcf.get("calculations") or {}).items():
            if isinstance(calculation, dict):
                lines.append(f"- {name.replace('_', ' ').title()}: {_value(calculation.get('value'))} ({_value(calculation.get('formula'))})")
        lines.append("- Forecast cash flows:")
        for item in dcf.get("forecast", []): lines.append(f"  - Year {item.get('year')}: FCF {_value(item.get('unlevered_fcf'))}; PV {_value(item.get('present_value'))}")
        sensitivity = dcf.get("sensitivity")
        if sensitivity:
            lines += ["", "### DCF sensitivity analysis", f"- Base case WACC: {_value(sensitivity.get('base_case', {}).get('wacc'))}", f"- Base case terminal growth: {_value(sensitivity.get('base_case', {}).get('terminal_growth_rate'))}"]
            for row in sensitivity.get("matrix", []):
                lines += [f"- {cell.get('wacc')} / {cell.get('terminal_growth_rate')}: {cell.get('status')}; EV {_value(cell.get('enterprise_value'))}; per share {_value(cell.get('intrinsic_value_per_share'))}" for cell in row]
        lines += [f"- Limitation: {item}" for item in dcf.get("limitations", [])]
    comparable = report.get("comparable_valuation")
    lines += ["", "## Comparable company valuation"]
    if not comparable:
        lines.append("Unavailable; no comparable valuation was requested or persisted.")
    else:
        lines.append(f"- Status: {_value(comparable.get('status'))}")
        target = comparable.get("target") or {}
        lines.append(f"- Target: {_value(target.get('ticker'))} — {_value(target.get('name'))}")
        peers = comparable.get("peers") or []
        lines.append("- Selected peers:")
        lines += [f"  - {_value((peer.get('company') or {}).get('ticker'))} — {_value((peer.get('company') or {}).get('name'))} ({_value((peer.get('company') or {}).get('currency'))})" for peer in peers] or ["  - None available."]
        lines.append("- Peer statistics:")
        for item in comparable.get("statistics") or []:
            lines.append(f"  - {item.get('metric_name')}: status {_value(item.get('status'))}; count {_value(item.get('observation_count'))}; Q1 {_value(item.get('first_quartile'))}; median {_value(item.get('median'))}; Q3 {_value(item.get('third_quartile'))}; basis {_value(item.get('valuation_basis'))}; currency {_value(item.get('currency'))}; period {_value(item.get('reporting_period'))}")
            for peer_id, value in (item.get("outlier_values") or {}).items():
                lines.append(f"    - Outlier preserved: {peer_id} = {value}")
            for peer_id in item.get("excluded_peers") or []:
                lines.append(f"    - Excluded peer: {peer_id}")
        lines.append("- Implied valuation ranges:")
        for item in comparable.get("implied_valuations") or []:
            lines.append(f"  - {item.get('metric_name')}: status {_value(item.get('status'))}; lower {_value(item.get('lower_value'))}; central {_value(item.get('central_value'))}; upper {_value(item.get('upper_value'))}; per share {_value(item.get('central_value_per_share'))}; basis {_value(item.get('valuation_basis'))}; currency {_value(item.get('currency'))}; period {_value(item.get('reporting_period'))}")
            lines.append(f"    - Formula: {_value(item.get('formula'))}")
            for evidence in item.get("evidence") or []:
                lines.append(f"    - Evidence: {_value(evidence.get('url'))} (retrieved {_value(evidence.get('retrieved_at'))})")
        lines.append("- Compatibility exclusions:")
        lines += [f"  - {item.get('peer_ticker', 'Unknown peer')} / {item.get('metric_name', 'Unknown metric')}: {', '.join(item.get('reasons') or [])}" for item in comparable.get("compatibility_exclusions") or []] or ["  - None recorded."]
        lines.append("- Retrieval failures:")
        lines += [f"  - {item.get('ticker')}: {item.get('message', 'Unavailable')}" for item in comparable.get("retrieval_failures") or []] or ["  - None recorded."]
        lines += [f"- Limitation: {item}" for item in comparable.get("limitations") or []]
        lines.append("- Relative valuation indications are not guaranteed fair values or investment recommendations.")
    lines += ["- Missing values are reported as unavailable; no values were invented or recalculated for export."]
    return "\n".join(lines) + "\n"


def report_pdf(report: dict[str, Any]) -> bytes:
    # Minimal dependency-free PDF: wrapped text, headings, and numbered pages.
    text = report_markdown(report).replace("# ", "").replace("## ", "").replace("**", "")
    raw_lines = text.splitlines()
    lines: list[str] = []
    for raw in raw_lines:
        words = raw.split()
        current = ""
        for word in words:
            if len(current) + len(word) + 1 > 92:
                lines.append(current); current = word
            else: current = f"{current} {word}".strip()
        lines.append(current)
    pages = [lines[index:index + 48] for index in range(0, len(lines), 48)] or [[]]
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    page_ids = [4 + index * 2 for index in range(len(pages))]
    objects.append((f"<< /Type /Pages /Kids [{' '.join(f'{item} 0 R' for item in page_ids)}] /Count {len(pages)} >>").encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for page_number, page_lines in enumerate(pages, 1):
        content = ["BT", "/F1 10 Tf", "50 770 Td"]
        for line in page_lines:
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            content += [f"({escaped}) Tj", "0 -15 Td"]
        content += [f"(Page {page_number} of {len(pages)}) Tj", "ET"]
        stream = "\n".join(content).encode()
        objects.append(f"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 3 0 R >> >> /MediaBox [0 0 612 792] /Contents {5 + (page_number - 1) * 2} 0 R >>".encode())
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(output)); output += f"{number} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(output); output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    output += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    output += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return bytes(output)
