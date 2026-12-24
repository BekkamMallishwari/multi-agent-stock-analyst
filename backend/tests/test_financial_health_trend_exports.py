from services.export import report_markdown, report_pdf

BASE = {"ticker": "TEST", "company_info": {}, "prices": [], "financial_health": {"score": 60, "availability": "partial", "coverage_pct": 60, "minimum_coverage_pct": 50, "dimensions": [], "limitations": [], "trend_analysis": {"availability": "available", "trends": [{"metric": "Revenue", "frequency": "annual", "classification": "Improving", "periods": ["2022", "2023", "2024"], "values": [1, 2, 3], "formula": "chronological observations", "limitations": ["No benchmark"]}, {"metric": "Net income", "frequency": "annual", "classification": "Deteriorating", "periods": ["2022", "2023", "2024"], "values": [3, 2, 1], "formula": "chronological observations", "limitations": ["Negative values retained"]}, {"metric": "EPS", "frequency": "annual", "classification": "Stable", "periods": ["2022", "2023", "2024"], "values": [1, 1, 1], "formula": "chronological observations", "limitations": ["Insufficient benchmark"]}], "missing_period_gaps": ["annual: gap between 2022 and 2024"], "limitations": []}}, "source_information": {}, "agent_statuses": {}}

def test_pdf_preserves_trend_details_and_legacy_is_safe():
    markdown = report_markdown(BASE)
    assert "Improving" in markdown and "Deteriorating" in markdown and "Stable" in markdown
    assert "2022" in markdown and "annual: gap" in markdown and "No benchmark" in markdown
    assert b"Improving" in report_pdf(BASE)
    legacy = dict(BASE); legacy.pop("financial_health")
    assert report_pdf(legacy).startswith(b"%PDF-1.4")
