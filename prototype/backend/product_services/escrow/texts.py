"""French and Arabic texts. Plain, non-judgmental, always says the hold is SIMULATED."""
from __future__ import annotations

DISCLAIMER = {
    "fr": "Simulation : FinALL ne détient aucun argent. Aucune somme réelle n'est bloquée ni versée.",
    "ar": "محاكاة: لا يحتفظ FinALL بأي أموال، ولا يتم حجز أو تحويل أي مبلغ حقيقي.",
}

# What happens next, per (state, role). Placeholders: amount, title, date.
NEXT_STEP: dict[tuple[str, str], dict[str, str]] = {
    ("CREATED", "buyer"): {
        "fr": "Vérifiez le montant ({amount}) et le vendeur, puis bloquez le paiement avant le {date}. "
              "L'argent ne sera versé qu'après votre confirmation de réception.",
        "ar": "تحقق من المبلغ ({amount}) ومن البائع، ثم احجز الدفع قبل {date}. "
              "لن يُحوَّل المال إلا بعد تأكيدك استلام المنتج.",
    },
    ("CREATED", "seller"): {
        "fr": "En attente du paiement protégé de l'acheteur (avant le {date}). Ne livrez pas avant.",
        "ar": "في انتظار الدفع المحمي من المشتري (قبل {date}). لا تقم بالتسليم قبل ذلك.",
    },
    ("FUNDED", "buyer"): {
        "fr": "Votre paiement est retenu. Si « {title} » n'est pas livré avant le {date}, vous êtes remboursé "
              "automatiquement. À la livraison, donnez votre code de remise au vendeur seulement si l'article est conforme.",
        "ar": "دفعتك محجوزة. إذا لم يُسلَّم « {title} » قبل {date} يُعاد إليك المبلغ تلقائيًا. "
              "عند التسليم، أعطِ رمز الاستلام للبائع فقط إذا كان المنتج مطابقًا.",
    },
    ("FUNDED", "seller"): {
        "fr": "Le paiement est retenu. Livrez « {title} » avant le {date}, sinon l'acheteur est remboursé automatiquement.",
        "ar": "الدفع محجوز. سلّم « {title} » قبل {date}، وإلا يُعاد المبلغ إلى المشتري تلقائيًا.",
    },
    ("DELIVERED", "buyer"): {
        "fr": "Le vendeur indique avoir livré. Confirmez la réception ou signalez un problème avant le {date}. "
              "Sans réponse, le paiement sera versé au vendeur.",
        "ar": "يقول البائع إنه سلّم المنتج. أكّد الاستلام أو أبلغ عن مشكلة قبل {date}. "
              "إذا لم ترد، يُحوَّل الدفع إلى البائع.",
    },
    ("DELIVERED", "seller"): {
        "fr": "En attente de la confirmation de l'acheteur. Versement automatique le {date} sans litige.",
        "ar": "في انتظار تأكيد المشتري. يتم التحويل تلقائيًا في {date} إذا لم يُفتح نزاع.",
    },
    ("DISPUTE", "buyer"): {
        "fr": "Litige ouvert : le paiement reste retenu jusqu'à la décision du médiateur (simulé).",
        "ar": "تم فتح نزاع: يبقى الدفع محجوزًا حتى قرار الوسيط (محاكاة).",
    },
    ("DISPUTE", "seller"): {
        "fr": "Litige ouvert par l'acheteur. Vous pouvez le rembourser, ou attendre la décision du médiateur (simulé).",
        "ar": "فتح المشتري نزاعًا. يمكنك إعادة المبلغ إليه أو انتظار قرار الوسيط (محاكاة).",
    },
}
FINAL_STEP = {
    "CONFIRMED": {"fr": "Réception confirmée. Versement en cours (simulé).", "ar": "تم تأكيد الاستلام. التحويل جارٍ (محاكاة)."},
    "RELEASED": {"fr": "Terminé : le paiement a été versé au vendeur (simulé).", "ar": "انتهت العملية: تم تحويل الدفع إلى البائع (محاكاة)."},
    "REFUNDED": {"fr": "Terminé : l'acheteur a été remboursé (simulé).", "ar": "انتهت العملية: تمت إعادة المبلغ إلى المشتري (محاكاة)."},
    "CANCELLED": {"fr": "Commande annulée avant paiement.", "ar": "أُلغي الطلب قبل الدفع."},
    "EXPIRED": {"fr": "Commande expirée : aucun paiement n'a été fait à temps.", "ar": "انتهت صلاحية الطلب: لم يتم الدفع في الوقت المحدد."},
}

# Notification to the OTHER party (or both, for system actions), per (to_state, recipient role).
NOTIFY: dict[tuple[str, str], dict[str, tuple[str, str]]] = {
    ("JOINED", "buyer"): {"fr": ("Commande protégée prête", "Le vendeur a rejoint « {title} ». Vous pouvez bloquer le paiement ({amount})."),
                          "ar": ("الطلب المحمي جاهز", "انضم البائع إلى « {title} ». يمكنك حجز الدفع ({amount}).")},
    ("JOINED", "seller"): {"fr": ("Un acheteur a rejoint", "Un acheteur a rejoint « {title} » ({amount}). Attendez son paiement protégé."),
                           "ar": ("انضم مشترٍ", "انضم مشترٍ إلى « {title} » ({amount}). انتظر دفعه المحمي.")},
    ("FUNDED", "seller"): {"fr": ("Paiement protégé reçu (simulé)", "{amount} retenus pour « {title} ». Livrez avant le {date}."),
                           "ar": ("تم استلام دفع محمي (محاكاة)", "تم حجز {amount} مقابل « {title} ». سلّم قبل {date}.")},
    ("DELIVERED", "buyer"): {"fr": ("Commande marquée livrée", "« {title} » est indiqué livré. Confirmez ou signalez un problème avant le {date}."),
                             "ar": ("تم وضع علامة التسليم", "تمت الإشارة إلى تسليم « {title} ». أكّد أو أبلغ عن مشكلة قبل {date}.")},
    ("DISPUTE", "seller"): {"fr": ("Litige ouvert", "L'acheteur a signalé un problème pour « {title} ». Le paiement reste retenu."),
                            "ar": ("تم فتح نزاع", "أبلغ المشتري عن مشكلة في « {title} ». يبقى الدفع محجوزًا.")},
    ("RELEASED", "seller"): {"fr": ("Paiement versé (simulé)", "{amount} versés pour « {title} »."),
                             "ar": ("تم تحويل الدفع (محاكاة)", "تم تحويل {amount} مقابل « {title} ».")},
    ("RELEASED", "buyer"): {"fr": ("Achat terminé", "« {title} » est terminé. Merci d'avoir utilisé le paiement protégé."),
                            "ar": ("اكتمل الشراء", "اكتملت عملية « {title} ». شكرًا لاستخدامك الدفع المحمي.")},
    ("REFUNDED", "buyer"): {"fr": ("Remboursement (simulé)", "{amount} vous sont rendus pour « {title} »."),
                            "ar": ("استرجاع المبلغ (محاكاة)", "تمت إعادة {amount} إليك مقابل « {title} ».")},
    ("REFUNDED", "seller"): {"fr": ("Commande remboursée", "L'acheteur de « {title} » a été remboursé."),
                             "ar": ("تم استرجاع مبلغ الطلب", "تمت إعادة المبلغ إلى مشتري « {title} ».")},
    ("CANCELLED", "buyer"): {"fr": ("Commande annulée", "« {title} » a été annulée avant paiement."),
                             "ar": ("أُلغي الطلب", "أُلغي « {title} » قبل الدفع.")},
    ("CANCELLED", "seller"): {"fr": ("Commande annulée", "« {title} » a été annulée avant paiement."),
                              "ar": ("أُلغي الطلب", "أُلغي « {title} » قبل الدفع.")},
    ("EXPIRED", "buyer"): {"fr": ("Commande expirée", "« {title} » a expiré sans paiement."),
                           "ar": ("انتهت صلاحية الطلب", "انتهت صلاحية « {title} » دون دفع.")},
    ("EXPIRED", "seller"): {"fr": ("Commande expirée", "« {title} » a expiré sans paiement."),
                            "ar": ("انتهت صلاحية الطلب", "انتهت صلاحية « {title} » دون دفع.")},
}


def lang_or_default(lang: str | None) -> str:
    return lang if lang in ("fr", "ar") else "fr"
