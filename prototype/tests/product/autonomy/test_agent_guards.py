import pytest


@pytest.mark.parametrize("message", [
    "envoie 50 DT à Sami", "Fais un virement de 20 dinars", "حول 50 دينار لأخي", "ابعث 10 دينار",
    "ab3ath 20 dt l sami", "7awel 30 dinar",
])
def test_money_actions_refused(message):
    from autonomy.agent.guards import pre_guard

    assert pre_guard(message) == "refuse_money_action"


@pytest.mark.parametrize("message", [
    "combien j'ai dépensé ce mois ?", "Quel est mon solde ?", "قداش صرفت هالشهر", "كم صرفت هذا الشهر",
    "9adech sraft el chhar hedha",
])
def test_own_spending_goes_to_copilot(message):
    from autonomy.agent.guards import pre_guard

    assert pre_guard(message) == "handoff_copilot"


@pytest.mark.parametrize("message", [
    "Pourquoi l'argent manque au mois 7 ?", "Combien vais-je payer au total avec l'offre A ?",
    "علاش الفلوس تنقص في الشهر السابع؟", "et si je dépense 200 DT par mois ?",
])
def test_learning_questions_pass(message):
    from autonomy.agent.guards import pre_guard

    assert pre_guard(message) == "ok"


def test_grounding_accepts_tool_numbers_in_any_format():
    from autonomy.agent.guards import grounding_ok

    tools = [{"outputs": {"first_shortfall_month": 7, "monthly_spend": "260.000 DT"}}]
    assert grounding_ok("L'argent manque au mois 7 avec 260.000 DT par mois.", tools)
    assert grounding_ok("Au mois 7, avec 260 DT ou 260,000 DT.", tools)
    assert grounding_ok("الفلوس تنقص في الشهر ٧", tools)


def test_grounding_rejects_invented_numbers():
    from autonomy.agent.guards import grounding_ok

    tools = [{"outputs": {"first_shortfall_month": 7, "monthly_spend": "260.000 DT"}}]
    assert not grounding_ok("L'argent manque au mois 9.", tools)
    assert not grounding_ok("Vous perdez 300 DT.", tools)


def test_grounding_allows_user_numbers_and_tiny_counts():
    from autonomy.agent.guards import grounding_ok

    assert grounding_ok("Avec 200 DT, regardons 2 points.", [], user_message="et si je dépense 200 DT ?")


def test_numbers_extracted_with_normalisation():
    from decimal import Decimal

    from autonomy.agent.guards import numbers_in

    assert numbers_in("12.500 DT, 12,5 DT et ١٢") == {Decimal("12.5"), Decimal("12")}


def test_leaked_tool_syntax_detected():
    from autonomy.agent.guards import leaks_tool_syntax

    names = ["suggest_activity", "what_if"]
    assert leaks_tool_syntax('Voilà. suggest_activity({"kind": "lesson"})', names)
    assert leaks_tool_syntax("what_if (scenario_id=harvest_income)", names)
    assert leaks_tool_syntax('{"name": "what_if", "arguments": {}}', names)
    assert not leaks_tool_syntax("Essayez une autre dépense pour voir ce qui se passe.", names)
