from typing import Any


def _value(value: Any) -> str:
    return "Unavailable" if value is None else str(value)


def report_markdown(report: dict[str, Any]) -> str:
    company = report.get("company_info", {})
    source = report.get("source_information", {})
    fundamentals = report.get("fundamental_analysis")
    technical = report.get("technical_analysis")
    news = report.get("news_and_sentiment")
    risk = report.get("risk_analysis")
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
