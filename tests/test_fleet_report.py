from decimal import Decimal
from scripts.fleet_report import summarize


def test_fleet_metrics_exclude_canceled_and_incomplete_from_success():
    row = ("completed", "2026-01-01T04:30:01+03:30", "2026-01-01T01:00:02Z",
           "2026-01-01T01:00:05+00:00", 2, 2)
    result = summarize([row, row[:-1] + (1,), ("unknown", None, None, None, 1, 0),
                        ("canceled", None, None, None, 1, 0)], Decimal("0.50"))
    assert result["wait_p95_s"] == 1
    assert result["generation_p95_s"] == 3
    assert result["success_fraction"] == .3333
    assert result["known_cost_per_recorded_image"] == "0.25"
    assert summarize([row])["known_cost_per_recorded_image"] is None
    assert summarize([])["success_fraction"] is None
