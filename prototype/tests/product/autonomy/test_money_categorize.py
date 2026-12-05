from datetime import date

import pytest

BASE = "/api/v1/autonomy"
SPEND = "aut.personalize.spending_summary"


def txn(id, amount, kind="merchant", cp="Épicerie Hamdi", mt="grocery", on=date(2026, 11, 10), **kw):
    from autonomy.wallet import Txn

    return Txn(id=id, user_id="baya", booked_on=on, amount=amount, kind=kind, counterparty=cp, merchant_type=mt,
               status=kw.pop("status", "completed"), recurring=False, **kw)


class FakeSource:
    def __init__(self, rows):
        self.rows = rows

    def transactions(self, user_id, start, end):
        return [t for t in self.rows if t.user_id == user_id and start <= t.booked_on <= end]


@pytest.fixture
def fake_wallet():
    from autonomy.wallet import set_wallet_source

    def _install(rows):
        set_wallet_source(FakeSource(rows))

    yield _install
    set_wallet_source(None)


@pytest.fixture
def consented(client, baya_headers):
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=baya_headers)


def test_categories_have_provenance():
    from autonomy.spending.categorize import categorize

    c = categorize(txn("t1", -12000), {})
    assert c == {"txn_id": "t1", "category": "food", "source": "rule", "rule_id": "mt:grocery",
                 "confidence": 0.9, "rule_version": "cat-v1"}


def test_unknown_merchant_uncategorized():
    from autonomy.spending.categorize import categorize

    c = categorize(txn("t1", -45000, cp="Boutique 27", mt=None), {})
    assert c["category"] == "uncategorized" and c["confidence"] == 0


def test_refund_takes_original_category():
    from autonomy.spending.categorize import categorize

    original = txn("t1", -120000, cp="Agri", mt="agri_inputs")
    refund = txn("t2", 120000, kind="refund", cp="Agri", mt="agri_inputs", refers_to="t1")
    assert categorize(refund, {}, {"t1": original})["category"] == "work_inputs"


def test_money_requires_consent(client, baya_headers):
    r = client.get(f"{BASE}/money/transactions", headers=baya_headers)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "consent_required"


def _this_month():
    return date.today().replace(day=1)


def test_list_and_correct_one_txn(client, baya_headers, consented, fake_wallet):
    day = _this_month()
    fake_wallet([txn("t1", -12000, on=day), txn("t2", -8000, on=day)])
    body = client.get(f"{BASE}/money/transactions", headers=baya_headers).json()
    assert body["data_label"] == "simulated" and body["total"] == 2
    first = {i["id"]: i for i in body["items"]}["t1"]
    assert first["amount"] == "-12.000" and first["simulated"] is True and first["category"] == "food"
    r = client.post(f"{BASE}/money/transactions/t1/category", json={"category": "family_support"},
                    headers=baya_headers)
    assert r.status_code == 200 and r.json()["category"] == "family_support" and r.json()["category_source"] == "user"
    items = {i["id"]: i for i in client.get(f"{BASE}/money/transactions", headers=baya_headers).json()["items"]}
    assert items["t1"]["category"] == "family_support" and items["t2"]["category"] == "food"


def test_correct_counterparty_applies_to_all_and_txn_override_wins(client, baya_headers, consented, fake_wallet):
    day = _this_month()
    fake_wallet([txn("t1", -12000, on=day), txn("t2", -8000, on=day)])
    client.post(f"{BASE}/money/transactions/t1/category", json={"category": "health"}, headers=baya_headers)
    client.post(f"{BASE}/money/transactions/t2/category", json={"category": "education", "apply_to_counterparty": True},
                headers=baya_headers)
    items = {i["id"]: i for i in client.get(f"{BASE}/money/transactions", headers=baya_headers).json()["items"]}
    assert items["t1"]["category"] == "health"
    assert items["t2"]["category"] == "education"


def test_bad_category_422_unknown_txn_404(client, baya_headers, consented, fake_wallet):
    fake_wallet([txn("t1", -12000, on=_this_month())])
    assert client.post(f"{BASE}/money/transactions/t1/category", json={"category": "luxury"},
                       headers=baya_headers).status_code == 422
    r = client.post(f"{BASE}/money/transactions/nope/category", json={"category": "food"}, headers=baya_headers)
    assert r.status_code == 404


def test_other_users_txn_404(client, amine_headers, fake_wallet):
    fake_wallet([txn("t1", -12000, on=_this_month())])
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=amine_headers)
    r = client.post(f"{BASE}/money/transactions/t1/category", json={"category": "food"}, headers=amine_headers)
    assert r.status_code == 404


def test_withdraw_consent_blocks_again(client, baya_headers, consented):
    assert client.get(f"{BASE}/money/transactions", headers=baya_headers).status_code == 200
    client.delete(f"{BASE}/consents/{SPEND}", headers=baya_headers)
    assert client.get(f"{BASE}/money/transactions", headers=baya_headers).status_code == 403


def test_pagination(client, baya_headers, consented, fake_wallet):
    day = _this_month()
    fake_wallet([txn(f"t{i}", -1000 * (i + 1), on=day) for i in range(5)])
    body = client.get(f"{BASE}/money/transactions?page=2&size=2", headers=baya_headers).json()
    assert body["total"] == 5 and len(body["items"]) == 2 and body["page"] == 2
    assert client.get(f"{BASE}/money/transactions?size=500", headers=baya_headers).status_code == 422
