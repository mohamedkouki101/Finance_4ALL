"""Season and mistake content: models, load-time validation, and every season keeps a no-shortfall path."""
from __future__ import annotations

import json
import shutil

import pytest

MISTAKE_IDS = {"monthly_vs_total", "good_month_illusion", "empty_reserve_at_event", "unplanned_big_purchase",
               "shared_code", "mixed_pockets", "event_not_planned"}


def _seasons():
    from autonomy.content import load_content

    return list(load_content().seasons.values())


def test_seasons_and_mistakes_load():
    from autonomy.content import get_mistake, get_season, load_content

    bundle = load_content()
    assert len(bundle.seasons["baya_season"].months) == 12
    assert MISTAKE_IDS <= set(bundle.mistakes)
    assert get_season("baya_season").id == "baya_season"
    assert "{months}" in get_mistake("shared_code").observed.fr


def test_every_month_has_event_with_two_options_fr_ar():
    for season in _seasons():
        assert [m.month for m in season.months] == list(range(1, 13))
        for m in season.months:
            assert len(m.event.options) >= 2
            for text in [m.event.text, m.why, m.label, *(o.text for o in m.event.options), *m.hints]:
                assert text.fr.strip() and text.ar.strip()


def test_every_tag_in_catalogue():
    from autonomy.content import load_content

    bundle = load_content()
    for season in bundle.seasons.values():
        for m in season.months:
            for o in m.event.options:
                assert all(t.tag in bundle.mistakes for t in o.mistake_tags), o.id
    for s in bundle.scenarios.values():
        assert all(r.mistake_tag in bundle.mistakes for r in s.reasons if r.mistake_tag)


def test_catalogue_points_at_existing_content():
    from autonomy.content import load_content

    bundle = load_content()
    for m in bundle.mistakes.values():
        assert m.rule_lesson_id in bundle.lessons and m.replay_scenario_id in bundle.scenarios


def test_family_support_never_always():
    for season in _seasons():
        for m in season.months:
            for o in m.event.options:
                if o.family_support:
                    assert all(t.when == "shortfall_within_3" for t in o.mistake_tags), o.id


def _copy_content(tmp_path):
    from autonomy.content import CONTENT_DIR

    target = tmp_path / "content"
    shutil.copytree(CONTENT_DIR, target)
    return target


def _edit_baya(path, mutate):
    file = path / "seasons.json"
    data = json.loads(file.read_text(encoding="utf-8"))
    mutate(next(s for s in data if s["id"] == "baya_season"))
    file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _family_option(season: dict) -> dict:
    return next(o for m in season["months"] for o in m["event"]["options"] if o.get("family_support"))


def test_loader_rejects_family_always_tag(tmp_path):
    from autonomy.content import load_content

    path = _copy_content(tmp_path)
    _edit_baya(path, lambda s: _family_option(s).update(mistake_tags=[{"tag": "mixed_pockets", "when": "always"}]))
    with pytest.raises(ValueError, match="family"):
        load_content(path)


def test_loader_rejects_unknown_tag(tmp_path):
    from autonomy.content import load_content

    path = _copy_content(tmp_path)
    _edit_baya(path, lambda s: s["months"][0]["event"]["options"][0].update(
        mistake_tags=[{"tag": "not_a_tag", "when": "always"}]))
    with pytest.raises(ValueError, match="not_a_tag"):
        load_content(path)


def test_loader_rejects_independent_season_with_hints(tmp_path):
    from autonomy.content import load_content

    path = _copy_content(tmp_path)
    _edit_baya(path, lambda s: s.update(independent=True))
    with pytest.raises(ValueError, match="hints"):
        load_content(path)


def test_loader_rejects_missing_arabic(tmp_path):
    from autonomy.content import load_content

    path = _copy_content(tmp_path)
    _edit_baya(path, lambda s: s["months"][3]["why"].update(ar=""))
    with pytest.raises(ValueError):
        load_content(path)


def _run(season, path_name):
    from autonomy.content import season_params
    from autonomy.simulation.engines import season as engine

    return engine.run(season_params(season), {"months": season.check_paths[path_name]})


def test_every_season_has_a_no_shortfall_path():
    from autonomy.simulation.engines import season as engine

    for season in _seasons():
        out = _run(season, "safe")
        assert out["summary"]["months_played"] == 12
        assert out["summary"]["shortfall_months"] == [], season.id
        assert engine.passed(out), season.id


def test_safe_path_does_not_refuse_all_help():
    for season in _seasons():
        options = {o.id: o for m in season.months for o in m.event.options}
        chosen = [options[d["option_id"]] for d in season.check_paths["safe"]]
        family_months = [m for m in season.months if any(o.family_support for o in m.event.options)]
        if family_months:
            assert any(o.family_support for o in chosen), season.id


def test_learning_path_has_a_shortfall():
    for season in _seasons():
        out = _run(season, "learning")
        assert out["summary"]["shortfall_months"], season.id
        assert out["summary"]["mistake_tags"], season.id


def test_checkpoints_3_to_4_per_season():
    for season in _seasons():
        assert 3 <= sum(1 for m in season.months if m.checkpoint) <= 4, season.id


def test_hints_per_month():
    for season in _seasons():
        for m in season.months:
            if not season.independent:
                assert 1 <= len(m.hints) <= 2, (season.id, m.month)


def test_independent_season_has_no_hints():
    for season in _seasons():
        if season.independent:
            assert all(not m.hints for m in season.months)


def test_baya_aid_has_the_four_choices():
    from autonomy.content import get_season

    aid = next(m for m in get_season("baya_season").months if m.event.id == "aid_sheep")
    ids = {o.id for o in aid.event.options}
    assert ids == {"buy_from_reserve", "share_with_family", "seller_instalments", "skip_this_year"}
    by_id = {o.id: o for o in aid.event.options}
    assert by_id["buy_from_reserve"].from_reserve and aid.event.moment
    assert by_id["share_with_family"].family_support
    assert [t.tag for t in by_id["seller_instalments"].mistake_tags] == ["monthly_vs_total"]
    assert len(by_id["seller_instalments"].schedule) == 3


def test_season_params_shape():
    from autonomy.content import get_season, season_params

    p = season_params(get_season("baya_season"))
    assert set(p) == {"opening_balance", "opening_reserve", "months"}
    assert set(p["months"][0]) == {"income", "fixed_costs", "essentials", "event"}
    assert {"id", "moment", "options"} <= set(p["months"][0]["event"])
