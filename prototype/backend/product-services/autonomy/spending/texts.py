"""FR/AR wording for debrief codes. Plain, non-judgmental, options rather than orders (CLAUDE.md §1)."""
from __future__ import annotations

TEXTS: dict[str, dict[str, str]] = {
    # facts
    "spent_today": {"fr": "Dépenses du jour : {amount} ({count} paiement(s)).",
                    "ar": "مصاريف اليوم: {amount} ({count} عملية دفع)."},
    "income_received": {"fr": "Argent reçu ce jour-là : {amount}.", "ar": "المال الذي وصلك في هذا اليوم: {amount}."},
    "pending_payments": {"fr": "{count} paiement(s) en attente ({amount}), pas encore comptés dans vos dépenses.",
                         "ar": "{count} عملية دفع في الانتظار ({amount})، لم تُحسب بعد ضمن مصاريفك."},
    "refund_received": {"fr": "Remboursement reçu : {amount}.", "ar": "استرجاع مبلغ: {amount}."},
    "possible_duplicate": {"fr": "Deux paiements identiques de {amount} au même endroit le même jour. "
                                 "Si ce n'était pas voulu, vous pouvez vérifier.",
                           "ar": "دفعتان متطابقتان بقيمة {amount} في نفس المكان ونفس اليوم. "
                                 "إذا لم يكن ذلك مقصوداً، يمكنك التحقق."},
    "spike_vs_week": {"fr": "C'est plus que d'habitude : {amount} ce jour-là, contre {average} par jour en moyenne "
                            "les 7 jours d'avant.",
                      "ar": "هذا أكثر من المعتاد: {amount} في هذا اليوم، مقابل {average} في اليوم كمعدل خلال "
                            "الأيام السبعة السابقة."},
    "no_activity": {"fr": "Aucune opération ce jour-là.", "ar": "لا توجد أي عملية في هذا اليوم."},
    # missing
    "no_history": {"fr": "Pas encore assez de données pour un bilan. Les leçons et le labo restent disponibles.",
                   "ar": "لا توجد بيانات كافية بعد لإعداد حصيلة. الدروس والمختبر متاحة دائماً."},
    "day_not_closed": {"fr": "La journée n'est pas terminée : ce bilan peut encore changer.",
                       "ar": "اليوم لم ينتهِ بعد: قد تتغير هذه الحصيلة."},
    # estimates
    "month_end_outflow": {"fr": "Estimation : à ce rythme, environ {amount} de dépenses sur le mois.",
                          "ar": "تقدير: بهذا النسق، حوالي {amount} من المصاريف خلال الشهر."},
    # suggestions
    "review_category": {"fr": "Vous pouvez regarder quelle catégorie a augmenté dans « Mon argent ».",
                        "ar": "يمكنك أن ترى أي فئة ارتفعت في «أموالي»."},
    "check_duplicate": {"fr": "Vous pouvez vérifier ce double paiement auprès du commerçant.",
                        "ar": "يمكنك التحقق من هذا الدفع المزدوج لدى التاجر."},
    "set_aside_part": {"fr": "Vous pouvez décider dès maintenant quelle part garder pour les mois sans revenu.",
                       "ar": "يمكنك أن تقرر من الآن أي جزء تحتفظ به للأشهر التي بلا دخل."},
    "note_plan": {"fr": "Vous pouvez comparer avec ce que vous aviez prévu pour la semaine.",
                  "ar": "يمكنك المقارنة مع ما خططت له لهذا الأسبوع."},
}


def render(code: str, values: dict | None, lang: str) -> str:
    return TEXTS[code]["fr" if lang == "fr" else "ar"].format(**(values or {}))
