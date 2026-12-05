from datetime import date, timedelta

BASE = "/api/v1/autonomy"
DAY = date(2026, 11, 20)


def t(id, amount, on, kind="merchant", mt="grocery", status="completed", cp="Shop"):
    from autonomy.wallet import Txn

    return Txn(id=id, user_id="baya", booked_on=on, amount=amount, kind=kind, counterparty=cp, merchant_type=mt,
               status=status, recurring=False)


def debrief(txns, day=DAY, today=date(2026, 11, 25)):
    from autonomy.spending.categorize import categorize
    from autonomy.spending.debrief import daily_debrief

    return daily_debrief([(x, categorize(x, {}, {})) for x in txns], day, today)


def week_of_small_spending():
    return [t(f"w{i}", -10000, DAY - timedelta(days=i)) for i in range(1, 8)] + \
        [t("old", -5000, DAY - timedelta(days=30))]


def codes(items):
    return [i["code"] for i in items]


def test_spike_fact_and_link():
    d = debrief(week_of_small_spending() + [t("big", -60000, DAY, mt="school_supplies")])
    assert "spike_vs_week" in codes(d["facts"])
    spike = next(f for f in d["facts"] if f["code"] == "spike_vs_week")
    assert spike["values"] == {"amount": "60.000 DT", "average": "10.000 DT"}
    assert d["learning_link"] == {"kind": "lesson", "target_id": "understanding_my_spending",
                                  "reason_code": "spending_spike"}
    assert d["suggestion"]["code"] == "review_category"


def test_income_day_links_scenario():
    d = debrief(week_of_small_spending() + [t("inc", 150000, DAY, kind="income", mt="farm_employer")])
    assert "income_received" in codes(d["facts"])
    assert d["learning_link"]["target_id"] == "first_harvest_income"


def test_duplicate_flagged_neutrally():
    d = debrief(week_of_small_spending() + [t("d1", -23500, DAY, cp="Épicerie"), t("d2", -23500, DAY, cp="Épicerie")])
    assert "possible_duplicate" in codes(d["facts"])
    text = " ".join(d["texts"]["fr"]).lower()
    assert not any(word in text for word in ("erreur de votre part", "mauvais", "gaspill"))
    assert d["learning_link"]["target_id"] == "protect_my_account"


def test_pending_and_no_activity():
    d = debrief(week_of_small_spending() + [t("p", -9000, DAY, status="pending")])
    assert next(f for f in d["facts"] if f["code"] == "pending_payments")["values"] == {"count": 1,
                                                                                       "amount": "9.000 DT"}
    quiet = debrief(week_of_small_spending(), day=DAY - timedelta(days=20))
    assert codes(quiet["facts"]) == ["no_activity"]


def test_today_marked_not_closed():
    d = debrief(week_of_small_spending(), day=DAY, today=DAY)
    assert "day_not_closed" in codes(d["missing"])


def test_no_history_missing_not_zero():
    d = debrief([])
    assert d["facts"] == [] and codes(d["missing"]) == ["no_history"]
    assert d["learning_link"] is None and d["texts"]["fr"] and d["texts"]["ar"]


def test_texts_fr_and_ar_present():
    d = debrief(week_of_small_spending() + [t("big", -60000, DAY)])
    assert len(d["texts"]["fr"]) == len(d["texts"]["ar"]) >= 2
    assert d["rule_version"] == "debrief-v1" and d["data_label"] == "simulated"


def test_debrief_endpoint(client, baya_headers):
    assert client.get(f"{BASE}/money/debrief", headers=baya_headers).status_code == 403
    client.post(f"{BASE}/consents", json={"scope": "aut.personalize.spending_summary"}, headers=baya_headers)
    body = client.get(f"{BASE}/money/debrief?date=2026-11-20", headers=baya_headers).json()
    assert body["date"] == "2026-11-20"
    assert client.get(f"{BASE}/money/debrief?date=nope", headers=baya_headers).status_code == 422
