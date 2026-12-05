"""Synthetic, reproducible wallet histories for demo personas (CLAUDE.md §8). Labelled simulated.

Personas are test scenarios, not stereotypes:
- baya: seasonal farm work around Kairouan (paid in months 6-8 and 11-1), cash withdrawals at an agent,
  a recurring family transfer, one school-supplies spike.
- amine: small producer selling at the weekly market; irregular sales, farm inputs, a refund, a reversal,
  a failed and a pending payment, two duplicate-looking payments, an unknown shop.
- nour and anyone else: no history (the "insufficient data" path).
"""
from __future__ import annotations

import calendar
import random
from datetime import date

from .source import Txn

SEASONAL_MONTHS = {6, 7, 8, 11, 12, 1}
WINDOW_MONTHS = 6


def _months(today: date) -> list[tuple[int, int]]:
    y, m = today.year, today.month
    out = []
    for _ in range(WINDOW_MONTHS + 1):
        out.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def _dt(n: float) -> int:
    """DT -> millimes, rounded to 100 millimes for realistic prices."""
    return int(round(n * 10)) * 100


class SyntheticWallet:
    def __init__(self, today: date | None = None):
        self.today = today or date.today()

    def transactions(self, user_id: str, start: date, end: date) -> list[Txn]:
        build = {"baya": self._baya, "amine": self._amine}.get(user_id)
        if build is None:
            return []
        return [t for t in self._finalize(user_id, build(random.Random(user_id))) if start <= t.booked_on <= end]

    # --- helpers -------------------------------------------------------------------------------------
    def _day(self, y: int, m: int, d: int) -> date | None:
        d = min(d, calendar.monthrange(y, m)[1])
        day = date(y, m, d)
        return day if day <= self.today else None

    def _finalize(self, user_id: str, rows: list[dict]) -> list[Txn]:
        rows = [r for r in rows if r["on"] is not None]
        rows.sort(key=lambda r: (r["on"], r["seq"]))
        ids = {r["key"]: f"syn-{user_id}-{n:04d}" for n, r in enumerate(rows, start=1)}
        return [Txn(id=ids[r["key"]], user_id=user_id, booked_on=r["on"], amount=r["amount"], kind=r["kind"],
                    counterparty=r["cp"], merchant_type=r.get("mt"), status=r.get("status", "completed"),
                    recurring=r.get("recurring", False), refers_to=ids.get(r.get("refers")))
                for r in rows if r.get("refers") is None or r["refers"] in ids]

    @staticmethod
    def _add(rows: list, on, amount, kind, cp, mt=None, **extra) -> str:
        key = f"k{len(rows)}"
        rows.append({"key": key, "seq": len(rows), "on": on, "amount": amount, "kind": kind, "cp": cp, "mt": mt,
                     **extra})
        return key

    # --- personas ------------------------------------------------------------------------------------
    def _baya(self, rnd: random.Random) -> list[dict]:
        rows: list[dict] = []
        months = _months(self.today)
        for i, (y, m) in enumerate(months):
            if m in SEASONAL_MONTHS:
                for d in (5, 12, 19, 26):
                    self._add(rows, self._day(y, m, d), _dt(rnd.uniform(120, 160)), "income", "Ferme Ben Salah",
                              "farm_employer")
            self._add(rows, self._day(y, m, 3), -_dt(50), "transfer_out", "Famille (Sbikha)", None, recurring=True)
            self._add(rows, self._day(y, m, 3), -_dt(0.5), "fee", "Frais de transfert", "wallet_fee", recurring=True)
            for d in (7, 21):
                self._add(rows, self._day(y, m, d), -_dt(rnd.choice([40, 60, 80, 100])), "cash_out",
                          "Agent Kairouan Centre", "cash_agent")
            for d in (2, 6, 10, 15, 22, 28):
                self._add(rows, self._day(y, m, d), -_dt(rnd.uniform(8, 35)), "merchant", "Épicerie Hamdi",
                          "grocery")
            for d in (4, 11, 18, 25):
                self._add(rows, self._day(y, m, d), -_dt(rnd.uniform(3, 8)), "merchant", "Louage Kairouan",
                          "transport")
            self._add(rows, self._day(y, m, 9), -_dt(rnd.choice([5, 10])), "merchant", "Recharge mobile",
                      "phone_topup", recurring=True)
            if i % 2 == 1:
                self._add(rows, self._day(y, m, 14), -_dt(rnd.uniform(12, 30)), "merchant", "Pharmacie El Amal",
                          "pharmacy")
            if (y, m) == months[3]:  # back-to-school spike
                self._add(rows, self._day(y, m, 16), -_dt(185), "merchant", "Librairie Ibn Khaldoun",
                          "school_supplies")
        return rows

    def _amine(self, rnd: random.Random) -> list[dict]:
        rows: list[dict] = []
        months = _months(self.today)
        for i, (y, m) in enumerate(months):
            for d in sorted(rnd.sample(range(1, 29), rnd.randint(3, 7))):
                self._add(rows, self._day(y, m, d), _dt(rnd.uniform(30, 200)), "income", "Marché hebdomadaire",
                          "market_sales")
            for d in (8, 20):
                self._add(rows, self._day(y, m, d), -_dt(rnd.uniform(40, 150)), "merchant", "Agri-fournitures",
                          "agri_inputs")
            self._add(rows, self._day(y, m, 12), -_dt(rnd.uniform(35, 60)), "merchant", "Facture électricité",
                      "utility", recurring=True)
            for d in (3, 9, 17, 24):
                self._add(rows, self._day(y, m, d), -_dt(rnd.uniform(10, 40)), "merchant", "Épicerie du coin",
                          "grocery")
            self._add(rows, self._day(y, m, 13), -_dt(rnd.uniform(4, 9)), "merchant", "Taxi collectif", "transport")
            if i % 3 == 0:
                self._add(rows, self._day(y, m, 18), _dt(80), "transfer_in", "Frère (Sousse)", None)
            if i == 1:
                bought = self._add(rows, self._day(y, m, 10), -_dt(120), "merchant", "Agri-fournitures",
                                   "agri_inputs")
                self._add(rows, self._day(y, m, 14), _dt(120), "refund", "Agri-fournitures", "agri_inputs",
                          refers=bought)
            if i == 2:
                sent = self._add(rows, self._day(y, m, 6), -_dt(70), "transfer_out", "Numéro inconnu", None)
                self._add(rows, self._day(y, m, 6), _dt(70), "reversal", "Numéro inconnu", None, refers=sent)
                self._add(rows, self._day(y, m, 22), -_dt(45), "merchant", "Boutique 27", None)
            if i == 3:
                self._add(rows, self._day(y, m, 11), -_dt(65), "merchant", "Quincaillerie", "hardware",
                          status="failed")
                self._add(rows, self._day(y, m, 19), -_dt(23.5), "merchant", "Épicerie du coin", "grocery")
                self._add(rows, self._day(y, m, 19), -_dt(23.5), "merchant", "Épicerie du coin", "grocery")
        last = self._day(self.today.year, self.today.month, max(1, self.today.day - 1))
        self._add(rows, last, -_dt(30), "merchant", "Agri-fournitures", "agri_inputs", status="pending")
        return rows
