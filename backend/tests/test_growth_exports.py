from services.export import report_markdown


def test_markdown_includes_every_growth_section() -> None:
    report = {
        "ticker": "TEST", "company_info": {"name": "Test"}, "prices": [],
        "source_information": {}, "agent_statuses": {}, "consolidated_report": "Report",
        "growth_analysis": {
            "availability": "available", "observations": [], "calculations": [],
            "trends": [{"frequency": "annual", "metric": "revenue", "status": "available", "trend": "increasing"}],
            "consistency": [], "volatility": [], "streaks": [], "acceleration": [],
            "divergence": [], "profitability_transitions": [], "seasonality": [],
            "limitations": [],
        },
    }
    markdown = report_markdown(report)
    for section in ("Annual and quarterly observations", "Calculations", "Trends", "Consistency", "Volatility", "Streaks", "Acceleration", "Divergence", "Profitability Transitions", "Seasonality"):
        assert f"### {section}" in markdown
    assert "annual revenue" in markdown


def test_unavailable_and_legacy_growth_exports_are_safe() -> None:
    base = {"ticker": "OLD", "company_info": {"name": "Old"}, "prices": [], "source_information": {}, "agent_statuses": {}, "consolidated_report": "Old"}
    assert "Financial Growth Analysis" in report_markdown({**base, "growth_analysis": {"availability": "unavailable", "limitations": ["No history"]}})
    assert "Unavailable." in report_markdown(base)
