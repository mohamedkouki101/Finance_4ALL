"""Plain-language messages for suggestions (spec §1b).

Rules: one idea, at most 25 words, what we saw + period + why it helps + "information, not an offer".
No jargon (prime, franchise, souscription) and no judgement words.
Arabic wording should be reviewed by a native speaker before the demo.
"""

TEMPLATES: dict[str, dict[str, str]] = {
    "accident_travel": {
        "fr": "En {days} jours, tu as payé le transport {count} fois. Une assurance accident aide si tu te blesses en route. Information, pas une offre.",
        "ar": "خلال {days} يوماً دفعت ثمن النقل {count} مرات. تأمين الحوادث يساعدك إذا تعرضت لحادث في الطريق. هذه معلومة فقط، وليست عرضاً.",
    },
    "agricultural": {
        "fr": "En {days} jours, tu as fait {count} achats pour tes cultures. Une assurance agricole aide si la récolte est perdue. Information, pas une offre.",
        "ar": "خلال {days} يوماً قمت بـ {count} مشتريات لزراعتك. التأمين الفلاحي يساعدك إذا ضاع المحصول. هذه معلومة فقط، وليست عرضاً.",
    },
    "small_business": {
        "fr": "En {days} jours, tu as reçu {count} paiements de clients. Une assurance petit commerce protège ton activité. Information, pas une offre.",
        "ar": "خلال {days} يوماً تلقيت {count} دفعات من الحرفاء. تأمين المشروع الصغير يحمي نشاطك. هذه معلومة فقط، وليست عرضاً.",
    },
    "education": {
        "fr": "En {days} jours, tu as payé l'école {count} fois. Une assurance éducation aide à garder ces frais payés. Information, pas une offre.",
        "ar": "خلال {days} يوماً دفعت مصاريف الدراسة {count} مرات. تأمين التعليم يساعد على ضمان هذه المصاريف. هذه معلومة فقط، وليست عرضاً.",
    },
    "device": {
        "fr": "En {days} jours, tu as acheté {count} appareil(s) cher(s). Une protection d'appareil aide en cas de casse ou vol. Information, pas une offre.",
        "ar": "خلال {days} يوماً اشتريت {count} جهاز غالي الثمن. حماية الأجهزة تساعدك في حالة الكسر أو السرقة. هذه معلومة فقط، وليست عرضاً.",
    },
}


def render(product_type: str, *, count: int, days: int) -> dict[str, str]:
    return {lang: text.format(count=count, days=days) for lang, text in TEMPLATES[product_type].items()}
