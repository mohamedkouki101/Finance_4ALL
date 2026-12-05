"""THROWAWAY SPIKE - USSD flow test for FinForAll.

Not prototype code. In-memory fake accounts, synthetic data only, no Fineract.
Speaks the Africa's Talking USSD format:
  POST /ussd  (form fields: sessionId, serviceCode, phoneNumber, text)
  reply text/plain starting with "CON " (continue) or "END " (finish).
GET / serves a small phone simulator page for local testing.

Run:  python ussd_spike.py          -> http://localhost:8000
"""

import json
import secrets
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

# --- Push alerts via ntfy.sh (NOT SMS: labelled as push notification) -------
# Topic names act as passwords on the public ntfy.sh server, so they are random
# and kept in a local file (stable across restarts).
TOPIC_FILE = Path(__file__).parent / "ntfy_topic.txt"
if not TOPIC_FILE.exists():
    TOPIC_FILE.write_text("finforall-" + secrets.token_hex(6), encoding="utf-8")
TOPIC_BASE = TOPIC_FILE.read_text(encoding="utf-8").strip()


def topic_for(phone: str) -> str:
    return f"{TOPIC_BASE}-{ACCOUNTS[phone]['name'].lower()}"


def _post_alert(topic: str, title: str, message: str):
    req = urllib.request.Request(
        f"https://ntfy.sh/{topic}", data=message.encode("utf-8"), method="POST",
        headers={"Title": title, "Tags": "moneybag", "Priority": "high"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            print(f"[alert] {topic.rsplit('-', 1)[-1]} -> ntfy {r.status}")
    except Exception as e:  # alert failure must never break a transfer
        print(f"[alert] {topic.rsplit('-', 1)[-1]} FAILED: {e}")


def send_alert(phone: str, title: str, message: str):
    threading.Thread(target=_post_alert, args=(topic_for(phone), title, message), daemon=True).start()

DEMO_PIN = "1234"          # demo-only, same for every synthetic user
MAX_PIN_TRIES = 3
MAX_SEND_DT = 200          # conservative demo limit

# Synthetic accounts, keyed by phone number (balances in DT).
ACCOUNTS = {
    "+21698123456": {"name": "Baya", "balance": 412.500},
    "+21650111222": {"name": "Sami", "balance": 1280.000},
}
RECEIPTS = []


def fmt(dt: float) -> str:
    return f"{dt:.3f} DT"


def check_pin(attempts: list[str]):
    """Return 'ok', 'retry' (with tries left) or 'locked' given PIN entries so far."""
    for i, p in enumerate(attempts[:MAX_PIN_TRIES]):
        if p == DEMO_PIN:
            return "ok", attempts[i + 1:]
    if len(attempts) >= MAX_PIN_TRIES:
        return "locked", []
    return "retry", MAX_PIN_TRIES - len(attempts)


def pin_prompt(attempts):
    if not attempts:
        return "CON Entrez votre PIN:"
    return f"CON PIN incorrect. Essais restants: {MAX_PIN_TRIES - len(attempts)}\nEntrez votre PIN:"


def handle(phone: str, text: str) -> str:
    acct = ACCOUNTS.get(phone)
    if acct is None:
        return "END Numero non inscrit (demo: +21698123456 ou +21650111222)."

    parts = text.split("*") if text else []
    if not parts:
        return ("CON FinForAll (SIMULATION)\n"
                "1 Solde\n2 Envoyer\n3 Bilan du jour\n0 Langue")

    choice, rest = parts[0], parts[1:]

    if choice == "1":  # Balance: PIN attempts
        state, extra = check_pin(rest)
        if state == "ok":
            return f"END Solde: {fmt(acct['balance'])}\n(donnees fictives)"
        if state == "locked":
            return "END PIN bloque apres 3 essais. Contactez le support."
        return pin_prompt(rest)

    if choice == "2":  # Send: recipient, amount, confirm, PIN attempts
        if len(rest) == 0:
            return "CON Numero du destinataire (ex 50111222):"
        to = "+216" + rest[0][-8:]
        if to not in ACCOUNTS or to == phone:
            return "END Destinataire inconnu (demo: 50111222 ou 98123456)."
        if len(rest) == 1:
            return f"CON Montant en DT (max {MAX_SEND_DT}):"
        try:
            amount = float(rest[1].replace(",", "."))
        except ValueError:
            return "END Montant invalide."
        if not 0 < amount <= MAX_SEND_DT:
            return f"END Montant hors limite (1-{MAX_SEND_DT} DT)."
        if amount > acct["balance"]:
            return "END Solde insuffisant."
        if len(rest) == 2:
            return (f"CON Envoyer {fmt(amount)} a {ACCOUNTS[to]['name']} "
                    f"({to[-8:-3]}xxx)?\n1 Oui\n2 Non")
        if rest[2] != "1":
            return "END Operation annulee."
        state, _ = check_pin(rest[3:])
        if state == "locked":
            return "END PIN bloque apres 3 essais. Aucun envoi."
        if state == "retry":
            return pin_prompt(rest[3:])
        acct["balance"] -= amount
        ACCOUNTS[to]["balance"] += amount
        ref = f"FF-{1000 + len(RECEIPTS) + 1}"
        RECEIPTS.append({"ref": ref, "from": phone, "to": to, "amount": amount})
        send_alert(phone, "FinForAll - envoi (simulation)",
                   f"Vous avez envoye {fmt(amount)} a {ACCOUNTS[to]['name']}. "
                   f"Ref {ref}. Solde: {fmt(acct['balance'])}.")
        send_alert(to, "FinForAll - argent recu (simulation)",
                   f"Vous avez recu {fmt(amount)} de {acct['name']}. "
                   f"Ref {ref}. Solde: {fmt(ACCOUNTS[to]['balance'])}.")
        return (f"END Envoye {fmt(amount)} a {ACCOUNTS[to]['name']}.\n"
                f"Ref {ref}. Nouveau solde {fmt(acct['balance'])}.")

    if choice == "3":
        return ("END Bilan du jour (fictif):\n"
                "Depense 23.000 DT: alimentation 15, transport 8.\n"
                "Objectif epargne: 40% atteint.")

    if choice == "0":
        if not rest:
            return "CON Langue:\n1 Francais\n2 Arabe"
        return "END Langue enregistree (spike: menus en francais seulement)."

    return "END Choix invalide."


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="text/plain; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            page = (Path(__file__).parent / "phone.html").read_text(encoding="utf-8")
            return self._send(200, page, "text/html; charset=utf-8")
        if self.path == "/receipts":
            return self._send(200, json.dumps({"accounts": ACCOUNTS, "receipts": RECEIPTS}, indent=2),
                              "application/json")
        self._send(404, "not found")

    def do_POST(self):
        if self.path != "/ussd":
            return self._send(404, "not found")
        length = int(self.headers.get("Content-Length", 0))
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        phone = form.get("phoneNumber", "")
        reply = handle(phone, form.get("text", ""))
        # Log only the menu path depth, never PIN digits.
        print(f"[ussd] session={form.get('sessionId', '?')[:8]} phone=...{phone[-3:]} "
              f"steps={len(form.get('text', '').split('*')) if form.get('text') else 0} -> {reply[:3]}")
        self._send(200, reply)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("USSD spike on http://localhost:8000  (POST /ussd, GET /receipts)")
    for p in ACCOUNTS:
        print(f"  ntfy topic for {ACCOUNTS[p]['name']}: {topic_for(p)}")
    HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
