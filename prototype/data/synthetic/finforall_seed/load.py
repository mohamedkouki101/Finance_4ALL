"""Load the synthetic plan into a local Fineract through its REST API only.

Usage (from prototype/data/synthetic):
    python3 -m finforall_seed.load                # generate (end = today) + load
    python3 -m finforall_seed.load --end 2026-12-05
    python3 -m finforall_seed.load --dry-run      # generate files only, touch nothing

Idempotent: setup and parties are looked up by name / externalId ("SYN-...") before being
created, and transactions are loaded only into wallets that have none yet. A partial
transaction load is NOT resumed: wipe Fineract (`docker compose ... down -v`) and reload.

Outputs (prototype/data/synthetic/out/, git-ignored, regenerated on every run):
    plan.json              every synthetic transaction + simulated failed/pending events
    expected_totals.json   ground-truth totals per persona/month (for backend tests)
    load_report.json       SYN keys -> Fineract client/account/transaction ids
Persona wallet passwords are kept in prototype/.env (SEED_PASSWORD_<USER>), never printed
by default and never written to out/.

Wallet logins use the Mifos self-service plugin's own sign-up flow (Fineract core has no
self-service API): POST self/registration -> the plugin emails a one-time code -> the loader
reads it from the local Mailpit inbox (simulated email, nothing leaves this PC) -> POST
self/registration/user. Each login is then checked with POST self/authentication.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import string
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from .catalog import ALL_PARTIES, BY_KEY, PERSONAS, SEED_VERSION
from .fineract import DATE_FMT, LOCALE, Fineract, FineractError
from .generate import DEFAULT_SEED, Plan, build_plan, expected_totals

HERE = Path(__file__).resolve().parent.parent          # prototype/data/synthetic
PROTOTYPE = HERE.parent.parent                         # prototype/
OUT = HERE / "out"
ENV_FILE = PROTOTYPE / ".env"

PRODUCT_NAME = "FINFORALL Wallet (synthetic)"
PRODUCT_SHORT = "FFW"
CASH_AGENT = "Cash agent (simulated)"
SELF_SERVICE_ROLE = "Self Service User"
SMTP_HOST, SMTP_PORT = "mailpit", "1025"       # compose service, internal network only
# Same grants as the public Mifos demo's Self Service User role, minus its exchange-rate /
# transfer-fee codes (demo-server extensions that this Fineract build doesn't have).
SELF_SERVICE_PERMISSIONS = [
    "READ_CLIENTIMAGE", "READ_LOANPRODUCT", "READ_CLIENT", "UPDATE_SSBENEFICIARYTPT",
    "LINK_ACCOUNT_TO_POCKET", "WITHDRAW_LOAN", "CREATE_ACCOUNTTRANSFER", "CREATE_SSBENEFICIARYTPT",
    "READ_REPORT", "READ_SAVINGSACCOUNT", "READ_SAVINGSACCOUNTCHARGE", "CREATE_LOAN",
    "CREATE_CLIENTIMAGE", "UPDATE_LOAN", "READ_OFFICE", "READ_LOAN", "READ_CLIENTCHARGE",
    "READ_SAVINGSPRODUCT", "UPDATE_SAVINGSACCOUNT", "READ_SSBENEFICIARYTPT",
    "CREATE_SAVINGSACCOUNT", "DELINK_ACCOUNT_FROM_POCKET", "DELETE_SSBENEFICIARYTPT",
    "DELETE_CLIENTIMAGE",
]


# --- env ----------------------------------------------------------------------------------
def read_env(path: Path = ENV_FILE) -> dict[str, str]:
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def strong_password(length: int = 16) -> str:
    """Meets Fineract's 'strong' policy: 12-50 chars, upper, lower, digit, special,
    no spaces and no consecutive repeated characters."""
    specials = "!@#%^*-_+=?"
    alphabet = string.ascii_letters + string.digits + specials
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.isupper() for c in pw) and any(c.islower() for c in pw)
                and any(c.isdigit() for c in pw) and any(c in specials for c in pw)
                and all(a != b for a, b in zip(pw, pw[1:]))):
            return pw


def persona_passwords(env: dict[str, str]) -> dict[str, str]:
    """Reuse SEED_PASSWORD_<USER> from .env, generate and append any that are missing."""
    out, new_lines = {}, []
    for p in PERSONAS:
        k = f"SEED_PASSWORD_{p.username.upper()}"
        if env.get(k):
            out[p.username] = env[k]
        else:
            out[p.username] = strong_password()
            new_lines.append(f"{k}={out[p.username]}")
    if new_lines:
        with ENV_FILE.open("a", encoding="utf-8") as f:
            f.write("\n# Synthetic persona wallet logins (seed loader). Local only, never commit.\n")
            f.write("\n".join(new_lines) + "\n")
    return out


# --- setup ----------------------------------------------------------------------------------
def ensure_setup(fx: Fineract) -> dict:
    cur = fx.get("currencies")
    selected = [c["code"] for c in cur.get("selectedCurrencyOptions", [])]
    if "TND" not in selected:
        fx.put("currencies", {"currencies": selected + ["TND"]})
        print("  enabled currency TND")

    pts = fx.get("paymenttypes")
    cash = next((p for p in pts if p["name"] == CASH_AGENT), None)
    if not cash:
        res = fx.post("paymenttypes", {"name": CASH_AGENT, "description": "Synthetic cash-in/out agent",
                                       "isCashPayment": True, "position": len(pts) + 1})
        cash = {"id": res["resourceId"]}
        print("  created payment type", CASH_AGENT)

    prods = fx.get("savingsproducts")
    prod = next((p for p in prods if p["name"] == PRODUCT_NAME), None)
    if not prod:
        res = fx.post("savingsproducts", {
            "name": PRODUCT_NAME, "shortName": PRODUCT_SHORT,
            "description": "Synthetic e-wallet product for the FINFORALL prototype. No real money.",
            "currencyCode": "TND", "digitsAfterDecimal": 3, "inMultiplesOf": 0,
            "nominalAnnualInterestRate": 0, "interestCompoundingPeriodType": 1,
            "interestPostingPeriodType": 4, "interestCalculationType": 1,
            "interestCalculationDaysInYearType": 365, "accountingRule": 1, "locale": LOCALE,
        })
        prod = {"id": res["resourceId"]}
        print("  created savings product", PRODUCT_NAME)

    roles = fx.get("roles")
    role = next(r for r in roles if r["name"] == SELF_SERVICE_ROLE)
    granted = {p["code"] for p in fx.get(f"roles/{role['id']}/permissions")["permissionUsageData"]
               if p.get("selected")}
    missing = [c for c in SELF_SERVICE_PERMISSIONS if c not in granted]
    if missing:
        fx.put(f"roles/{role['id']}/permissions", {"permissions": {c: True for c in missing}})
        print(f"  granted {len(missing)} permissions to role '{SELF_SERVICE_ROLE}'")

    # Self-service sign-up codes go to the local Mailpit catcher (compose service `mailpit`).
    smtp = {x["name"]: x["value"] for x in fx.get("externalservice/SMTP")}
    if smtp.get("host") != SMTP_HOST or str(smtp.get("port")) != SMTP_PORT:
        fx.put("externalservice/SMTP", {
            "host": SMTP_HOST, "port": SMTP_PORT, "useTLS": "false",
            # Mailpit accepts any login; this is not a secret.
            "username": "fineract", "password": "mail-catcher-accepts-anything",
            "fromEmail": "no-reply@finforall.invalid", "fromName": "FINFORALL (simulated email)"})
        print(f"  pointed Fineract email at the local catcher ({SMTP_HOST}:{SMTP_PORT}, simulated)")
    return {"cash_payment_type_id": cash["id"], "product_id": prod["id"], "role_id": role["id"]}


# --- parties ----------------------------------------------------------------------------------
def ensure_party(fx: Fineract, party, product_id: int, start: date) -> dict:
    found = fx.get(f"clients?externalId={party.external_id}")
    items = found.get("pageItems", []) if isinstance(found, dict) else found
    if items:
        client_id = items[0]["id"]
    else:
        opened = (start - timedelta(days=2)).isoformat()
        body = {"officeId": 1, "externalId": party.external_id, "active": True,
                "activationDate": opened, "submittedOnDate": opened,
                "dateFormat": DATE_FMT, "locale": LOCALE}
        if party.is_entity:
            body.update({"legalFormId": 2, "fullname": party.display_name})
        else:
            body.update({"legalFormId": 1, "firstname": party.firstname, "lastname": party.lastname})
        client_id = fx.post("clients", body)["clientId"]

    wallet_ext = f"SYN-W-{party.key}"
    accounts = fx.get(f"clients/{client_id}/accounts").get("savingsAccounts", [])
    acc = next((a for a in accounts if a.get("externalId") == wallet_ext), None)
    opened = (start - timedelta(days=1)).isoformat()
    if acc:
        account_id = acc["id"]
    else:
        account_id = fx.post("savingsaccounts", {
            "clientId": client_id, "productId": product_id, "externalId": wallet_ext,
            "submittedOnDate": opened, "dateFormat": DATE_FMT, "locale": LOCALE})["savingsId"]
    # Finish a wallet left half-done by an interrupted run (submitted -> approved -> active).
    status = fx.get(f"savingsaccounts/{account_id}")["status"]
    if status.get("submittedAndPendingApproval"):
        fx.post(f"savingsaccounts/{account_id}?command=approve",
                {"approvedOnDate": opened, "dateFormat": DATE_FMT, "locale": LOCALE})
        status = {"approved": True}
    if status.get("approved") and not status.get("active"):
        fx.post(f"savingsaccounts/{account_id}?command=activate",
                {"activatedOnDate": opened, "dateFormat": DATE_FMT, "locale": LOCALE})
    account_no = fx.get(f"clients/{client_id}")["accountNo"]
    return {"client_id": client_id, "account_id": account_id, "account_no": account_no}


def find_selfservice_user(fx: Fineract, username: str) -> dict | None:
    users = fx.get("selfservice/users")          # plugin admin API (READ_SELFSERVICEUSER)
    items = users.get("pageItems", users) if isinstance(users, dict) else users
    return next((u for u in items if u.get("username") == username), None)


def read_signup_code(mailpit: str, email: str, after: float, timeout: float = 30) -> tuple[int, str]:
    """Newest 'Authorization Code' mail to `email` received after `after` -> (requestId, code)."""
    q = urllib.request.quote(f'to:"{email}" subject:"Authorization Code"')
    deadline = time.time() + timeout
    while time.time() < deadline:
        found = json.load(urllib.request.urlopen(f"{mailpit}/api/v1/search?query={q}", timeout=10))
        for m in found.get("messages", []):          # newest first
            created = m["Created"].replace("Z", "+00:00")
            if datetime.fromisoformat(created).timestamp() < after - 5:
                break
            text = json.load(urllib.request.urlopen(f"{mailpit}/api/v1/message/{m['ID']}", timeout=10))["Text"]
            rid = re.search(r"Request ID:\W*(\d+)", text)
            code = re.search(r"Authorization Code:\W*([0-9a-fA-F-]{36})", text)
            if rid and code:
                return int(rid.group(1)), code.group(1)
        time.sleep(1)
    raise RuntimeError(f"no sign-up code for {email} in Mailpit ({mailpit}) after {timeout:.0f}s; "
                       "is the `mailpit` service running?")


def anonymous_post(fx: Fineract, path: str, body: dict) -> None:
    try:
        fx.call("POST", path, body, auth="")
    except json.JSONDecodeError:                 # 2xx with a plain-text body
        pass


def ensure_user(fx: Fineract, party, client: dict, password: str, mailpit: str) -> int:
    """Wallet login for a persona, linked to its client (user_id = Fineract client id)."""
    u = find_selfservice_user(fx, party.username)
    if not u:
        email = f"{party.username}@finforall.invalid"
        t0 = time.time()
        anonymous_post(fx, "self/registration", {
            "accountNumber": client["account_no"], "firstName": party.firstname,
            "lastName": party.lastname, "username": party.username, "password": password,
            "email": email, "authenticationMode": "email"})
        request_id, code = read_signup_code(mailpit, email, t0)
        anonymous_post(fx, "self/registration/user", {"requestId": request_id, "authenticationToken": code})
        u = find_selfservice_user(fx, party.username)
        if not u:
            raise RuntimeError(f"sign-up confirmed but no self-service user '{party.username}' found")
    if not u.get("enabled"):
        # The plugin leaves new sign-ups disabled until onboarding/KYC finishes. These are
        # synthetic personas with nothing to verify, so staff activate them (plugin admin API).
        fx.put(f"selfservice/users/{u['id']}/activate", {})
    return u["id"]


def check_login(fx: Fineract, username: str, password: str, client_id: int) -> None:
    """The same call Mifos Pay makes at login; the user must see exactly its own client."""
    me = fx.call("POST", "self/authentication", {"username": username, "password": password}, auth="")
    clients = fx.call("GET", "self/clients", auth=Fineract.basic(username, password))
    ids = [c["id"] for c in (clients.get("pageItems", []) if isinstance(clients, dict) else clients)]
    if not me.get("authenticated") or ids != [client_id]:
        raise RuntimeError(f"login check failed for '{username}': authenticated={me.get('authenticated')}, "
                           f"clients={ids}, expected [{client_id}]")


# --- transactions ----------------------------------------------------------------------------------
def account_has_transactions(fx: Fineract, account_id: int) -> bool:
    acc = fx.get(f"savingsaccounts/{account_id}?associations=transactions")
    return bool(acc.get("transactions"))


def load_transactions(fx: Fineract, plan: Plan, ids: dict, cash_pt: int) -> dict:
    txn_ids = {}
    total = len(plan.txns)
    for i, t in enumerate(plan.txns, 1):
        d = t.on.isoformat()
        note = f"{t.note} [{t.key}]"
        if t.kind in ("deposit", "withdrawal"):
            who = t.dst if t.kind == "deposit" else t.src
            acc = ids[who]["account_id"]
            res = fx.post(f"savingsaccounts/{acc}/transactions?command={t.kind}", {
                "transactionDate": d, "transactionAmount": f"{t.amount:.3f}",
                "paymentTypeId": cash_pt, "receiptNumber": t.key, "note": note,
                "dateFormat": DATE_FMT, "locale": LOCALE})
            txn_ids[t.key] = {"account_id": acc, "transaction_id": res["resourceId"]}
            if t.undo:
                fx.post(f"savingsaccounts/{acc}/transactions/{res['resourceId']}?command=undo", {})
                txn_ids[t.key]["undone"] = True
        else:
            s, r = ids[t.src], ids[t.dst]
            res = fx.post("accounttransfers", {
                "fromOfficeId": 1, "fromClientId": s["client_id"], "fromAccountType": 2,
                "fromAccountId": s["account_id"], "toOfficeId": 1, "toClientId": r["client_id"],
                "toAccountType": 2, "toAccountId": r["account_id"], "transferDate": d,
                "transferAmount": f"{t.amount:.3f}", "transferDescription": note,
                "dateFormat": DATE_FMT, "locale": LOCALE})
            txn_ids[t.key] = {"account_transfer_id": res["resourceId"]}
        if i % 50 == 0 or i == total:
            print(f"  transactions {i}/{total}")
    return txn_ids


# --- main ----------------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--end", type=date.fromisoformat, default=None, help="last day of history (default today)")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--dry-run", action="store_true", help="write plan files only, don't call Fineract")
    args = ap.parse_args(argv)

    plan = build_plan(args.seed, args.end)
    OUT.mkdir(exist_ok=True)
    (OUT / "plan.json").write_text(json.dumps(plan.to_json(), ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "expected_totals.json").write_text(
        json.dumps(expected_totals(plan), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"plan {SEED_VERSION}: {len(plan.txns)} transactions, {len(plan.sim_events)} simulated events, "
          f"{plan.start} -> {plan.end}")
    if args.dry_run:
        return 0

    env = {**read_env(), **{k: v for k, v in os.environ.items() if k.startswith(("FINERACT_", "SEED_", "MAILPIT_"))}}
    port = env.get("FINERACT_HTTP_PORT", "8090")
    fx = Fineract(env.get("FINERACT_BASE_URL", f"http://localhost:{port}/fineract-provider/api/v1"),
                  env.get("FINERACT_TENANT", "default"),
                  env.get("FINERACT_ADMIN_USER", "mifos"), env.get("FINERACT_ADMIN_PASSWORD", "password"))

    print("setup:")
    setup = ensure_setup(fx)
    print("parties:")
    ids = {p.key: ensure_party(fx, p, setup["product_id"], plan.start) for p in ALL_PARTIES}
    print(f"  {len(ids)} clients with wallets")

    print("wallet logins:")
    mailpit = env.get("MAILPIT_URL", f"http://localhost:{env.get('MAILPIT_UI_PORT', '8025')}")
    passwords = persona_passwords(env)
    users = {}
    for p in PERSONAS:
        users[p.username] = ensure_user(fx, p, ids[p.key], passwords[p.username], mailpit)
        check_login(fx, p.username, passwords[p.username], ids[p.key]["client_id"])
    print(f"  {len(users)} logins work via self/authentication (passwords in prototype/.env)")

    loaded = [k for k, v in ids.items() if account_has_transactions(fx, v["account_id"])]
    if loaded:
        print(f"transactions: skipped, {len(loaded)} wallets already have history "
              f"(wipe with `down -v` to reload)")
        txn_ids = None
    else:
        print("transactions:")
        txn_ids = load_transactions(fx, plan, ids, setup["cash_payment_type_id"])

    report = {"synthetic": True, "seed": plan.seed, "seed_version": SEED_VERSION,
              "start": plan.start.isoformat(), "end": plan.end.isoformat(), "setup": setup,
              "parties": {k: {**v, "external_id": BY_KEY[k].external_id, "name": BY_KEY[k].display_name}
                          for k, v in ids.items()},
              "users": {u: {"user_id": uid, "client_id": ids[p.key]["client_id"]}
                        for p in PERSONAS for u, uid in users.items() if u == p.username}}
    if txn_ids is not None:
        report["transactions"] = txn_ids
    (OUT / "load_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("done. report:", OUT / "load_report.json")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FineractError as e:
        print("Fineract error:", e, file=sys.stderr)
        sys.exit(2)
    except RuntimeError as e:
        print("error:", e, file=sys.stderr)
        sys.exit(3)
