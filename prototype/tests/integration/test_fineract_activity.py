"""B2 — Fit reads real activity from Fineract (read-only), categorized by rules v1.

The fake client returns the exact field shapes observed on the running Fineract
(GET /savingsaccounts/{id}?associations=transactions): id, externalId, amount, reversed,
date [y, m, d], note, entryType CREDIT/DEBIT, transactionType.deposit/withdrawal.
"""
from datetime import date
from decimal import Decimal

import pytest

from mifos_integration.client import FineractError, FineractUnavailable
from mifos_integration.transactions import savings_transactions
from product_services.insurance.activity import ActivityUnavailable, FineractActivitySource

TODAY = date(2026, 12, 5)


def tx(id_, note, amount, day, credit, reversed_=False, external=None, kind=None):
    kind = kind or ("deposit" if credit else "withdrawal")
    return {
        "id": id_, "externalId": external, "amount": amount, "reversed": reversed_, "note": note,
        "date": [day.year, day.month, day.day], "entryType": "CREDIT" if credit else "DEBIT",
        "transactionType": {"deposit": kind == "deposit", "withdrawal": kind == "withdrawal",
                            "interestPosting": kind == "interest"},
    }


class FakeClient:
    def __init__(self, accounts=None, error=None):
        self.accounts, self.error, self.calls = accounts or {}, error, []

    def get(self, path, params=None):
        self.calls.append((path, params))
        if self.error:
            raise self.error
        return {"id": int(path.rsplit("/", 1)[1]), "transactions": self.accounts[int(path.rsplit("/", 1)[1])]}


HISTORY = [
    tx(1, "Louage vers la ferme", 3.5, date(2026, 11, 30), credit=False, external="baya-0010"),
    tx(2, "Paie de récolte", 120.0, date(2026, 11, 1), credit=True, external="baya-0001"),
    tx(3, "Louage vers la ferme", 3.5, date(2026, 11, 20), credit=False, reversed_=True, external="baya-0011"),
    tx(4, "xyz", 9.0, date(2026, 11, 25), credit=False),
    tx(5, "Intérêts", 0.1, date(2026, 11, 30), credit=True, kind="interest"),
]


def test_adapter_normalizes_fineract_fields():
    rows = savings_transactions(FakeClient({7: HISTORY}), 7)
    first = rows[0]
    assert first.id == 1 and first.external_id == "baya-0010"
    assert first.amount == Decimal("3.5") and first.day == date(2026, 11, 30)
    assert first.direction == "debit" and first.note == "Louage vers la ferme" and not first.reversed


def test_adapter_asks_for_transactions_of_that_account_only():
    client = FakeClient({7: HISTORY})
    savings_transactions(client, 7)
    assert client.calls == [("/savingsaccounts/7", {"associations": "transactions"})]


def source(client, mapping=None):
    return FineractActivitySource(client, (mapping or {"baya": 7}).get)


def test_categorizes_by_rules_and_keeps_fineract_provenance():
    txns = source(FakeClient({7: HISTORY})).categorized_txns("baya", TODAY)
    by_id = {t.txn_id: t for t in txns}
    assert by_id["baya-0010"].category == "transport"
    assert by_id["baya-0001"].category == "income_seasonal"
    assert by_id["fineract-4"].category == "uncategorized"


def test_reversed_and_non_payment_transactions_are_skipped():
    ids = {t.txn_id for t in source(FakeClient({7: HISTORY})).categorized_txns("baya", TODAY)}
    assert "baya-0011" not in ids and "fineract-5" not in ids


def test_unknown_user_has_no_activity_and_fineract_is_not_called():
    client = FakeClient({7: HISTORY})
    assert source(client).categorized_txns("someone-else", TODAY) == []
    assert client.calls == []


@pytest.mark.parametrize("error", [FineractUnavailable("down"), FineractError(500, {"defaultUserMessage": "x"})])
def test_fineract_failure_becomes_activity_unavailable(error):
    with pytest.raises(ActivityUnavailable):
        source(FakeClient(error=error)).categorized_txns("baya", TODAY)


def test_account_with_no_transactions_has_no_key_in_fineract():
    """Observed live: an empty savings account comes back without a 'transactions' key."""
    class EmptyAccount(FakeClient):
        def get(self, path, params=None):
            return {"id": 6}
    assert source(EmptyAccount(), {"empty": 6}).categorized_txns("empty", TODAY) == []
