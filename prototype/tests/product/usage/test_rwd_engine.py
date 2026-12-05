"""Rewards: verified behavior only, no double issuance, no reward for spending more."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from rewards import evaluate_transaction, record_behavior


def test_first_payment_once_and_amount_independent(u):
    r = evaluate_transaction(u.txn(amount=Decimal("1.000")))
    assert r.status == "processed" and [g.rule_code for g in r.granted] == ["first_digital_payment"]
    assert r.points_total == 50
    big = evaluate_transaction(u.txn(amount=Decimal("900.000")))
    assert big.status == "not_eligible" and big.points_total == 50  # spending more earns nothing


def test_replayed_event_never_double_issues(u):
    ev = u.txn(txn_type="bill_payment")
    first = evaluate_transaction(ev)
    assert {g.rule_code for g in first.granted} == {"first_digital_payment", "first_bill_payment"}
    assert evaluate_transaction(ev).status == "duplicate"
    # same txn re-sent with a NEW event id (e.g. adapter restart): unique (user, rule, source) holds
    again = evaluate_transaction(ev.model_copy(update={"event_id": "other-id"}))
    assert again.granted == [] and again.points_total == 80


def test_failed_pending_and_credit_are_not_rewarded(u):
    for kw in ({"status": "failed"}, {"status": "pending"}, {"direction": "credit", "txn_type": "deposit"}):
        assert evaluate_transaction(u.txn(**kw)).status == "not_eligible"


def test_reversal_takes_points_back_and_rule_can_be_earned_again(client, u):
    ev = u.txn()
    evaluate_transaction(ev)
    rev = evaluate_transaction(u.txn(txn_id=ev.txn_id, status="reversed"))
    assert rev.status == "processed" and rev.granted[0].points == -50 and rev.points_total == 0
    hist = client.get("/api/v1/rewards/history", headers=u.h["baya"]).json()["items"]
    assert hist[0]["reverses_entry_id"] == hist[1]["id"] and "annulée" in hist[0]["explanation"]
    assert evaluate_transaction(u.txn()).points_total == 50  # a later real payment earns it again


def test_weekly_savings_cap(u):
    assert record_behavior(u.behavior("savings_contribution")).points_total == 15
    assert record_behavior(u.behavior("savings_contribution")).status == "not_eligible"  # same week
    nxt = record_behavior(u.behavior("savings_contribution", when=u.when + timedelta(days=7)))
    assert nxt.points_total == 30
    # A savings deposit txn in the same week as a behavior event doesn't double count
    assert evaluate_transaction(u.txn(txn_type="savings_deposit", direction="credit")).status == "not_eligible"


def test_learning_per_lesson_and_weekly_max(u):
    pts = [record_behavior(u.behavior("learning_completed", ref=f"lesson-{i}")).points_total for i in range(4)]
    assert pts == [10, 20, 30, 30]  # max 3 per week
    assert record_behavior(u.behavior("learning_completed", ref="lesson-0",
                                      when=u.when + timedelta(days=7))).status == "not_eligible"  # same lesson
    assert record_behavior(u.behavior("learning_completed")).status == "not_eligible"  # no lesson id


def test_consent_to_data_sharing_is_never_rewarded(u):
    assert record_behavior(u.behavior("security_feature_enabled", ref="security_signals_consent")).status == "not_eligible"
    ok = record_behavior(u.behavior("security_feature_enabled", ref="lock_screen_privacy"))
    assert ok.points_total == 20
    assert record_behavior(u.behavior("security_feature_enabled", ref="lock_screen_privacy")).status == "not_eligible"


def test_opt_out_stops_rewards(client, u):
    client.post("/api/v1/rewards/preferences", headers=u.h["baya"], json={"enabled": False})
    assert evaluate_transaction(u.txn()).status == "disabled"
    s = client.get("/api/v1/rewards", headers=u.h["baya"]).json()
    assert s["points"] == 0 and s["enabled"] is False


def test_levels_follow_variety_of_habits_not_points(client, u):
    s = client.get("/api/v1/rewards", headers=u.h["baya"]).json()
    assert s["level"] == "beginner" and s["points"] == 0 and "Encore 2" in s["next_level_hint"]
    for i in range(3):  # lots of points from ONE family don't level you up
        record_behavior(u.behavior("learning_completed", ref=f"l{i}"))
    assert client.get("/api/v1/rewards", headers=u.h["baya"]).json()["level"] == "beginner"
    evaluate_transaction(u.txn())
    record_behavior(u.behavior("savings_contribution"))
    s = client.get("/api/v1/rewards", headers=u.h["baya"]).json()
    assert s["level"] == "smart_user" and set(s["families_achieved"]) == {"payments", "learning", "saving"}
    assert {b["code"] for b in s["badges"]} == {"learning_completed", "first_digital_payment", "savings_week"}
    client.post("/api/v1/rewards/preferences", headers=u.h["baya"], json={"show_level": False})
    assert client.get("/api/v1/rewards", headers=u.h["baya"]).json()["level"] is None


def test_challenge_opt_in_progress_and_single_bonus(client, u):
    def ch():
        return {c["code"]: c for c in client.get("/api/v1/rewards/challenges", headers=u.h["baya"]).json()}
    record_behavior(u.behavior("savings_contribution"))  # before joining: doesn't count
    client.post("/api/v1/rewards/challenges/save_3_weeks/join", headers=u.h["baya"])
    assert ch()["save_3_weeks"]["status"] == "active" and ch()["save_3_weeks"]["progress"] == 0
    for w in (1, 2, 3):
        r = record_behavior(u.behavior("savings_contribution", when=u.when + timedelta(days=7 * w)))
    assert {g.rule_code for g in r.granted} == {"savings_week", "challenge_bonus"}
    assert ch()["save_3_weeks"]["status"] == "completed"
    # leaving / re-joining cannot farm the bonus
    client.post("/api/v1/rewards/challenges/save_3_weeks/join", headers=u.h["baya"])
    assert ch()["save_3_weeks"]["status"] == "completed"
    assert client.post("/api/v1/rewards/challenges/nope/join", headers=u.h["baya"]).status_code == 404


def test_escrow_completion_rewards_both_sides_once(client, u, order, act):
    import escrow
    import rewards
    escrow.hooks.subscribe(rewards.on_escrow_change)
    for _ in range(2):
        o = order()
        act(o["id"], "baya", "fund", confirm_amount=o["amount"], confirm_reference=o["reference"])
        act(o["id"], "amine", "mark_delivered")
        act(o["id"], "baya", "confirm_receipt")
    buyer = client.get("/api/v1/rewards", headers=u.h["baya"]).json()
    seller = client.get("/api/v1/rewards", headers=u.h["amine"]).json()
    assert buyer["points"] == 40 and [b["code"] for b in buyer["badges"]] == ["first_protected_purchase"]
    assert seller["points"] == 40 and [b["code"] for b in seller["badges"]] == ["first_protected_sale"]


def test_refunded_escrow_earns_nothing(client, u, order, act):
    import escrow
    import rewards
    escrow.hooks.subscribe(rewards.on_escrow_change)
    o = order()
    act(o["id"], "baya", "fund", confirm_amount=o["amount"], confirm_reference=o["reference"])
    act(o["id"], "amine", "refund")
    assert client.get("/api/v1/rewards", headers=u.h["baya"]).json()["points"] == 0


def test_reward_notification_and_engine_never_raises(u, outbox, monkeypatch):
    evaluate_transaction(u.txn())
    assert outbox[-1]["type"] == "reward_earned" and outbox[-1]["title"].startswith("+50")
    assert "pas de l'argent" in outbox[-1]["body"]
    from rewards import service
    monkeypatch.setattr(service, "_apply_rule", lambda *a, **k: 1 / 0)
    assert evaluate_transaction(u.txn(txn_type="bill_payment")).status == "error"


def test_api_intake_needs_internal_token(client, u):
    body = u.txn().model_dump(mode="json") | {"category": "groceries", "device_id": "x"}  # dim-4 JSON accepted
    assert client.post("/api/v1/rewards/evaluate", json=body).status_code == 403
    r = client.post("/api/v1/rewards/evaluate", headers=u.internal, json=body)
    assert r.status_code == 200 and r.json()["points_total"] == 50
    b = u.behavior("savings_contribution").model_dump(mode="json")
    assert client.post("/api/v1/internal/rewards/behaviors", headers=u.internal, json=b).json()["points_total"] == 65


def test_rules_are_visible_in_both_languages(client, u):
    fr = client.get("/api/v1/rewards/rules", headers=u.h["baya"]).json()
    ar = client.get("/api/v1/rewards/rules?lang=ar", headers=u.h["baya"]).json()
    assert fr["rule_version"] == "rewards-rules-v1" and len(fr["rules"]) == len(ar["rules"]) == 8
    assert any("consentement" in x for x in fr["not_rewarded"]) and "نقاط" in ar["disclaimer"]
