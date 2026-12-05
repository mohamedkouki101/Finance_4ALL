"""Content v2: nine golden rules, rewritten scenarios (credit cut to 2), three seasons, FR + AR everywhere."""
from __future__ import annotations

import json

RULES = ("rule_pay_yourself", "rule_small_reserve", "rule_plan_big_moments", "rule_two_pockets",
         "rule_total_not_monthly", "rule_wait_48h", "rule_help_safely", "rule_never_share_code",
         "rule_check_before_acting")
SHAMING = ("échec", "mauvais choix", "tu as raté", "vous avez raté", "erreur grave", "irresponsable",
           "فشلت", "اختيار سيء", "خيار سيء")


def bundle():
    from autonomy.content import load_content

    return load_content()


def test_nine_golden_rules_with_rule_story_try():
    lessons = bundle().lessons
    assert set(lessons) == set(RULES)
    for lesson in lessons.values():
        assert lesson.rule.fr and lesson.rule.ar and lesson.story.fr and lesson.story.ar
        assert lesson.try_scenario_id and 1 <= len(lesson.check_item_ids) <= 2


def test_body_at_most_two_lines():
    assert all(len(lesson.body) <= 2 for lesson in bundle().lessons.values())


def test_try_scenarios_exist_and_are_practice():
    b = bundle()
    for lesson in b.lessons.values():
        scenario = b.scenarios[lesson.try_scenario_id]
        assert not scenario.is_transfer and not scenario.personal, lesson.id


def test_every_dimension_has_a_rule():
    from autonomy.models import DIMENSIONS

    lessons = bundle().lessons.values()
    for d in DIMENSIONS:
        assert any(d in lesson.dimensions for lesson in lessons), d


def test_at_most_two_credit_scenarios():
    b = bundle()
    credit = [s.id for s in b.scenarios.values() if s.domain == "credit" or s.engine in ("loan_comparison",
                                                                                         "purchase_options")]
    assert sorted(credit) == ["price_vs_total_cost_transfer", "two_loan_offers"]


def test_removed_scenarios_gone():
    assert not {"purchase_phone", "phone_seller_offer_transfer"} & set(bundle().scenarios)


def test_three_seasons_one_independent():
    seasons = bundle().seasons
    assert set(seasons) == {"baya_season", "amine_workshop", "mabrouka_season"}
    assert [s.id for s in seasons.values() if s.independent] == ["mabrouka_season"]


def _texts(obj):
    if isinstance(obj, dict):
        if set(obj) == {"fr", "ar"}:
            yield obj
        else:
            for v in obj.values():
                yield from _texts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _texts(v)


def test_fr_ar_everywhere():
    texts = list(_texts(bundle().model_dump()))
    assert len(texts) > 400
    for t in texts:
        assert t["fr"].strip() and t["ar"].strip() and t["fr"] != t["ar"], t


def test_no_shaming_words():
    text = json.dumps(bundle().model_dump(), ensure_ascii=False).lower()
    for word in SHAMING:
        assert word not in text, word


def test_assessment_forms_reference_existing_items():
    b = bundle()
    for form in b.forms.values():
        assert all(i in b.items for i in form.item_ids)
    for item in b.items.values():
        assert item.lesson_id in b.lessons, item.id


def test_scenarios_reference_rules():
    b = bundle()
    for s in b.scenarios.values():
        assert s.lesson_id is None or s.lesson_id in b.lessons
    practice = [s for s in b.scenarios.values() if not s.is_transfer and not s.personal]
    assert all(s.prediction for s in practice)


def test_mistakes_point_at_golden_rules():
    for m in bundle().mistakes.values():
        assert m.rule_lesson_id in RULES


def test_family_help_scenario_never_penalises_helping():
    s = bundle().scenarios["family_help_plan"]
    assert not any(r.mistake_tag for r in s.reasons)
    assert all("refuse" not in r.id for r in s.reasons if r.weight > 0)
