from sqlalchemy import func, select

BASE = "/api/v1/autonomy"


def build_history(client, headers):
    from autonomy.content import get_form, get_item

    client.patch(f"{BASE}/me", json={"language": "ar"}, headers=headers)
    client.post(f"{BASE}/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=headers)
    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=headers).json()
    answers = {i: get_item(i).answer for i in get_form("baseline_a").item_ids}
    client.post(f"{BASE}/assessments/{a['attempt_id']}/submit", json={"answers": answers}, headers=headers)
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=headers).json()
    client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                json={"decisions": {"monthly_spend": "150.000"}, "reason_ids": ["spread_over_year"]}, headers=headers)
    client.get(f"{BASE}/recommendations", headers=headers)
    client.post(f"{BASE}/mentor/chat", json={"message": "bonjour"}, headers=headers)


def rows_for(session, user_id):
    from autonomy.db import Base

    session.expire_all()
    total = 0
    for table in Base.metadata.sorted_tables:
        if "user_id" in table.c:
            total += session.scalar(select(func.count()).select_from(table).where(table.c.user_id == user_id))
    return total


def test_delete_data_removes_everything(client, baya_headers, amine_headers, session):
    build_history(client, baya_headers)
    build_history(client, amine_headers)
    amine_before = rows_for(session, "amine")
    r = client.delete(f"{BASE}/me/data", headers=baya_headers)
    assert r.status_code == 200, r.text
    counts = r.json()["deleted"]
    assert counts["aut_capability_evidence"] > 0 and counts["aut_consents"] == 1
    assert rows_for(session, "baya") == 0
    assert rows_for(session, "amine") == amine_before
    stages = client.get(f"{BASE}/progress", headers=baya_headers).json()["stages"]
    assert set(stages.values()) == {"none"}


def test_delete_data_clears_mentor_memory(client, baya_headers, monkeypatch):
    from agent_fakes import ScriptedChatModel, say

    from autonomy.agent import service

    client.post(f"{BASE}/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=baya_headers)
    model = ScriptedChatModel(script=[say("Bonjour, apprenons ensemble aujourd'hui.")])
    monkeypatch.setattr(service, "get_chat_model", lambda: model)
    client.post(f"{BASE}/mentor/chat", json={"message": "salut", "conversation_id": "c9"}, headers=baya_headers)
    assert service.thread_key("baya", "c9") in service.memory_threads()
    client.delete(f"{BASE}/me/data", headers=baya_headers)
    assert service.thread_key("baya", "c9") not in service.memory_threads()


def test_delete_requires_auth(client):
    assert client.delete(f"{BASE}/me/data").status_code == 401


def test_delete_removes_goals_overrides_selfreports(client, baya_headers, amine_headers, session):
    from autonomy.models import CategoryOverride, GoalEntry, NudgeDismissal, SavingsGoal, SelfReport
    from autonomy.spending.service import HISTORY_START, today
    from autonomy.wallet import get_wallet_source

    def build(headers, user):
        client.post(f"{BASE}/consents", json={"scope": "aut.personalize.spending_summary"}, headers=headers)
        goal = client.post(f"{BASE}/goals", json={"label": "Moto", "target": "500.000"}, headers=headers).json()
        client.post(f"{BASE}/goals/{goal['id']}/entries", json={"amount": "50.000"}, headers=headers)
        txn = get_wallet_source().transactions(user, HISTORY_START, today())[0].id
        client.post(f"{BASE}/money/transactions/{txn}/category", json={"category": "other"}, headers=headers)
        client.post(f"{BASE}/money/transactions/{txn}/category", json={"category": "other",
                                                                         "apply_to_counterparty": True}, headers=headers)
        client.post(f"{BASE}/self-reports", json={"tracked_spending": True, "kept_budget": True, "set_aside": False,
                                                  "checked_offer": False}, headers=headers)
        client.post(f"{BASE}/nudges/milestone:{goal['id']}:25/dismiss", headers=headers)

    build(baya_headers, "baya")
    build(amine_headers, "amine")
    counts = client.delete(f"{BASE}/me/data", headers=baya_headers).json()["deleted"]
    for table in ("aut_savings_goals", "aut_goal_entries", "aut_category_overrides", "aut_self_reports",
                  "aut_nudge_dismissals"):
        assert counts[table] >= 1, table
    session.expire_all()
    for model in (SavingsGoal, GoalEntry, CategoryOverride, SelfReport, NudgeDismissal):
        assert session.scalar(select(func.count()).select_from(model).where(model.user_id == "baya")) == 0
        assert session.scalar(select(func.count()).select_from(model).where(model.user_id == "amine")) >= 1
    assert client.get(f"{BASE}/goals", headers=baya_headers).json() == []
    assert client.get(f"{BASE}/me", headers=baya_headers).json()["nudges_enabled"] is True  # profile recreated
