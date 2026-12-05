"""Live findings (2026-12-05): the model wrote '1 800 000 DT' (its own sum of 3 x 600.000 DT) and '260 000 DT'
for 260.000 DT. Grounding must see space-grouped thousands as ONE number, and tools must never leak millimes."""
import pytest


@pytest.mark.parametrize("text", ["revenu total de 1 800 000 DT", "vous dépensez 260 000 DT",
                                  "260 000 DT", "1 800 DT"])
def test_space_grouped_thousands_are_one_number(text):
    from autonomy.agent.guards import grounding_ok

    tool = [{"monthly_spend": "260.000 DT", "income_by_month": ["600.000 DT", "600.000 DT", "600.000 DT"]}]
    assert not grounding_ok(text, tool)


def test_quoted_amounts_still_grounded():
    from autonomy.agent.guards import grounding_ok

    tool = [{"monthly_spend": "260.000 DT", "max_safe_monthly_spend": "150.000 DT", "first_shortfall_month": 7}]
    assert grounding_ok("Avec 260.000 DT par mois, l'argent manque au mois 7 ; le maximum sûr est 150.000 DT.", tool)


def test_budget_income_param_is_humanized():
    from autonomy.agent.tools import humanize

    assert humanize({"params": {"income": 650000, "months_covered": 4}}) == {
        "params": {"income": "650.000 DT", "months_covered": 4}}


def test_prompt_states_amount_format_and_no_category_cuts():
    from autonomy.agent.prompts import system_prompt

    p = system_prompt("fr", "explain")
    assert "260.000 DT" in p and "thousands" in p
    assert "family" in p


def test_reflect_on_attempt_comments_on_learner_explanation():
    from autonomy.agent.prompts import system_prompt

    p = system_prompt("fr", "reflect", attempt_id="a1")
    assert "learner's own explanation" in p
