from datetime import date

import pytest

TODAY = date(2026, 12, 5)
START = date(2026, 6, 1)


def txns(user_id, start=START, end=TODAY):
    from autonomy.wallet.synthetic import SyntheticWallet

    return SyntheticWallet(TODAY).transactions(user_id, start, end)


def test_deterministic():
    assert txns("baya") == txns("baya")
    assert txns("baya")


@pytest.mark.parametrize("user_id", ["nour", "someone-else"])
def test_unknown_and_nour_empty(user_id):
    assert txns(user_id) == []


def test_amounts_are_int_and_simulated():
    for t in txns("baya") + txns("amine"):
        assert isinstance(t.amount, int) and t.amount != 0
        assert t.simulated is True
        assert t.id.startswith(f"syn-{t.user_id}-")


def test_covers_section8_cases():
    all_txns = txns("baya") + txns("amine")
    kinds = {t.kind for t in all_txns}
    assert {"income", "cash_out", "merchant", "transfer_out", "refund", "reversal"} <= kinds
    assert {"pending", "failed"} <= {t.status for t in all_txns}
    assert any(t.recurring for t in all_txns)
    seen = {}
    dup = False
    for t in all_txns:
        key = (t.user_id, t.booked_on, t.counterparty, t.amount)
        dup = dup or key in seen
        seen[key] = t
    assert dup
    for t in all_txns:
        if t.kind in ("refund", "reversal"):
            assert t.refers_to in {x.id for x in all_txns}


def test_baya_income_is_seasonal():
    months = {t.booked_on.month for t in txns("baya") if t.kind == "income"}
    assert months and months <= {6, 7, 8, 11, 12, 1}


def test_range_filter_inclusive():
    day = date(2026, 7, 15)
    inside = txns("baya", day, day)
    assert all(t.booked_on == day for t in inside)
    full = txns("baya")
    assert all(START <= t.booked_on <= TODAY for t in full)


def test_source_setting():
    from autonomy.wallet import get_wallet_source, set_wallet_source
    from autonomy.wallet.synthetic import SyntheticWallet

    assert isinstance(get_wallet_source(), SyntheticWallet)
    fake = object()
    set_wallet_source(fake)
    try:
        assert get_wallet_source() is fake
    finally:
        set_wallet_source(None)
