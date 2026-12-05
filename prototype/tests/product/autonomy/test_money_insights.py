from datetime import date

BASE = "/api/v1/autonomy"
TODAY = date(2026, 11, 20)


def t(id, amount, on, kind="merchant", mt="grocery", status="completed", refers_to=None, cp="Shop"):
    from autonomy.wallet import Txn

    return Txn(id=id, user_id="baya", booked_on=on, amount=amount, kind=kind, counterparty=cp, merchant_type=mt,
               status=status, recurring=False, refers_to=refers_to)


def rows(txns, everything=None):
    from autonomy.spending.categorize import categorize

    by_id = {x.id: x for x in (everything or txns)}
    return [(x, categorize(x, {}, by_id)) for x in txns]


HISTORY = [
    t("o1", 300000, date(2026, 10, 1), kind="income", mt="farm_employer"),
    t("o2", -100000, date(2026, 10, 5)),                                   # food, previous month
    t("n1", 200000, date(2026, 11, 2), kind="income", mt="farm_employer"),
    t("n2", -50000, date(2026, 11, 3)),                                    # food
    t("n3", -30000, date(2026, 11, 4), mt="transport"),                    # transport
    t("n4", -20000, date(2026, 11, 6), mt="pharmacy", status="pending"),   # pending: apart
    t("n5", -40000, date(2026, 11, 7), mt="hardware", status="failed"),    # failed: excluded
    t("n6", 10000, date(2026, 11, 8), kind="refund", refers_to="n2"),      # offsets food
]


def summary(period_start, period_end, prev_start, prev_end, history=HISTORY, today=TODAY):
    from autonomy.spending.insights import summarize

    cur = [x for x in history if period_start <= x.booked_on <= period_end]
    prev = [x for x in history if prev_start <= x.booked_on <= prev_end]
    first = min((x.booked_on for x in history), default=None)
    return summarize(rows(cur, history), period_start, period_end, today, rows(prev, history), first)


def nov():
    return summary(date(2026, 11, 1), date(2026, 11, 30), date(2026, 10, 1), date(2026, 10, 31))


def test_only_completed_counted_and_refund_offsets():
    s = nov()
    assert s["actual"]["inflow"] == "200.000"
    assert s["actual"]["outflow"] == "70.000"  # 50 + 30 - 10 refund
    assert s["actual"]["net"] == "130.000"
    cats = {c["category"]: c["outflow"] for c in s["actual"]["by_category"]}
    assert cats == {"food": "40.000", "transport": "30.000"}


def test_pending_separate_failed_excluded():
    s = nov()
    assert s["pending"] == {"count": 1, "outflow": "20.000"}
    assert s["failed_count"] == 1


def test_change_vs_previous():
    s = nov()
    assert s["change_vs_previous"]["outflow_delta"] == "-30.000"
    assert s["change_vs_previous"]["outflow_pct"] == -30
    top = {c["category"]: c["delta"] for c in s["change_vs_previous"]["top_changes"]}
    assert top == {"food": "-60.000", "transport": "30.000"}


def test_change_pct_null_when_previous_zero():
    s = summary(date(2026, 10, 1), date(2026, 10, 31), date(2026, 9, 1), date(2026, 9, 30))
    assert s["change_vs_previous"]["outflow_pct"] is None


def test_estimate_only_current_month_after_7_days():
    s = nov()
    assert s["estimate"]["month_end_outflow"] == "105.000"  # 70 / 20 days * 30
    early = summary(date(2026, 11, 1), date(2026, 11, 30), date(2026, 10, 1), date(2026, 10, 31),
                    today=date(2026, 11, 5))
    assert early["estimate"]["month_end_outflow"] is None
    past = summary(date(2026, 10, 1), date(2026, 10, 31), date(2026, 9, 1), date(2026, 9, 30))
    assert past["estimate"]["month_end_outflow"] is None
    assert s["labels"] == {"actual": "actual", "estimate": "estimate", "source": "simulated"}


def test_no_history_insufficient_not_zero():
    s = summary(date(2026, 11, 1), date(2026, 11, 30), date(2026, 10, 1), date(2026, 10, 31), history=[])
    assert s["actual"] is None
    assert s["coverage"]["insufficient_data"] is True
    assert s["estimate"]["month_end_outflow"] is None


def test_short_history_flagged():
    short = [t("x", -5000, date(2026, 11, 15))]
    s = summary(date(2026, 11, 1), date(2026, 11, 30), date(2026, 10, 1), date(2026, 10, 31), history=short)
    assert s["coverage"]["insufficient_data"] is True and s["actual"]["outflow"] == "5.000"


def test_week_boundaries_monday():
    from autonomy.spending.service import period_bounds

    assert period_bounds("week", 0, date(2026, 12, 5)) == (date(2026, 11, 30), date(2026, 12, 6))
    assert period_bounds("week", 1, date(2026, 12, 5)) == (date(2026, 11, 23), date(2026, 11, 29))
    assert period_bounds("month", 1, date(2026, 1, 15)) == (date(2025, 12, 1), date(2025, 12, 31))


def test_summary_endpoint(client, baya_headers):
    assert client.get(f"{BASE}/money/summary", headers=baya_headers).status_code == 403
    client.post(f"{BASE}/consents", json={"scope": "aut.personalize.spending_summary"}, headers=baya_headers)
    body = client.get(f"{BASE}/money/summary?period=week", headers=baya_headers).json()
    assert body["period"]["kind"] == "week" and body["data_label"] == "simulated"
    assert body["rule_version"] == "insights-v1"
