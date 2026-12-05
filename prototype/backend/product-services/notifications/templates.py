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


# ------------------------------------------------------------------ security
SECURITY_TEMPLATES: dict[str, dict[str, tuple[str, str]]] = {
    "fr": {
        "security_alert": (
            "Vérification de sécurité",
            "Opération de {amount}{counterparty} le {date} jugée inhabituelle (niveau {level}) : {reasons}. "
            "Était-ce vous ? Confirmez ou signalez-la dans l'application. Aucune opération n'a été bloquée.",
        ),
        "fraud_report_received": (
            "Signalement reçu",
            "Votre signalement {reference} est enregistré. Contactez aussi : {support}. {freeze}",
        ),
    },
    "ar": {
        "security_alert": (
            "تحقق أمني",
            "العملية بقيمة {amount}{counterparty} بتاريخ {date} تبدو غير معتادة (المستوى {level}): {reasons}. "
            "هل كنت أنت؟ أكّد أو أبلغ عنها من التطبيق. لم يتم حظر أي عملية.",
        ),
        "fraud_report_received": (
            "تم استلام البلاغ",
            "تم تسجيل بلاغك {reference}. تواصل أيضًا مع: {support}. {freeze}",
        ),
    },
}

RISK_LEVELS = {
    "fr": {"low": "faible", "medium": "moyen", "high": "élevé"},
    "ar": {"low": "منخفض", "medium": "متوسط", "high": "مرتفع"},
}

REASONS = {
    "fr": {
        "amount_deviation": "montant {ratio}× plus élevé que d'habitude (médiane {median})",
        "velocity": "{count} paiements en {minutes} minutes",
        "repeated_failures": "{count} opérations échouées en {minutes} minutes",
        "new_device": "nouvel appareil",
        "new_region": "région inhabituelle",
        "failed_auth": "{count} échecs d'authentification",
        "possible_duplicate": "possible doublon d'une opération identique il y a moins de {minutes} minutes",
    },
    "ar": {
        "amount_deviation": "مبلغ أعلى بـ {ratio} مرة من المعتاد (الوسيط {median})",
        "velocity": "{count} عمليات دفع خلال {minutes} دقائق",
        "repeated_failures": "{count} عمليات فاشلة خلال {minutes} دقيقة",
        "new_device": "جهاز جديد",
        "new_region": "منطقة غير معتادة",
        "failed_auth": "{count} محاولات تحقق فاشلة",
        "possible_duplicate": "احتمال تكرار عملية مماثلة منذ أقل من {minutes} دقائق",
    },
}

FREEZE_TEXT = {
    "fr": "FinALL ne peut pas geler votre portefeuille : demandez le blocage directement au support du portefeuille.",
    "ar": "لا يمكن لـ FinALL تجميد محفظتك: اطلب التجميد مباشرة من خدمة دعم المحفظة.",
}

LOCK_SCREEN = {
    "fr": "FinALL : nouvelle notification. Ouvrez l'application pour voir les détails.",
    "ar": "FinALL: إشعار جديد. افتح التطبيق للاطلاع على التفاصيل.",
}

TRUSTED_CONTACT = {
    "fr": {
        "security_alert_high": "FinALL (simulé) : {alias} a reçu une alerte de sécurité. Prenez de ses nouvelles. "
        "Vous n'avez aucun accès à son compte.",
        "fraud_report": "FinALL (simulé) : {alias} a signalé une opération suspecte. Prenez de ses nouvelles. "
        "Vous n'avez aucun accès à son compte.",
    },
    "ar": {
        "security_alert_high": "FinALL (محاكاة): تلقّى {alias} تنبيهًا أمنيًا. اطمئن عليه. ليس لديك أي وصول إلى حسابه.",
        "fraud_report": "FinALL (محاكاة): أبلغ {alias} عن عملية مشبوهة. اطمئن عليه. ليس لديك أي وصول إلى حسابه.",
    },
}

STATUS_MEANING = {
    "fr": {
        "completed": "Opération terminée : le portefeuille l'a exécutée.",
        "pending": "En attente : le portefeuille ne l'a pas encore confirmée.",
        "failed": "Échouée : aucun montant n'a été débité.",
        "reversed": "Annulée : le montant a été restitué.",
    },
    "ar": {
        "completed": "عملية منتهية: نفّذتها المحفظة.",
        "pending": "قيد الانتظار: لم تؤكدها المحفظة بعد.",
        "failed": "فاشلة: لم يتم خصم أي مبلغ.",
        "reversed": "ملغاة: تمت إعادة المبلغ.",
    },
}


def render_security(lang: str, key: str, **params: str) -> tuple[str, str]:
    lang = lang if lang in SECURITY_TEMPLATES else "fr"
    title, body = SECURITY_TEMPLATES[lang][key]
    return title, body.format(**params)


def reason_text(lang: str, code: str, params: dict) -> str:
    lang = lang if lang in REASONS else "fr"
    return REASONS[lang][code].format(**params)


def join_reasons(lang: str, details: list[str]) -> str:
    return ("؛ " if lang == "ar" else " ; ").join(details)
