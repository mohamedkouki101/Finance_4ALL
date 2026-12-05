"""Load the synthetic seed history into Fineract through its REST API (roadmap 0.3). SYNTHETIC data only.

Run once from prototype/backend (reads prototype/.env values from the environment):
    python -m mifos_integration.seed_loader

Every endpoint and field below was checked against the running Fineract's OpenAPI spec (/fineract-provider/fineract.json):
  PUT  /currencies {currencies}                       POST /savingsproducts
  POST /roles, PUT /roles/{id}/permissions            POST /users
  GET  /clients?externalId=, POST /clients            GET /savingsaccounts?externalId=, POST /savingsaccounts
  POST /savingsaccounts/{id}?command=approve|activate POST /savingsaccounts/{id}/transactions?command=deposit|withdrawal
  POST /savingsaccounts/{id}/transactions/{txId}?command=undo

Uses the ADMIN login (FINERACT_ADMIN_*) only here. The backend itself uses a read-only service account.
Re-runnable: clients, accounts and transactions are found by externalId and never created twice.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from .client import FineractClient, FineractError

PROTOTYPE = Path(__file__).resolve().parents[2]
PRODUCT_NAME = "FINFORALL e-wallet (simulated)"
ROLE_NAME = "FINFORALL read-only service"
READ_PERMISSIONS = ("READ_CLIENT", "READ_SAVINGSACCOUNT")
DATE_FMT = {"dateFormat": "dd MMMM yyyy", "locale": "en"}


def fmt(d: date) -> str:
    return d.strftime("%d %B %Y")


def _seed():
    spec = importlib.util.spec_from_file_location("generate_seed", PROTOTYPE / "data" / "synthetic" / "generate_seed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ensure_tnd(c: FineractClient) -> None:
    selected = [x["code"] for x in c.get("/currencies").get("selectedCurrencyOptions", [])]
    if "TND" not in selected:
        c.put("/currencies", {"currencies": selected + ["TND"]})


def ensure_product(c: FineractClient) -> int:
    for p in c.get("/savingsproducts"):
        if p["name"] == PRODUCT_NAME:
            return p["id"]
    return c.post("/savingsproducts", {
        "name": PRODUCT_NAME, "shortName": "FFW", "description": "Synthetic e-wallet for the FINFORALL demo. No real money.",
        "currencyCode": "TND", "digitsAfterDecimal": 3, "inMultiplesOf": 0,
        "nominalAnnualInterestRate": 0, "interestCompoundingPeriodType": 1, "interestPostingPeriodType": 4,
        "interestCalculationType": 1, "interestCalculationDaysInYearType": 365,
        "accountingRule": 1, "allowOverdraft": False, "locale": "en",
    })["resourceId"]


def ensure_service_account(c: FineractClient, username: str, password: str) -> None:
    """Least privilege: the backend can only read clients and savings accounts."""
    role_id = next((r["id"] for r in c.get("/roles") if r["name"] == ROLE_NAME), None)
    if role_id is None:
        role_id = c.post("/roles", {"name": ROLE_NAME, "description": "FINFORALL backend: read-only"})["resourceId"]
        c.put(f"/roles/{role_id}/permissions", {"permissions": {p: True for p in READ_PERMISSIONS}})
    if not any(u["username"] == username for u in c.get("/users")):
        c.post("/users", {
            "username": username, "firstname": "FINFORALL", "lastname": "Service", "email": "service@example.invalid",
            "officeId": 1, "roles": [role_id], "password": password, "repeatPassword": password,
            "sendPasswordToEmail": False, "passwordNeverExpires": True,
        })


def ensure_client(c: FineractClient, persona: dict, start: date) -> int:
    external_id = f"finforall-{persona['id']}"
    found = c.get("/clients", params={"externalId": external_id}).get("pageItems", [])
    if found:
        return found[0]["id"]
    return c.post("/clients", {
        "officeId": 1, "legalFormId": 1, "firstname": persona["name"].split()[0], "lastname": "(synthetic)",
        "externalId": external_id, "active": True, "activationDate": fmt(start), "submittedOnDate": fmt(start), **DATE_FMT,
    })["resourceId"]


def ensure_account(c: FineractClient, client_id: int, product_id: int, persona: str, start: date) -> int:
    external_id = f"finforall-wallet-{persona}"
    found = c.get("/savingsaccounts", params={"externalId": external_id}).get("pageItems", [])
    if found:
        return found[0]["id"]
    account_id = c.post("/savingsaccounts", {
        "clientId": client_id, "productId": product_id, "externalId": external_id, "submittedOnDate": fmt(start), **DATE_FMT,
    })["savingsId"]
    c.post(f"/savingsaccounts/{account_id}", {"approvedOnDate": fmt(start), **DATE_FMT}, params={"command": "approve"})
    c.post(f"/savingsaccounts/{account_id}", {"activatedOnDate": fmt(start), **DATE_FMT}, params={"command": "activate"})
    return account_id


def load_history(c: FineractClient, account_id: int, rows: list[dict], today: date) -> int:
    # Rebuild what is already in Fineract (a previous run may have stopped part-way).
    history = c.get(f"/savingsaccounts/{account_id}", params={"associations": "transactions"}).get("transactions", [])
    ids = {t["externalId"]: t["id"] for t in history if t.get("externalId")}
    reversed_ids = {t["id"] for t in history if t.get("reversed")}
    posted = 0
    settled = [r for r in rows if r["status"] == "completed" and r["type"] != "reversal"]
    for row in sorted(settled, key=lambda r: -r["days_ago"]):  # oldest first, so the balance never dips below zero
        if row["id"] in ids:
            continue
        command = "deposit" if row["direction"] == "credit" else "withdrawal"
        result = c.post(f"/savingsaccounts/{account_id}/transactions", {
            "transactionDate": fmt(today - timedelta(days=row["days_ago"])), "transactionAmount": float(row["amount"]),
            "paymentTypeId": 1, "note": row["description"], "externalId": row["id"], **DATE_FMT,
        }, params={"command": command})
        ids[row["id"]] = result["resourceId"]
        posted += 1
    for r in rows:  # a reversal in the seed = undo of the original payment in Fineract
        if (r["type"] == "reversal" and r["status"] == "completed" and r["reverses"] in ids
                and ids[r["reverses"]] not in reversed_ids):
            c.post(f"/savingsaccounts/{account_id}/transactions/{ids[r['reverses']]}", {}, params={"command": "undo"})
    return posted


def save_mapping(rows: list[tuple[str, int, int]]) -> None:
    url = os.environ.get("FINFORALL_DATABASE_URL", "")
    if not url:
        print("FINFORALL_DATABASE_URL not set: mapping not saved")
        return
    from storage.db import Database
    from storage.migrate import migrate

    db = Database(url)
    migrate(db)
    with db.connect() as conn:
        for user_id, client_id, savings_id in rows:
            conn.execute(
                """INSERT INTO user_account_map (user_id, fineract_client_id, fineract_savings_id) VALUES (%s, %s, %s)
                   ON CONFLICT (user_id) DO UPDATE SET fineract_client_id = EXCLUDED.fineract_client_id,
                   fineract_savings_id = EXCLUDED.fineract_savings_id""",
                (user_id, client_id, savings_id),
            )


def main() -> int:
    admin = FineractClient(
        base_url=os.environ.get("FINERACT_BASE_URL", "https://localhost:8443/fineract-provider/api/v1"),
        tenant=os.environ.get("FINERACT_TENANT", "default"),
        username=os.environ["FINERACT_ADMIN_USERNAME"], password=os.environ["FINERACT_ADMIN_PASSWORD"],
        verify_tls=os.environ.get("FINERACT_VERIFY_TLS", "true").lower() != "false",
        timeout=120,  # first writes on a cold Fineract can be slow
    )
    if not admin.healthy():
        print("Fineract is not reachable or not ready yet.")
        return 1
    data = _seed().generate()
    today = date.today()
    ensure_tnd(admin)
    product_id = ensure_product(admin)
    ensure_service_account(admin, os.environ["FINERACT_USERNAME"], os.environ["FINERACT_PASSWORD"])
    mapping = []
    for persona in data["personas"]:
        rows = [t for t in data["transactions"] if t["persona"] == persona["id"]]
        start = today - timedelta(days=max([r["days_ago"] for r in rows] + [0]) + 1)
        client_id = ensure_client(admin, persona, start)
        account_id = ensure_account(admin, client_id, product_id, persona["id"], start)
        posted = load_history(admin, account_id, rows, today)
        mapping.append((persona["id"], client_id, account_id))
        print(f"{persona['id']:<11} client {client_id:<4} account {account_id:<4} +{posted} transactions")
    save_mapping(mapping)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FineractError as exc:
        print(f"Fineract refused a request: {exc} {exc.body}")
        sys.exit(2)
