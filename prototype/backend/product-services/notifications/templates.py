"""Notification texts in French and Arabic.

Tone rules (CLAUDE.md §1, §3): inform, never shame or push credit. Every
threshold message reminds the user that *they* set the limit and that nothing
is blocked. Receipts offer a "not you?" path to build trust.
"""
from __future__ import annotations

TEMPLATES: dict[str, dict[str, tuple[str, str]]] = {
    "fr": {
        "transaction_receipt_debit": (
            "Opération effectuée",
            "Paiement de {amount}{counterparty} le {date}. Ce n'est pas vous ? Signalez-le depuis l'application.",
        ),
        "transaction_receipt_credit": ("Montant reçu", "Vous avez reçu {amount}{counterparty} le {date}."),
        "transaction_failed": (
            "Opération non aboutie",
            "L'opération de {amount} du {date} n'a pas abouti. Aucun montant n'a été débité.",
        ),
        "transaction_reversed": ("Opération annulée", "L'opération de {amount} du {date} a été annulée."),
        "threshold_warning": (
            "Seuil bientôt atteint",
            "Vous avez utilisé {percent}% de votre seuil {period}{category} : {spent} sur {limit}. "
            "Ce seuil est le vôtre, vous pouvez l'ajuster à tout moment.",
        ),
        "threshold_reached": (
            "Seuil atteint",
            "Votre seuil {period}{category} de {limit} est atteint : {spent} depuis le {start}. "
            "Simple information : aucune opération n'est bloquée.",
        ),
        "threshold_single": (
            "Opération importante",
            "Cette opération de {amount} dépasse le seuil de {limit} que vous avez fixé par opération{category}. "
            "Ce n'est pas vous ? Signalez-le depuis l'application.",
        ),
    },
    "ar": {
        "transaction_receipt_debit": (
            "تمت العملية",
            "دفع {amount}{counterparty} بتاريخ {date}. لست أنت؟ أبلغ عن ذلك من التطبيق.",
        ),
        "transaction_receipt_credit": ("تم استلام مبلغ", "استلمت {amount}{counterparty} بتاريخ {date}."),
        "transaction_failed": (
            "عملية لم تكتمل",
            "لم تكتمل العملية بقيمة {amount} بتاريخ {date}. لم يتم خصم أي مبلغ.",
        ),
        "transaction_reversed": ("تم إلغاء العملية", "تم إلغاء العملية بقيمة {amount} بتاريخ {date}."),
        "threshold_warning": (
            "اقتربت من حدّك",
            "استخدمت {percent}% من حدّك {period}{category}: {spent} من {limit}. "
            "هذا الحد من اختيارك ويمكنك تعديله في أي وقت.",
        ),
        "threshold_reached": (
            "تم بلوغ حدّك",
            "بلغت حدّك {period}{category} البالغ {limit}: {spent} منذ {start}. للعلم فقط: لا يتم حظر أي عملية.",
        ),
        "threshold_single": (
            "عملية كبيرة",
            "هذه العملية بقيمة {amount} تتجاوز الحد الذي حددته لكل عملية ({limit}){category}. "
            "لست أنت؟ أبلغ عن ذلك من التطبيق.",
        ),
    },
}

PERIOD_LABELS = {
    "fr": {"day": "journalier", "week": "hebdomadaire", "month": "mensuel"},
    "ar": {"day": "اليومي", "week": "الأسبوعي", "month": "الشهري"},
}

_CATEGORY = {"fr": " (catégorie « {c} »)", "ar": " (فئة «{c}»)"}
_COUNTERPARTY = {
    "fr": {"debit": " à {n}", "credit": " de {n}"},
    "ar": {"debit": " إلى {n}", "credit": " من {n}"},
}


def category_part(lang: str, category: str | None) -> str:
    return _CATEGORY[lang].format(c=category) if category else ""


def counterparty_part(lang: str, direction: str, name: str | None) -> str:
    return _COUNTERPARTY[lang][direction].format(n=name) if name else ""


def render(lang: str, key: str, **params: str) -> tuple[str, str]:
    lang = lang if lang in TEMPLATES else "fr"
    title, body = TEMPLATES[lang][key]
    return title, body.format(**params)


SMS_MAX_CHARS = 160


def sms_text(title: str, body: str) -> str:
    """Single simulated SMS segment."""
    text = f"{title}: {body}"
    return text if len(text) <= SMS_MAX_CHARS else text[: SMS_MAX_CHARS - 1] + "…"
