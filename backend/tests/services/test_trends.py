from datetime import UTC, datetime, timedelta

from app.services import trends as tr

T0 = datetime(2026, 2, 1, tzinfo=UTC)


def rows(day_counts, neg=True, theme=None):
    out = []
    for day, n in day_counts.items():
        out += [
            tr.Row(
                theme,
                T0 + timedelta(days=day, hours=i),
                "negative" if neg else "neutral",
            )
            for i in range(n)
        ]
    return out


def W(c, n=0):
    return tr.Window(c, n)


def test_change_labels() -> None:
    assert tr.classify_change(W(0), W(3)) == "new"
    assert tr.classify_change(W(1), W(1)) == "too_little_data"
    assert tr.classify_change(W(3, 1), W(6, 3)) == "worsening"
    assert tr.classify_change(W(4, 1), W(4, 4)) == "worsening"  # sentiment got worse
    assert tr.classify_change(W(6), W(2)) == "improving"
    assert tr.classify_change(W(4), W(0)) == "quiet"
    assert tr.classify_change(W(4, 2), W(5, 2)) == "recurring"


def test_impact_uses_rates_and_never_claims_cause() -> None:
    data = rows({1: 3, 5: 3, 9: 2, 15: 1, 18: 0})  # 8 before day 14, 1 after
    rel = T0 + timedelta(days=14)
    im = tr.impact(data, rel, 14, T0, T0 + timedelta(days=20))
    assert im.verdict == "fewer_reports_after"
    assert im.after_days < 14 and "shorter" in im.note
    assert "not proof" in im.note


def test_impact_with_no_after_data() -> None:
    data = rows({1: 5})
    im = tr.impact(data, T0 + timedelta(days=10), 14, T0, T0 + timedelta(days=1))
    assert im.verdict == "no_data_after"


def test_buckets_cover_range() -> None:
    b = tr.buckets(rows({0: 2, 8: 1}), T0, T0 + timedelta(days=14), 7)
    assert [x["count"] for x in b] == [2, 1]
