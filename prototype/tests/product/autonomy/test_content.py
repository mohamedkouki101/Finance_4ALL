from collections import Counter

import pytest


def _walk_texts(obj):
    """Yield every {"fr":..., "ar":...} text dict found anywhere in a content model dump."""
    if isinstance(obj, dict):
        if set(obj) == {"fr", "ar"}:
            yield obj
        else:
            for v in obj.values():
                yield from _walk_texts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_texts(v)


def test_all_content_loads():
    from autonomy.content import load_content

    bundle = load_content()
    assert len(bundle.lessons) == 3
    assert len(bundle.items) == 20
    assert len(bundle.scenarios) == 8


def test_every_text_has_fr_and_ar():
    from autonomy.content import load_content

    texts = list(_walk_texts(load_content().model_dump()))
    assert len(texts) > 100
    for t in texts:
        assert t["fr"].strip() and t["ar"].strip(), t


def test_forms_cover_each_dimension_twice():
    from autonomy.content import get_form, get_item
    from autonomy.models import DIMENSIONS

    for form in ("baseline_a", "baseline_b"):
        dims = Counter(get_item(i).dimension for i in get_form(form).item_ids)
        assert dims == {d: 2 for d in DIMENSIONS}


def test_forms_disjoint_but_same_concepts():
    from autonomy.content import get_form, get_item

    a, b = get_form("baseline_a").item_ids, get_form("baseline_b").item_ids
    assert not set(a) & set(b)
    assert Counter(get_item(i).concept_id for i in a) == Counter(get_item(i).concept_id for i in b)


def test_each_dimension_has_apply_and_master_paths():
    from autonomy.content import load_content
    from autonomy.models import DIMENSIONS

    scenarios = load_content().scenarios.values()
    for d in DIMENSIONS:
        assert sum(1 for s in scenarios if d in s.dimensions and not s.is_transfer) >= 2, d
        assert sum(1 for s in scenarios if d in s.dimensions and s.is_transfer) >= 1, d


def test_references_resolve():
    from autonomy.content import get_item, get_lesson, load_content

    bundle = load_content()
    for lesson in bundle.lessons.values():
        for item_id in lesson.check_item_ids:
            get_item(item_id)
    for s in bundle.scenarios.values():
        if s.lesson_id:
            get_lesson(s.lesson_id)
        assert s.is_transfer is (len(s.hints) == 0)


def test_unknown_id_raises_keyerror():
    from autonomy.content import get_lesson, get_scenario

    with pytest.raises(KeyError):
        get_lesson("nope")
    with pytest.raises(KeyError):
        get_scenario("nope")
