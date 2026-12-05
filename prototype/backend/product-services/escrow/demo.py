"""Demo for dimension 2 (Usage), SYNTHETIC data only. No real money is held or moved.

Baya (Kairouan) buys a bag from Amine's online shop with a protected purchase,
then a second shop never delivers and she is refunded automatically. Rewards
follow verified habits, never spending.

From ``prototype/backend/product-services``::

    python -m escrow.demo            # French
    python -m escrow.demo --lang ar  # Arabic
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from datetime import timedelta
from decimal import Decimal

from fastapi import FastAPI
from fastapi.testclient import TestClient


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = argparse.ArgumentParser()
    args.add_argument("--lang", choices=["fr", "ar"], default="fr")
    lang = args.parse_args(argv).lang

    os.environ.setdefault("FINFORALL_ENV", "dev")
    os.environ["FINFORALL_DEV_TOKENS"] = "tok-baya:demo-baya,tok-amine:demo-amine,tok-shop2:demo-shop2"
    import escrow
    import rewards
    from escrow.db import session_scope
    from escrow.util import utcnow

    url = f"sqlite:///{tempfile.mkdtemp()}/usage-demo.db"
    escrow.configure(url), escrow.init_db(), rewards.configure(url), rewards.init_db()
    escrow.hooks.subscribe(rewards.on_escrow_change)
    inbox: list[str] = []
    escrow.hooks.set_notifier(lambda uid, title, body, key, data: inbox.append(f"  [{uid}] {title}: {body}"))
    rewards.hooks.set_notifier(lambda uid, t, title, body, key, data: inbox.append(f"  [{uid}] {title}"))
    escrow.hooks.set_language_provider(lambda uid: lang)
    rewards.hooks.set_language_provider(lambda uid: lang)

    app = FastAPI()
    app.include_router(escrow.router)
    app.include_router(rewards.router)
    c = TestClient(app)
    H = {u: {"Authorization": f"Bearer tok-{u}"} for u in ("baya", "amine", "shop2")}

    def step(title: str, o: dict | None = None) -> None:
        print(f"\n--- {title}")
        if o:
            print(f"  {o['reference']} · {o['state']} · {o['amount']} DT · actions={o['allowed_actions']}")
            print(f"  {o['next_step']}")
        for line in inbox:
            print(line)
        inbox.clear()

    print(f"=== FinALL · protected purchase + rewards (SYNTHETIC · SIMULATED HOLD · NO REAL MONEY) [{lang}] ===")
    rewards.evaluate_transaction(rewards.TransactionEvent(
        event_id="demo-1", txn_id="demo-txn-1", user_id="demo-baya", direction="debit", txn_type="merchant_payment",
        amount=Decimal("85.000"), status="completed", occurred_at=utcnow()))
    step("Baya's first supermarket payment with the wallet -> first reward (amount doesn't matter)")

    o = c.post("/api/v1/escrow", headers=H["amine"], json={
        "creator_role": "seller", "title": "Sac en cuir (synthetic)", "amount": "320.000",
        "seller_label": "Boutique Amine (synthetic)", "delivery_days": 5}).json()
    print(f"\n--- Amine creates the order and shares: {o['share_payload']}")
    o = c.post("/api/v1/escrow/join", headers=H["baya"],
               json={"reference": o["reference"], "invite_code": o["invite_code"]}).json()
    step("Baya joins with the invite code", o)
    bad = c.post(f"/api/v1/escrow/{o['id']}/transition", headers=H["baya"],
                 json={"action": "fund", "confirm_amount": "230.000", "confirm_reference": o["reference"]}).json()
    print(f"\n--- Handshake: a wrong amount is refused -> {bad['detail']['code']}")
    o = c.post(f"/api/v1/escrow/{o['id']}/transition", headers=H["baya"],
               json={"action": "fund", "confirm_amount": "320.000", "confirm_reference": o["reference"]}).json()
    step(f"Baya confirms the exact terms; the payment is held (simulated {o['hold_reference']})", o)
    code = o["handover_code"]
    o = c.post(f"/api/v1/escrow/{o['id']}/transition", headers=H["amine"],
               json={"action": "mark_delivered", "handover_code": code}).json()
    step(f"At the door Baya gives her handover code {code}: delivered + confirmed + released", o)
    print("  history: " + " -> ".join(f"{h['action']}({h['actor_role']})" for h in o["history"]))

    o2 = c.post("/api/v1/escrow", headers=H["shop2"], json={
        "creator_role": "seller", "title": "Écouteurs (synthetic)", "amount": "60.000",
        "seller_label": "Shop 2 (synthetic)", "delivery_days": 3}).json()
    c.post("/api/v1/escrow/join", headers=H["baya"], json={"reference": o2["reference"], "invite_code": o2["invite_code"]})
    c.post(f"/api/v1/escrow/{o2['id']}/transition", headers=H["baya"],
           json={"action": "fund", "confirm_amount": "60.000", "confirm_reference": o2["reference"]})
    inbox.clear()
    with session_scope() as s:
        escrow.process_timeouts(s, utcnow() + timedelta(days=4))
    o2 = c.get(f"/api/v1/escrow/{o2['id']}", headers=H["baya"]).json()
    step("Shop 2 never delivers: after the deadline Baya is refunded automatically", o2)

    s = c.get("/api/v1/rewards", headers=H["baya"]).json()
    print(f"\n--- Baya's rewards: {s['points']} points · level {s['level_title']} · "
          f"badges {[b['title'] for b in s['badges']]}")
    print(f"  {s['next_level_hint']}\n  {s['disclaimer']}\n  {o['disclaimer']}\n")


if __name__ == "__main__":
    main()
