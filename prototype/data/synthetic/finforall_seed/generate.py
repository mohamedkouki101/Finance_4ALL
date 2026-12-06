"""Deterministic synthetic history generator (no Fineract needed).

Same (seed, end_date) -> byte-identical plan. Every amount is TND with 3 decimals
(millimes), stored as Decimal. Wallets never go below zero: a payment that would
overdraw becomes a *simulated failed* event instead (Fineract keeps no failed
transactions, so those live only in the plan / the backend's own event table).

Ground-truth categories are written into the plan so the backend's rule-based
categorizer and `/insights/spending` can be tested against `expected_totals`.
"""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from .catalog import BY_KEY, CATEGORIES, SEED_VERSION

DEFAULT_SEED = 20261205
HISTORY_DAYS = 365
MAX_FAILED_PER_PERSONA = 3
Q = Decimal("0.001")

# Known Eid dates (approximate, synthetic calendar use only).
EID_DATES = [
    date(2025, 3, 30), date(2025, 6, 6),
    date(2026, 3, 20), date(2026, 5, 27),
    date(2027, 3, 10), date(2027, 5, 16),
]


@dataclass
class Txn:
    key: str                 # SYN-T-00001, unique and stable
    on: date
    kind: str                # deposit | withdrawal | transfer
    amount: Decimal
    src: str | None          # party key debited (withdrawal/transfer)
    dst: str | None          # party key credited (deposit/transfer)
    note: str
    persona: str | None      # whose story this belongs to (None = funding/background)
    category: str            # ground truth, from the persona's point of view
    txn_type: str            # wage_cash_in, merchant_payment, refund, family_support, ...
    tags: list[str] = field(default_factory=list)
    undo: bool = False       # loaded then immediately undone (reversal edge case)
    payment_type: str = "transfer"   # cash_agent | transfer


@dataclass
class SimEvent:
    """An event Fineract cannot hold (failed / pending). Always simulated."""
    key: str
    on: date
    persona: str
    status: str              # failed | pending
    reason: str
    direction: str           # debit | credit
    amount: Decimal
    counterparty: str | None
    category: str
    simulated: bool = True


@dataclass
class Plan:
    seed: int
    seed_version: str
    start: date
    end: date
    txns: list[Txn]
    sim_events: list[SimEvent]

    def to_json(self) -> dict:
        def enc(o):
            d = asdict(o)
            for k, v in d.items():
                if isinstance(v, Decimal):
                    d[k] = f"{v:.3f}"
                elif isinstance(v, date):
                    d[k] = v.isoformat()
            return d
        return {
            "synthetic": True,
            "seed": self.seed,
            "seed_version": self.seed_version,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "transactions": [enc(t) for t in self.txns],
            "simulated_events": [enc(e) for e in self.sim_events],
        }


class _Builder:
    def __init__(self, seed: int, end: date):
        self.rng = random.Random(seed)
        self.end = end
        self.start = end - timedelta(days=HISTORY_DAYS - 1)
        self.txns: list[Txn] = []
        self.sims: list[SimEvent] = []
        self.balance: dict[str, Decimal] = defaultdict(lambda: Decimal("0.000"))
        self._n = 0
        self._s = 0
        self._fails: dict[str, int] = defaultdict(int)

    # -- helpers ---------------------------------------------------------------
    def amt(self, lo: float, hi: float, step: str = "0.100") -> Decimal:
        st = Decimal(step)
        lo_u, hi_u = int(Decimal(str(lo)) / st), int(Decimal(str(hi)) / st)
        return (st * self.rng.randint(lo_u, hi_u)).quantize(Q)

    def _key(self) -> str:
        self._n += 1
        return f"SYN-T-{self._n:05d}"

    def _add(self, t: Txn) -> Txn:
        if not t.undo:
            if t.src:
                self.balance[t.src] -= t.amount
            if t.dst:
                self.balance[t.dst] += t.amount
        self.txns.append(t)
        return t

    def deposit(self, on, who, amount, note, persona, category, txn_type, tags=(), undo=False,
                payment_type="cash_agent"):
        return self._add(Txn(self._key(), on, "deposit", amount, None, who, note, persona,
                             category, txn_type, list(tags), undo, payment_type))

    def fund(self, on, who, amount):
        """Background funding so a synthetic counterparty can pay (not part of any story)."""
        self.deposit(on, who, amount, "[SYNTHETIC] funding", None, "uncategorized", "funding",
                     payment_type="cash_agent")

    def pay(self, on, src, dst, amount, note, persona, category, txn_type, tags=(),
            direction="debit"):
        """Transfer src -> dst. If src is the persona and can't afford it -> simulated failure."""
        if src == persona and self.balance[src] < amount:
            # Recorded as a simulated failed attempt (capped), otherwise the persona simply
            # doesn't attempt it: people adapt spending in lean months.
            if self._fails[persona] < MAX_FAILED_PER_PERSONA:
                self._fails[persona] += 1
                self._s += 1
                self.sims.append(SimEvent(f"SYN-E-{self._s:04d}", on, persona, "failed",
                                          "insufficient_funds", "debit", amount, dst, category))
            return None
        if src != persona and BY_KEY[src].kind == "counterparty" and self.balance[src] < amount:
            self.fund(on, src, (amount * 2).quantize(Q))
        return self._add(Txn(self._key(), on, "transfer", amount, src, dst, note, persona,
                             category, txn_type, list(tags)))

    def withdraw(self, on, who, amount, note, persona, tags=()):
        if self.balance[who] < amount:
            return None
        return self._add(Txn(self._key(), on, "withdrawal", amount, who, None, note, persona,
                             "cash_withdrawal", "cash_out", list(tags), payment_type="cash_agent"))

    def days(self, start=None, end=None):
        d = start or self.start
        end = end or self.end
        while d <= end:
            yield d
            d += timedelta(days=1)

    def near_eid(self, d: date) -> bool:
        return any(0 <= (e - d).days <= 3 for e in EID_DATES)


def _baya(b: _Builder) -> None:
    P, SHOP, LOUAGE = "P-BAYA", "M-EPICERIE", "M-LOUAGE"
    fam = "C-FAMILY-BAYA"
    b.deposit(b.start, P, b.amt(60, 90), "[SYNTHETIC] Dépôt initial / إيداع أولي", P, "income",
              "opening_cash_in")
    reversal_done = dup_done = refund_done = unknown_done = False
    for d in b.days(b.start + timedelta(days=1)):
        m, wd = d.month, d.weekday()
        # --- income: seasonal (olive harvest Nov–Jan, grain harvest June) ---------------
        if m in (11, 12, 1) and wd == 5:                       # weekly harvest wage
            amount = b.amt(120, 180)
            if not reversal_done and m == 12:
                # Agent keys the wrong amount, undoes it, then deposits the right one.
                b.deposit(d, P, (amount * 10).quantize(Q), "[SYNTHETIC] Salaire récolte (erreur agent)",
                          P, "income", "wage_cash_in", tags=["reversal"], undo=True)
                reversal_done = True
                b.deposit(d, P, amount, "[SYNTHETIC] Salaire récolte olives / أجرة جني الزيتون",
                          P, "income", "wage_cash_in", tags=["seasonal_income", "reversal_corrected"])
            else:
                b.deposit(d, P, amount, "[SYNTHETIC] Salaire récolte olives / أجرة جني الزيتون",
                          P, "income", "wage_cash_in", tags=["seasonal_income"])
        elif m == 6 and wd == 5 and d.day <= 28:              # grain harvest
            b.deposit(d, P, b.amt(100, 140), "[SYNTHETIC] Salaire moisson / أجرة الحصاد",
                      P, "income", "wage_cash_in", tags=["seasonal_income"])
        elif m in (2, 3, 4, 5) and d.day in (8, 22) and b.rng.random() < 0.8:
            b.deposit(d, P, b.amt(40, 80), "[SYNTHETIC] Travail journalier / عمل يومي",
                      P, "income", "wage_cash_in", tags=["irregular_income"])
        elif m in (7, 8, 9, 10) and d.day == 15 and b.rng.random() < 0.5:
            b.deposit(d, P, b.amt(30, 60), "[SYNTHETIC] Petit travail / عمل صغير",
                      P, "income", "wage_cash_in", tags=["irregular_income"])
        if m in (2, 3, 4, 5, 7, 8, 9, 10) and d.day == 3:      # family support in lean months
            b.pay(d, fam, P, b.amt(50, 100), "[SYNTHETIC] Soutien famille / دعم العائلة",
                  P, "family", "family_support", direction="credit")

        # --- spending -------------------------------------------------------------------
        lean = m in (5, 7, 8, 9, 10)                           # spending adapts in lean months
        if wd in (1, 4):                                       # groceries twice a week
            lo, hi = (6, 18) if lean else (8, 35)
            a = b.amt(lo, hi)
            b.pay(d, P, SHOP, a, "[SYNTHETIC] Courses / مقضية", P, "groceries", "merchant_payment")
            if not dup_done and m == 3 and wd == 4:
                # Same amount, same shop, same day: looks like a duplicate but is genuine.
                b.pay(d, P, SHOP, a, "[SYNTHETIC] Courses / مقضية", P, "groceries",
                      "merchant_payment", tags=["duplicate_looking"])
                dup_done = True
        if wd == 0:
            b.pay(d, P, LOUAGE, b.amt(3, 9), "[SYNTHETIC] Louage", P, "transport", "merchant_payment")
        if d.day == 5:                                          # recurring top-up, same amount
            b.pay(d, P, "M-RECHARGE", Decimal("5.000"), "[SYNTHETIC] Recharge mobile",
                  P, "telecom", "merchant_payment", tags=["recurring"])
        if d.day == 12 and m % 2 == 1:                          # bi-monthly electricity bill
            b.pay(d, P, "M-ELEC", b.amt(25, 60), "[SYNTHETIC] Facture électricité / فاتورة الكهرباء",
                  P, "utilities", "bill_payment", tags=["recurring"])
        if d.day == 18 and b.rng.random() < 0.3:
            b.pay(d, P, "M-PHARMACIE", b.amt(6, 30), "[SYNTHETIC] Pharmacie", P, "health",
                  "merchant_payment")
        if d.day == 25 and b.rng.random() < 0.15:
            b.pay(d, P, "M-RESTO", b.amt(8, 20), "[SYNTHETIC] Repas", P, "restaurants",
                  "merchant_payment")
        if m == 9 and d.day == 10:                              # back-to-school spike
            b.pay(d, P, "M-LIBRAIRIE", b.amt(60, 150), "[SYNTHETIC] Fournitures scolaires / أدوات مدرسية",
                  P, "education", "merchant_payment", tags=["spending_spike"])
            b.pay(d, P, "M-SOUK", b.amt(40, 80), "[SYNTHETIC] Vêtements rentrée", P, "shopping",
                  "merchant_payment", tags=["spending_spike"])
        if b.near_eid(d) and wd == 2:                           # Eid spike
            b.pay(d, P, "M-SOUK", b.amt(60, 150), "[SYNTHETIC] Vêtements Aïd / ملابس العيد", P,
                  "shopping", "merchant_payment", tags=["spending_spike"])
            b.pay(d, P, SHOP, b.amt(40, 90), "[SYNTHETIC] Courses Aïd", P, "groceries",
                  "merchant_payment", tags=["spending_spike"])
            b.pay(d, P, fam, b.amt(20, 50), "[SYNTHETIC] Aide famille Aïd", P, "family",
                  "family_transfer_out")
        if m in (11, 12, 1) and d.day == 28:
            b.withdraw(d, P, b.amt(20, 40), "[SYNTHETIC] Retrait espèces / سحب نقدي", P)
        if not refund_done and m == 12 and d.day == 20:         # online purchase then refund
            t = b.pay(d, P, "M-BOUTIQUE", Decimal("45.000"), "[SYNTHETIC] Achat en ligne",
                      P, "shopping_online", "merchant_payment", tags=["refunded"])
            if t:
                b.pay(d + timedelta(days=3), "M-BOUTIQUE", P, Decimal("45.000"),
                      f"[SYNTHETIC] Remboursement {t.key}", P, "shopping_online", "refund",
                      tags=["refund"], direction="credit")
                refund_done = True
        if not unknown_done and m == 2 and d.day == 14:          # transfer the rules can't explain
            b.pay(d, P, "C-UNKNOWN", b.amt(10, 20), "[SYNTHETIC] Transfert", P, "uncategorized",
                  "p2p_transfer", tags=["uncategorized"])
            unknown_done = True
    # A cash-in still waiting for agent confirmation on the last day (simulated, not in Fineract).
    b._s += 1
    b.sims.append(SimEvent(f"SYN-E-{b._s:04d}", b.end, P, "pending", "agent_confirmation",
                           "credit", Decimal("60.000"), None, "income"))


def _hedi(b: _Builder) -> None:
    P, COOP = "P-HEDI", "C-COOP"
    b.deposit(b.start, P, Decimal("200.000"), "[SYNTHETIC] Dépôt initial / إيداع أولي", P, "income",
              "opening_cash_in")
    big_paid: set[tuple[int, int]] = set()
    dup_done = False
    for d in b.days(b.start + timedelta(days=1)):
        m, wd = d.month, d.weekday()
        if d.day in (1, 15):                                    # milk, every two weeks
            scale = 0.7 if m in (7, 8) else 1.0
            b.pay(d, COOP, P, b.amt(150 * scale, 300 * scale), "[SYNTHETIC] Paiement lait / ثمن الحليب",
                  P, "income", "sales_income", tags=["irregular_income"], direction="credit")
        if m in (12, 1, 2) and d.day == 20 and (d.year, m) not in big_paid:  # olive oil, lumpy
            big_paid.add((d.year, m))
            b.pay(d, COOP, P, b.amt(600, 1500), "[SYNTHETIC] Vente huile d'olive / بيع زيت الزيتون",
                  P, "income", "sales_income", tags=["seasonal_income"], direction="credit")
        if (d - b.start).days % 18 == 9:                         # farm inputs
            lo, hi = (220, 420) if m in (10, 11) else (80, 260)
            b.pay(d, P, "M-AGRI", b.amt(lo, hi), "[SYNTHETIC] Aliment bétail / علف",
                  P, "farm_inputs", "merchant_payment",
                  tags=["spending_spike"] if m in (10, 11) else [])
        if wd == 3:
            a = b.amt(20, 50)
            b.pay(d, P, "M-EPICERIE", a, "[SYNTHETIC] Courses / مقضية", P, "groceries", "merchant_payment")
            if not dup_done and m == 6:
                b.pay(d, P, "M-EPICERIE", a, "[SYNTHETIC] Courses / مقضية", P, "groceries",
                      "merchant_payment", tags=["duplicate_looking"])
                dup_done = True
        if d.day in (7, 21):
            b.pay(d, P, "M-LOUAGE", b.amt(5, 15), "[SYNTHETIC] Louage", P, "transport", "merchant_payment")
        if d.day == 5:
            b.pay(d, P, "M-RECHARGE", Decimal("10.000"), "[SYNTHETIC] Recharge mobile",
                  P, "telecom", "merchant_payment", tags=["recurring"])
        if d.day == 12:
            b.pay(d, P, "M-ELEC", b.amt(40, 90), "[SYNTHETIC] Facture électricité / فاتورة الكهرباء",
                  P, "utilities", "bill_payment", tags=["recurring"])
        if d.day in (9, 24) and b.rng.random() < 0.6:
            b.pay(d, P, "M-RESTO", b.amt(10, 30), "[SYNTHETIC] Repas", P, "restaurants", "merchant_payment")
        if d.day == 16 and b.rng.random() < 0.2:
            b.pay(d, P, "M-BOUTIQUE", b.amt(30, 120), "[SYNTHETIC] Achat en ligne", P,
                  "shopping_online", "merchant_payment")
        if b.near_eid(d) and wd == 2:
            b.pay(d, P, "M-SOUK", b.amt(80, 200), "[SYNTHETIC] Vêtements Aïd / ملابس العيد", P,
                  "shopping", "merchant_payment", tags=["spending_spike"])
        if d.day == 10:
            b.withdraw(d, P, b.amt(50, 100), "[SYNTHETIC] Retrait espèces / سحب نقدي", P)


def _nour(b: _Builder) -> None:
    """Short history: two weeks only."""
    P = "P-NOUR"
    s = b.end - timedelta(days=13)
    b.deposit(s, P, Decimal("80.000"), "[SYNTHETIC] Premier dépôt / أول إيداع", P, "income",
              "opening_cash_in", tags=["short_history"])
    b.pay(s + timedelta(days=2), P, "M-EPICERIE", b.amt(10, 25), "[SYNTHETIC] Courses", P,
          "groceries", "merchant_payment", tags=["short_history"])
    b.pay(s + timedelta(days=5), P, "M-RECHARGE", Decimal("5.000"), "[SYNTHETIC] Recharge mobile",
          P, "telecom", "merchant_payment", tags=["short_history"])
    b.pay(s + timedelta(days=9), P, "M-EPICERIE", b.amt(10, 25), "[SYNTHETIC] Courses", P,
          "groceries", "merchant_payment", tags=["short_history"])
    b.pay(s + timedelta(days=11), P, "M-LOUAGE", b.amt(3, 9), "[SYNTHETIC] Louage", P,
          "transport", "merchant_payment", tags=["short_history"])
    # Amel (P-AMEL) deliberately has no transactions at all: the empty-history case.


def build_plan(seed: int = DEFAULT_SEED, end: date | None = None) -> Plan:
    end = end or date.today()
    b = _Builder(seed, end)
    _baya(b)
    _hedi(b)
    _nour(b)
    # Chronological order; stable within a day (generation order preserved).
    b.txns.sort(key=lambda t: t.on)
    for t in b.txns:
        assert t.category in CATEGORIES, t
    return Plan(seed, SEED_VERSION, b.start, b.end, b.txns, b.sims)


def expected_totals(plan: Plan) -> dict:
    """Ground-truth totals per persona and month, from the persona's point of view.

    Undone (reversed) transactions are excluded. A refund reduces the spending of its
    category instead of counting as income. Funding deposits belong to no persona.
    """
    out: dict = {}
    for t in plan.txns:
        if t.undo or t.persona is None:
            continue
        p = t.persona
        if t.kind == "deposit" or (t.kind == "transfer" and t.dst == p):
            sign, side = 1, "in"
        else:
            sign, side = 1, "out"
        if t.txn_type == "refund":
            side, sign = "out", -1
        month = t.on.strftime("%Y-%m")
        pm = out.setdefault(p, {}).setdefault(month, {"in": {}, "out": {}})
        cat = pm[side]
        cat[t.category] = cat.get(t.category, Decimal("0")) + sign * t.amount

    result = {}
    for p, months in out.items():
        rmonths = {}
        tot_in = tot_out = Decimal("0")
        for month, sides in sorted(months.items()):
            mi = sum(sides["in"].values(), Decimal("0"))
            mo = sum(sides["out"].values(), Decimal("0"))
            tot_in += mi
            tot_out += mo
            rmonths[month] = {
                "in_total": f"{mi:.3f}", "out_total": f"{mo:.3f}",
                "in_by_category": {k: f"{v:.3f}" for k, v in sorted(sides["in"].items())},
                "out_by_category": {k: f"{v:.3f}" for k, v in sorted(sides["out"].items())},
            }
        result[p] = {"currency": "TND", "in_total": f"{tot_in:.3f}", "out_total": f"{tot_out:.3f}",
                     "net": f"{tot_in - tot_out:.3f}", "months": rmonths}
    return {"synthetic": True, "seed": plan.seed, "seed_version": plan.seed_version,
            "start": plan.start.isoformat(), "end": plan.end.isoformat(), "personas": result}
