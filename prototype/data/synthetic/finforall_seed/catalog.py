"""Synthetic personas, counterparties and category slugs.

Everything here is SYNTHETIC test data. Personas are test scenarios, not stereotypes
(CLAUDE.md §8): they exist to exercise seasonal/irregular income, short histories and
edge cases, never to suggest that any group is less reliable.
"""
from __future__ import annotations

from dataclasses import dataclass

SEED_VERSION = "seed-v1"

# Category slugs. The first six are the ones Dimension 4 (notifications/thresholds)
# already uses in its demo; the rest extend the list. `uncategorized` is allowed.
CATEGORIES = (
    "groceries",
    "transport",
    "shopping_online",
    "restaurants",
    "income",
    "family",
    "telecom",
    "utilities",
    "health",
    "education",
    "farm_inputs",
    "shopping",
    "cash_withdrawal",
    "uncategorized",
)


@dataclass(frozen=True)
class Party:
    key: str            # stable id, used in externalId "SYN-<key>"
    kind: str           # persona | merchant | counterparty
    display_name: str   # shown in Fineract / the app
    firstname: str = ""
    lastname: str = ""
    category: str | None = None   # merchants: what a payment to them is
    username: str | None = None   # personas with a wallet login
    region: str = "Kairouan"

    @property
    def external_id(self) -> str:
        return f"SYN-{self.key}"

    @property
    def is_entity(self) -> bool:
        return self.kind == "merchant"


PERSONAS = (
    Party("P-BAYA", "persona", "Baya (synthetic)", "Baya", "Synthetic", username="baya"),
    Party("P-HEDI", "persona", "Hedi (synthetic)", "Hedi", "Synthetic", username="hedi"),
    Party("P-NOUR", "persona", "Nour (synthetic)", "Nour", "Synthetic", username="nour"),
    Party("P-AMEL", "persona", "Amel (synthetic)", "Amel", "Synthetic", username="amel"),
)

MERCHANTS = (
    Party("M-EPICERIE", "merchant", "Épicerie du quartier", category="groceries"),
    Party("M-LOUAGE", "merchant", "Station louage Kairouan", category="transport"),
    Party("M-PHARMACIE", "merchant", "Pharmacie de quartier", category="health"),
    Party("M-RECHARGE", "merchant", "Recharge mobile", category="telecom"),
    Party("M-ELEC", "merchant", "Electricity utility (synthetic)", category="utilities"),
    Party("M-LIBRAIRIE", "merchant", "Librairie scolaire", category="education"),
    Party("M-AGRI", "merchant", "Magasin d'intrants agricoles", category="farm_inputs"),
    Party("M-BOUTIQUE", "merchant", "Boutique en ligne", category="shopping_online"),
    Party("M-SOUK", "merchant", "Souk vêtements", category="shopping"),
    Party("M-RESTO", "merchant", "Restaurant du centre", category="restaurants"),
)

COUNTERPARTIES = (
    # Pays Hedi for milk and olive oil. Funded with synthetic deposits.
    Party("C-COOP", "counterparty", "Coopérative (synthetic buyer)", "Cooperative", "Buyer"),
    # Baya's sibling: sends support, receives occasional help.
    Party("C-FAMILY-BAYA", "counterparty", "Family member of Baya (synthetic)", "Family", "Member"),
    # Unknown person: a transfer the rules can't categorize.
    Party("C-UNKNOWN", "counterparty", "Person (synthetic)", "Unknown", "Person"),
)

ALL_PARTIES = PERSONAS + MERCHANTS + COUNTERPARTIES
BY_KEY = {p.key: p for p in ALL_PARTIES}
