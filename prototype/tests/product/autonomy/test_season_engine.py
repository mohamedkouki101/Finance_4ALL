"""Season engine (season-v1): 12-month chained play, pure and deterministic. Amounts in millimes."""
from __future__ import annotations

import pytest

from autonomy.simulation.engines import season


def opt(oid: str, **kw) -> dict:
    return {"id": oid, **kw}


def month(income: int, fixed: int = 50_000, ess: int = 50_000, options: list | None = None,
          moment: bool = False, eid: str = "e") -> dict:
    return {"income": income, "fixed_costs": fixed, "essentials": ess,
            "event": {"id": eid, "moment": moment, "options": options or [opt("none"), opt("other")]}}


def params(months: list, balance: int = 0, reserve: int = 0) -> dict:
    return {"opening_balance": balance, "opening_reserve": reserve, "months": months}


def d(*pairs) -> dict:
    """d(("none", 20_000), ...) -> decisions."""
    return {"months": [{"option_id": o, "set_aside": s} for o, s in pairs]}


def test_balance_and_reserve_carry_over():
    out = season.run(params([month(200_000), month(200_000)], balance=100_000),
                     d(("none", 20_000), ("none", 20_000)))
    m1, m2 = out["months"]
    assert (m1["balance"], m1["reserve"]) == (180_000, 20_000)
    assert (m2["balance"], m2["reserve"]) == (260_000, 40_000)
    assert m2["set_aside_applied"] == 20_000


def test_reserve_drawn_before_shortfall():
    p = params([month(100_000, options=[opt("none"), opt("spend", cost_now=30_000)])], reserve=40_000)
    s = season.run(p, d(("spend", 0)))["months"][0]
    assert s["short_by"] == 0 and s["reserve"] == 10_000 and s["balance"] == 0
    assert s["essentials_covered"] is True and s["reserve_drawn"] == 30_000


def test_shortfall_becomes_family_debt_and_is_repaid_only_from_income_months():
    p = params([month(100_000), month(0, fixed=40_000, ess=0), month(0, fixed=0, ess=0), month(150_000)])
    s = season.run(p, d(*[("none", 0)] * 4))["months"]
    assert s[1]["short_by"] == 40_000 and s[1]["family_debt"] == 40_000 and s[1]["essentials_covered"] is False
    assert s[2]["family_debt"] == 40_000 and s[2]["family_repaid"] == 0
    assert s[3]["family_repaid"] == 40_000 and s[3]["family_debt"] == 0 and s[3]["balance"] == 10_000


def test_repayment_never_creates_a_shortfall():
    p = params([month(0, fixed=40_000, ess=0), month(120_000)])
    s = season.run(p, d(("none", 0), ("none", 0)))["months"]
    assert s[1]["family_repaid"] == 20_000 and s[1]["family_debt"] == 20_000
    assert s[1]["short_by"] == 0 and s[1]["balance"] == 0


def test_schedule_lands_on_right_months():
    inst = opt("inst", schedule=[{"month_offset": 1, "amount": 30_000}, {"month_offset": 2, "amount": 30_000}])
    p = params([month(300_000, options=[opt("none"), inst])] + [month(300_000) for _ in range(3)])
    s = season.run(p, d(("inst", 0), ("none", 0), ("none", 0), ("none", 0)))["months"]
    assert [x["scheduled_due"] for x in s] == [0, 30_000, 30_000, 0]


def test_schedule_past_the_season_is_ignored():
    inst = opt("inst", schedule=[{"month_offset": 5, "amount": 30_000}])
    p = params([month(300_000, options=[opt("none"), inst]), month(300_000)])
    s = season.run(p, d(("inst", 0), ("none", 0)))["months"]
    assert [x["scheduled_due"] for x in s] == [0, 0]


def test_from_reserve_pays_from_reserve_first_capped():
    p = params([month(200_000, options=[opt("none"), opt("sheep", cost_now=80_000, from_reserve=True)])],
               reserve=50_000)
    s = season.run(p, d(("sheep", 0)))["months"][0]
    assert s["reserve"] == 0 and s["reserve_drawn"] == 50_000 and s["balance"] == 70_000


def test_set_aside_capped_at_cash():
    s = season.run(params([month(170_000)]), d(("none", 1_000_000)))["months"][0]
    assert s["set_aside_applied"] == 70_000 and s["balance"] == 0 and s["reserve"] == 70_000


def _two_months(set_aside: int, moment: bool = True, income: int = 150_000) -> dict:
    p = params([month(income), month(0, fixed=60_000, ess=40_000, moment=moment)])
    return season.run(p, d(("none", set_aside), ("none", 0)))


def test_flags_fire():
    out = _two_months(0)
    assert out["months"][0]["flags"] == ["good_month_illusion"]
    assert set(out["months"][1]["flags"]) == {"empty_reserve_at_event", "event_not_planned"}
    tags = {t["tag"]: t["months"] for t in out["summary"]["mistake_tags"]}
    assert tags == {"good_month_illusion": [1], "empty_reserve_at_event": [2], "event_not_planned": [2]}
    assert out["summary"]["option_tag_count"] == 0


def test_flags_do_not_fire():
    out = _two_months(50_000, income=300_000)
    assert all(m["flags"] == [] for m in out["months"])
    assert out["summary"]["mistake_tags"] == [] and out["summary"]["shortfall_months"] == []
    assert _two_months(0, moment=False)["months"][1]["flags"] == ["empty_reserve_at_event"]


def _family(after_income: int) -> dict:
    fam = opt("help", cost_now=60_000, family_support=True,
              mistake_tags=[{"tag": "unplanned_big_purchase", "when": "shortfall_within_3"}])
    p = params([month(160_000, options=[opt("none"), fam]), month(after_income), month(after_income)])
    return season.run(p, d(("help", 0), ("none", 0), ("none", 0)))


def test_family_tag_only_with_shortfall_within_3():
    tagged = _family(60_000)
    assert "unplanned_big_purchase" in tagged["months"][0]["tags"]
    assert tagged["summary"]["option_tag_count"] == 1
    clean = _family(200_000)
    assert clean["months"][0]["tags"] == [] and clean["summary"]["option_tag_count"] == 0


def test_always_tag_and_scam():
    scam = opt("send_code", scam=True, mistake_tags=[{"tag": "shared_code", "when": "always"}])
    out = season.run(params([month(300_000, options=[opt("none"), scam])]), d(("send_code", 0)))
    assert out["months"][0]["tags"] == ["shared_code"]
    assert out["summary"]["scam_chosen"] is True and out["summary"]["option_tag_count"] == 1


def test_summary_and_passed():
    p = params([month(200_000), month(200_000), month(0, fixed=30_000, ess=20_000)])
    dec = {"months": [{"option_id": "none", "set_aside": 20_000, "assisted": True},
                      {"option_id": "none", "set_aside": 0}, {"option_id": "none", "set_aside": 0}]}
    out = season.run(p, dec)
    s = out["summary"]
    assert s["months_played"] == 3 and s["months_unassisted"] == 2
    assert s["lowest_balance"] == 80_000 and s["lowest_month"] == 1
    assert s["shortfall_months"] == [] and s["events_absorbed"] == 3 and s["reserve_end"] == 20_000
    assert season.passed(out) is True
    assert season.passed(_two_months(0)) is False
    assert out["engine_id"] == "season-v1"


def test_deterministic_replay():
    p = params([month(150_000), month(0, fixed=30_000, ess=20_000), month(200_000), month(200_000)])
    dec = d(("none", 0), ("none", 0), ("other", 10_000), ("none", 0))
    assert season.run(p, dec) == season.run(p, dec)
    partial = season.run(p, {"months": dec["months"][:2]})["months"]
    full = season.run(p, dec)["months"][:2]
    strip = lambda rows: [{k: v for k, v in r.items() if k not in ("tags", "flags")} for r in rows]  # noqa: E731
    assert strip(partial) == strip(full)


@pytest.mark.parametrize("decisions", [
    d(("none", -1)),
    d(("unknown", 0)),
    d(("none", 0), ("none", 0)),
    {"months": [{"option_id": "none", "set_aside": 1.5}]},
])
def test_invalid_inputs_raise(decisions):
    with pytest.raises(ValueError):
        season.run(params([month(100_000)]), decisions)


def test_invalid_schedule_offset_raises():
    bad = opt("bad", schedule=[{"month_offset": 0, "amount": 1}])
    with pytest.raises(ValueError):
        season.run(params([month(100_000, options=[opt("none"), bad])]), d(("bad", 0)))


def test_registered():
    from autonomy import lab
    from autonomy.simulation import ENGINE_PASSED, ENGINE_VERSION, ENGINES

    out = ENGINES["season"](params([month(200_000)]), d(("none", 10_000)))
    assert ENGINE_PASSED["season"](out) is True
    assert "season" in lab.METRICS and lab.METRICS["season"][2](out) == 90_000
    assert ENGINE_VERSION == "engines-v3"
