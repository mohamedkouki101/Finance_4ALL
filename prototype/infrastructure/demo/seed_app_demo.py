"""Fill Baya's FINFORALL modules with synthetic demo data through the PUBLIC backend API.

Run against a dev backend (FINFORALL_ENV=dev, demo tokens, USSD_GATEWAY_TOKEN=dev-gw):

    ~/.venvs/finforall/bin/python infrastructure/demo/seed_app_demo.py [--base http://127.0.0.1:8000]

Everything goes through the same routes the app uses (no direct DB writes), so business rules,
idempotency and provenance apply. Synthetic data only, no real money. Safe to re-run: it skips what
already exists (thresholds, reminders, goals, contacts, escrow orders by title).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

# The synthetic persona PIN lives only in backend/ussd/seed.py: read it from there, never copy it.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from ussd.seed import DEMO_PIN  # noqa: E402

BAYA = "demo-baya"
SAMI = "demo-sami"
GATEWAY = "dev-gw"


class Api:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/") + "/api/v1"

    def call(self, method: str, path: str, token: str, body: dict | None = None) -> tuple[int, object]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Idempotency-Key", "seed-" + uuid.uuid4().hex)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode() or "null"
                return resp.status, json.loads(raw)
        except urllib.error.HTTPError as e:
            raw = e.read().decode() or "null"
            try:
                return e.code, json.loads(raw)
            except json.JSONDecodeError:
                return e.code, raw

    def ussd(self, session: str, text: str) -> str:
        form = urllib.parse.urlencode(
            {"sessionId": session, "phoneNumber": "+21698123456", "serviceCode": "*123#", "text": text}
        ).encode()
        req = urllib.request.Request(self.base + "/ussd", data=form, method="POST")
        req.add_header("X-USSD-Gateway-Token", GATEWAY)
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode()


def items(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        return payload.get("items", [])
    return []


def step(label: str, status: int, payload: object) -> None:
    ok = 200 <= status < 300
    print(f"[{'ok' if ok else status}] {label}" + ("" if ok else f" -> {str(payload)[:200]}"))


def seed(api: Api) -> None:
    # Consents (the user can withdraw them in the app).
    step("consent: spending summary", *api.call("POST", "/autonomy/consents", BAYA, {"scope": "aut.personalize.spending_summary"}))

    # Spending thresholds (Dimension 4): the user sets them.
    existing = {t.get("label") for t in items(api.call("GET", "/spending-thresholds", BAYA)[1])}
    for body in (
        {"kind": "period_total", "period": "week", "category": "food", "amount": "40.000", "label": "Courses"},
        {"kind": "single_transaction", "amount": "100.000", "label": "Grosse dépense"},
    ):
        if body["label"] not in existing:
            step(f"threshold {body['label']}", *api.call("POST", "/spending-thresholds", BAYA, body))

    # Payment reminders (remind, never pay).
    existing = {r.get("label") for r in items(api.call("GET", "/payment-reminders", BAYA)[1])}
    for body in (
        {"label": "Loyer", "expected_amount": "120.000", "schedule": "monthly", "day_of_month": 10, "remind_days_before": 3},
        {"label": "Électricité (STEG)", "expected_amount": "35.000", "schedule": "monthly", "day_of_month": 20, "remind_days_before": 2},
    ):
        if body["label"] not in existing:
            step(f"reminder {body['label']}", *api.call("POST", "/payment-reminders", BAYA, body))

    # Savings goal with two entries.
    goals = items(api.call("GET", "/autonomy/goals", BAYA)[1])
    if not any(g.get("label") == "Rentrée scolaire" for g in goals):
        status, goal = api.call("POST", "/autonomy/goals", BAYA, {"label": "Rentrée scolaire", "target": "300.000"})
        step("goal Rentrée scolaire", status, goal)
        if isinstance(goal, dict) and goal.get("id"):
            for amount in ("70.000", "50.000"):
                step(f"goal entry {amount}", *api.call("POST", f"/autonomy/goals/{goal['id']}/entries", BAYA, {"amount": amount}))

    # One trusted contact (max 2).
    if not items(api.call("GET", "/security/trusted-contacts", BAYA)[1]):
        step("trusted contact", *api.call("POST", "/security/trusted-contacts", BAYA,
                                          {"display_name": "Salma (sœur)", "phone": "+21655123987"}))

    # Protected purchases: one finished (handover code typed -> RELEASED), one waiting for delivery (FUNDED).
    orders = {o.get("title"): o for o in items(api.call("GET", "/escrow", BAYA)[1])}
    for title, amount, finish in (("Chèvre laitière (marché de Sbikha)", "180.000", True),
                                  ("Sac de semences d'olivier", "45.000", False)):
        if title in orders:
            continue
        status, o = api.call("POST", "/escrow", BAYA, {"creator_role": "buyer", "title": title, "amount": amount,
                                                      "seller_label": "Sami", "delivery_days": 3})
        step(f"escrow create {title}", status, o)
        if not isinstance(o, dict) or "id" not in o:
            continue
        oid, ref = o["id"], o["reference"]
        step("escrow join (seller)", *api.call("POST", "/escrow/join", SAMI, {"reference": ref, "invite_code": o["invite_code"]}))
        status, o = api.call("POST", f"/escrow/{oid}/transition", BAYA,
                             {"action": "fund", "confirm_amount": amount, "confirm_reference": ref})
        step("escrow fund (buyer)", status, o)
        if finish and isinstance(o, dict):
            code = o.get("handover_code")
            step("escrow delivered (seller)", *api.call("POST", f"/escrow/{oid}/transition", SAMI,
                                                        {"action": "mark_delivered", "handover_code": code}))
            # The handover code is the buyer's confirmation: the order goes straight to RELEASED.

    # One USSD transfer from a basic phone (simulated network) -> receipt + notification.
    status, receipts = api.call("GET", "/ussd/receipts", BAYA)
    if not items(receipts):
        sid = "seed-" + uuid.uuid4().hex[:8]
        for text in ("2", "2*50111222", "2*50111222*12", "2*50111222*12*1", f"2*50111222*12*1*{DEMO_PIN}"):
            last = api.ussd(sid, text)
        print("[ok] ussd transfer:", last.splitlines()[0])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    seed(Api(parser.parse_args().base))
    return 0


if __name__ == "__main__":
    sys.exit(main())
