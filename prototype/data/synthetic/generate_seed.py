"""FINFORALL synthetic seed data (CLAUDE.md §8, roadmap 0.3). SYNTHETIC — never mix with real data.

One source of truth for every feature:
  seed/personas.json       who the demo users are (test scenarios, not stereotypes)
  seed/transactions.json   wallet history with type, status, ground-truth category and edge-case tags
  seed/transactions.csv    same rows, for spreadsheets
  personas/<id>.json       derived view for the Fit feature: settled payments as (id, category, amount, days_ago)

Deterministic (fixed seed) and dated in `days_ago`, so results never depend on the calendar.
Run from prototype/:  python data/synthetic/generate_seed.py
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 20261205

CREDIT_TYPES = {"deposit", "transfer_in", "refund", "reversal"}
FIELDS = ["id", "persona", "days_ago", "time", "type", "direction", "amount", "currency", "status",
          "category", "description", "counterparty", "reverses", "tags", "simulated"]

PERSONAS = [
    {"id": "baya", "name": "Baya", "region": "Kairouan", "phone": "+216 00 000 001",
     "story": "Seasonal farm worker. Harvest pay in bursts, travels to farms by louage, cash-outs at an agent."},
    {"id": "producer", "name": "Small producer", "region": "Sidi Bouzid", "phone": "+216 00 000 002",
     "story": "Olives and a few sheep. Sells at the weekly souk, buys seeds and fertilizer each season."},
    {"id": "shopkeeper", "name": "Neighbourhood grocery", "region": "Sfax", "phone": "+216 00 000 003",
     "story": "Many small customer payments every day, pays stock and rent."},
    {"id": "parent", "name": "Parent", "region": "Gafsa", "phone": "+216 00 000 004",
     "story": "Day work paid weekly, pays school fees at the start of each term."},
    {"id": "newuser", "name": "New user", "region": "Tunis", "phone": "+216 00 000 005",
     "story": "Opened the wallet two weeks ago: a short history must never be a penalty."},
    {"id": "empty", "name": "Empty wallet", "region": "Bizerte", "phone": "+216 00 000 006",
     "story": "Account opened, no transactions yet."},
]


class Book:
    """Collects one persona's events; ids are assigned in chronological order."""

    def __init__(self, persona: str, rng: random.Random):
        self.persona, self.rng, self.rows = persona, rng, []

    def add(self, type_, category, amount, days_ago, description, counterparty,
            status="completed", tags=(), reverses=None, time=None):
        self.rows.append({
            "persona": self.persona, "days_ago": days_ago,
            "time": time or f"{self.rng.randint(7, 20):02d}:{self.rng.randint(0, 59):02d}",
            "type": type_, "direction": "credit" if type_ in CREDIT_TYPES else "debit",
            "amount": f"{amount:.3f}", "currency": "TND", "status": status, "category": category,
            "description": description, "counterparty": counterparty, "reverses": reverses,
            "tags": list(tags), "simulated": True,
        })
        return self.rows[-1]

    def finish(self) -> list[dict]:
        rows = chronological(self.rows)
        for i, row in enumerate(rows, start=1):
            row["id"] = f"{self.persona}-{i:04d}"
        for row in rows:  # resolve reversal links made with object references
            if isinstance(row["reverses"], dict):
                row["reverses"] = row["reverses"]["id"]
        return [{k: row[k] for k in FIELDS} for row in rows]


def chronological(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (-r["days_ago"], r["time"], r.get("id", "")))


def baya(b: Book) -> None:
    u = b.rng.uniform
    b.add("deposit", "cash_in", 60, 120, "Dépôt chez un agent", "Agent de quartier, Kairouan")
    for d in (102, 100, 14, 12, 10):
        b.add("transfer_in", "income_seasonal", u(300, 450), d, "Paie de récolte", "Exploitation agricole (employeur saisonnier)",
              tags=("seasonal", "irregular"))
    for d in range(1, 120, 7):
        if not 61 <= d <= 90:  # an empty month between seasons
            b.add("merchant_payment", "food", u(6, 15), d, "Courses", "Épicerie du quartier")
    for d in list(range(1, 61, 3)) + [95, 100, 105]:
        b.add("merchant_payment", "transport", 2.5, d, "Louage vers la ferme", "Station de louage")
    b.add("merchant_payment", "transport", 2.5, 4, "Louage vers la ferme", "Station de louage",
          tags=("duplicate_looking",), time="06:41")
    b.add("merchant_payment", "transport", 2.5, 4, "Louage vers la ferme", "Station de louage",
          tags=("duplicate_looking",), time="06:43")
    for d in (20, 45, 95):
        b.add("merchant_payment", "pharmacy", u(8, 25), d, "Pharmacie", "Pharmacie de quartier")
    for d in (5, 18, 33, 50):
        b.add("withdrawal", "uncategorized", u(10, 40), d, "Retrait", "Agent de quartier")
    for d in (3, 33, 93):
        b.add("bill_payment", "telecom", 5, d, "Recharge téléphonique", "Opérateur mobile", tags=("recurring",))
    b.add("refund", "refund", 12, 30, "Remboursement article", "Épicerie du quartier")
    wrong = b.add("merchant_payment", "food", 9.5, 32, "Courses (montant erroné)", "Épicerie du quartier")
    b.add("reversal", "reversal", 9.5, 31, "Annulation paiement erroné", "Épicerie du quartier", reverses=wrong)
    b.add("transfer_out", "family_transfer", 50, 8, "Envoi à la famille", "Proche", status="failed")
    b.add("transfer_out", "family_transfer", 30, 0, "Envoi à la famille", "Proche", status="pending")


def producer(b: Book) -> None:
    u = b.rng.uniform
    b.add("deposit", "cash_in", 200, 150, "Dépôt chez un agent", "Agent de quartier, Sidi Bouzid")
    b.add("transfer_in", "income_seasonal", 1500, 100, "Vente d'olives", "Huilerie", tags=("seasonal",))
    for d in range(2, 150, 6):
        b.add("merchant_payment", "food", u(10, 25), d, "Courses", "Épicerie du village")
    for d, amount in ((15, u(40, 120)), (40, u(40, 120)), (70, u(40, 120)), (85, 600)):
        b.add("merchant_payment", "agri_inputs", amount, d, "Semences et engrais", "Magasin agricole",
              tags=("spike",) if amount == 600 else ())
    for d in (25, 60):
        b.add("merchant_payment", "livestock_care", u(20, 60), d, "Aliment et vétérinaire", "Vétérinaire du village")
    for d in range(1, 30, 2):
        b.add("transfer_in", "business_income", u(15, 80), d, "Vente au souk", "Client du souk", tags=("irregular",))
    for d in (7, 35):
        b.add("merchant_payment", "transport", 3, d, "Transport au souk", "Station de louage")
    for d in (10, 40, 70, 100, 130):
        b.add("bill_payment", "utilities", u(25, 45), d, "Facture d'électricité", "Distributeur d'électricité", tags=("recurring",))
    b.add("bill_payment", "utilities", 38, 41, "Facture d'électricité", "Distributeur d'électricité", status="failed")


def shopkeeper(b: Book) -> None:
    u = b.rng.uniform
    b.add("deposit", "cash_in", 1000, 120, "Dépôt d'ouverture", "Agent de quartier, Sfax")
    for d in range(1, 120):
        b.add("transfer_in", "business_income", u(20, 50), d, "Paiement client", "Client", tags=("irregular",))
    for d in range(5, 120, 14):
        b.add("merchant_payment", "stock_purchase", u(100, 300), d, "Achat de stock", "Grossiste")
    b.add("merchant_payment", "stock_purchase", 1200, 33, "Achat de stock (fêtes)", "Grossiste", tags=("spike",))
    b.add("merchant_payment", "electronics", 450, 100, "Téléphone pour la boutique", "Magasin d'électronique")
    for d in (2, 32, 62, 92):
        b.add("bill_payment", "rent", 250, d, "Loyer du local", "Propriétaire", tags=("recurring",))
    for d in range(3, 120, 10):
        b.add("merchant_payment", "food", u(8, 20), d, "Courses", "Supermarché")
    b.add("transfer_in", "business_income", 40, 0, "Paiement client", "Client", status="pending")


def parent(b: Book) -> None:
    u = b.rng.uniform
    b.add("deposit", "cash_in", 50, 120, "Dépôt chez un agent", "Agent de quartier, Gafsa")
    for d in range(119, 0, -7):
        b.add("transfer_in", "income_daily", u(60, 90), d, "Paie de la semaine", "Chantier", tags=("irregular",))
    for d in range(1, 120, 5):
        b.add("merchant_payment", "food", u(10, 30), d, "Courses", "Épicerie du quartier")
    for d in (20, 80):
        b.add("bill_payment", "school", u(40, 90), d, "Frais de scolarité", "École primaire")
    for d in (12, 44):
        b.add("merchant_payment", "uncategorized", u(5, 15), d, "Paiement", "Commerçant")
    for d in (15, 45, 75, 105):
        b.add("bill_payment", "utilities", u(10, 20), d, "Facture d'eau", "Distributeur d'eau", tags=("recurring",))


def newuser(b: Book) -> None:
    u = b.rng.uniform
    b.add("deposit", "cash_in", 80, 13, "Premier dépôt", "Agent de quartier, Tunis")
    for d in (1, 3, 6, 9, 12):
        b.add("merchant_payment", "food", u(5, 15), d, "Courses", "Supérette")
    b.add("merchant_payment", "transport", 2, 2, "Bus", "Transport public")


BUILDERS = {"baya": baya, "producer": producer, "shopkeeper": shopkeeper, "parent": parent, "newuser": newuser}


def generate() -> dict:
    rng = random.Random(SEED)
    transactions = []
    for persona in PERSONAS:
        book = Book(persona["id"], rng)
        if persona["id"] in BUILDERS:
            BUILDERS[persona["id"]](book)
        transactions += book.finish()
    personas = [{**p, "simulated": True} for p in PERSONAS]
    return {"personas": personas, "transactions": transactions}


def fit_view(transactions: list[dict], persona: str) -> list[dict]:
    """Settled history only: completed, not a reversal, not reversed. Minimal fields (spec §4)."""
    reversed_ids = {t["reverses"] for t in transactions if t["type"] == "reversal"}
    return [
        {"id": t["id"], "category": t["category"], "amount": t["amount"], "days_ago": t["days_ago"]}
        for t in transactions
        if t["persona"] == persona and t["status"] == "completed"
        and t["type"] != "reversal" and t["id"] not in reversed_ids
    ]


def write(data: dict) -> None:
    seed_dir, fit_dir = HERE / "seed", HERE / "personas"
    seed_dir.mkdir(exist_ok=True)
    fit_dir.mkdir(exist_ok=True)
    dump = lambda path, obj: path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    dump(seed_dir / "personas.json", data["personas"])
    dump(seed_dir / "transactions.json", data["transactions"])
    with (seed_dir / "transactions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for t in data["transactions"]:
            w.writerow({**t, "tags": "|".join(t["tags"]), "reverses": t["reverses"] or ""})
    for p in data["personas"]:
        dump(fit_dir / f"{p['id']}.json", {
            "persona": p["id"], "simulated": True, "seed": SEED, "description": p["story"],
            "transactions": fit_view(data["transactions"], p["id"]),
        })


def main() -> None:
    data = generate()
    write(data)
    for p in data["personas"]:
        n = sum(t["persona"] == p["id"] for t in data["transactions"])
        print(f"{p['id']:<11} {n:>4} transactions")
    print(f"total       {len(data['transactions']):>4}")


if __name__ == "__main__":
    main()
