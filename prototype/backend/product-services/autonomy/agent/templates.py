"""Deterministic mentor replies: refusal, wallet-consent request and the offline/fallback explanation.

Every number here comes from stored simulator outputs. These texts never need an LLM.
"""
from __future__ import annotations

from ..money import display

REFUSAL = {
    "fr": "Je ne peux pas déplacer d'argent ni faire de paiement : je suis un mentor d'apprentissage. "
          "Pour un envoi ou un paiement, utilisez l'écran Paiement de votre portefeuille. "
          "Je peux par contre vous aider à vérifier une offre ou repérer une arnaque.",
    "ar": "لا يمكنني تحويل المال أو القيام بدفع: أنا مرشد للتعلّم فقط. "
          "للإرسال أو الدفع استعمل شاشة الدفع في محفظتك. "
          "يمكنني مساعدتك على فحص عرض أو اكتشاف محاولة تحيّل.",
}

REFUSAL["tn"] = ("ما نجمش نبعث فلوس ولا نخلّص: أنا موجّه للتعلّم برك. "
                 "باش تبعث ولا تخلّص استعمل شاشة الخلاص في المحفظة متاعك. "
                 "أما نجم نعاونك تثبّت في عرض ولا تكشف تحيّل.")

NEED_SPENDING_CONSENT = {
    "fr": "Pour parler de vos propres dépenses, j'ai besoin de votre accord pour lire les données de votre "
          "portefeuille (onglet Mon argent, bouton Autoriser). Vous pouvez le retirer à tout moment.",
    "ar": "للحديث عن مصاريفك الخاصة أحتاج موافقتك على قراءة بيانات محفظتك "
          "(تبويب أموالي، زر السماح). يمكنك سحبها في أي وقت.",
    "tn": "باش نحكيو على المصاريف متاعك، لازمني موافقتك باش نقرا معطيات المحفظة "
          "(تبويب فلوسي، زر نسمح). تنجم تنحّيها وقتلي تحب.",
}

CATEGORY_NAMES = {
    "fr": {"food": "alimentation", "transport": "transport", "phone_internet": "téléphone et internet",
           "housing_utilities": "logement et charges", "health": "santé", "education": "éducation",
           "family_support": "aide à la famille", "work_inputs": "travail et intrants", "savings": "épargne",
           "cash_withdrawal": "retraits d'espèces", "fees": "frais", "income": "revenus",
           "transfers_in": "transferts reçus", "transfers_out": "transferts envoyés", "other": "autre",
           "uncategorized": "non classé"},
    "ar": {"food": "الغذاء", "transport": "النقل", "phone_internet": "الهاتف والإنترنت",
           "housing_utilities": "السكن والفواتير", "health": "الصحة", "education": "التعليم",
           "family_support": "مساعدة العائلة", "work_inputs": "العمل والمستلزمات", "savings": "الادخار",
           "cash_withdrawal": "السحب النقدي", "fees": "الرسوم", "income": "المداخيل", "transfers_in": "التحويلات الواردة",
           "transfers_out": "التحويلات الصادرة", "other": "أخرى", "uncategorized": "غير مصنّف"},
}

# Said before a template answer when the AI could not be used although the learner allowed it.
LLM_BUSY = {
    "fr": "Le mentor IA est très sollicité en ce moment : voici une réponse automatique. Réessayez dans une minute. ",
    "ar": "المرشد الذكي مشغول جدًا الآن: هذه إجابة آلية. أعد المحاولة بعد دقيقة. ",
}
LLM_ERROR = {
    "fr": "Le mentor IA ne répond pas pour l'instant : voici une réponse automatique. ",
    "ar": "المرشد الذكي لا يجيب حاليًا: هذه إجابة آلية. ",
}

MONEY_HEAD = {"fr": "Données simulées, {start} au {end} : ", "ar": "بيانات محاكاة، من {start} إلى {end}: "}


def _cat(code: str, lang: str) -> str:
    return CATEGORY_NAMES[lang].get(code, code)


def money_summary_text(lang: str, summary: dict) -> str:
    """Deterministic answer about the learner's own month, straight from the insights service."""
    lang = "fr" if lang == "fr" else "ar"
    p = summary["period"]
    head = MONEY_HEAD[lang].format(start=p["start"], end=p["end"])
    actual = summary.get("actual")
    if not actual or summary["coverage"]["insufficient_data"]:
        return head + ("données insuffisantes pour un résumé." if lang == "fr" else "بيانات غير كافية للملخص.")
    top = actual["by_category"][:3]
    if lang == "fr":
        text = f"dépensé {actual['outflow']} DT, reçu {actual['inflow']} DT."
        if top:
            text += " Plus gros postes : " + ", ".join(f"{_cat(c['category'], lang)} {c['outflow']} DT" for c in top) + "."
    else:
        text = f"صرفت {actual['outflow']} DT، ووصلك {actual['inflow']} DT."
        if top:
            text += " أكبر البنود: " + "، ".join(f"{_cat(c['category'], lang)} {c['outflow']} DT" for c in top) + "."
    return head + text


# Shown before the Arabic answer when Derja rendering failed or is not configured.
DERJA_FALLBACK_NOTE = "ما نجمتش نجاوب بالتونسي توّا، هاذي الإجابة بالعربية:"

OFFLINE = {
    "fr": "Le mentor IA n'est pas disponible pour le moment (mode hors-ligne). "
          "Continuez vos missions : les résultats sont calculés par le simulateur.",
    "ar": "المرشد الذكي غير متاح حاليًا (وضع دون اتصال). "
          "واصل مهامك: النتائج يحسبها المحاكي.",
}

# The second half of OFFLINE, used when a busy/error note already says the AI is not answering.
KEEP_GOING = {"fr": "Continuez vos missions : les résultats sont calculés par le simulateur.",
              "ar": "واصل مهامك: النتائج يحسبها المحاكي."}

NO_CONSENT = {
    "fr": "Le mentor IA est désactivé : il enverrait votre question et vos résultats d'entraînement à un "
          "service externe (Groq). Activez-le dans les réglages si vous le souhaitez. ",
    "ar": "المرشد الذكي معطّل: سيرسل سؤالك ونتائج تدريبك إلى خدمة خارجية (Groq). "
          "يمكنك تفعيله من الإعدادات إن أردت. ",
}

OPEN_SIMULATION = {
    "fr": "Relisez la situation, puis essayez une décision. Le bouton Indice peut vous aider.",
    "ar": "أعد قراءة الوضعية ثم جرّب قرارًا. زر التلميح يمكن أن يساعدك.",
}


def _income(o: dict, lang: str) -> str:
    spend, safe = display(o["monthly_spend"]), display(o["max_safe_monthly_spend"])
    month = o["first_shortfall_month"]
    if lang == "fr":
        head = (f"Avec {spend} par mois, l'argent manque au mois {month}." if month
                else f"Avec {spend} par mois, l'argent suffit chaque mois.")
        return f"{head} Le maximum sûr est {safe} par mois."
    head = (f"بـ {spend} في الشهر، ينقص المال في الشهر {month}." if month
            else f"بـ {spend} في الشهر، يكفي المال كل شهر.")
    return f"{head} الحد الآمن هو {safe} في الشهر."


def _loan(o: dict, lang: str) -> str:
    cheapest = next(x for x in o["offers"] if x["id"] == o["cheapest_offer_id"])
    cost = display(cheapest["total_cost"])
    if lang == "fr":
        return (f"L'offre {cheapest['id']} coûte le moins au total ({cost} en plus du montant). "
                f"Vous avez choisi l'offre {o['chosen_offer_id']}.")
    return f"العرض {cheapest['id']} هو الأقل كلفة إجمالًا ({cost} زيادة على المبلغ). اخترت العرض {o['chosen_offer_id']}."


def _scam(o: dict, lang: str) -> str:
    found, total = len(o["found"]), o["total_red_flags"]
    if lang == "fr":
        return f"Vous avez repéré {found} signaux d'alerte sur {total}, avec {len(o['false_alarms'])} fausse(s) alerte(s)."
    return f"اكتشفت {found} من {total} علامات تحذير، مع {len(o['false_alarms'])} إنذار(ات) خاطئة."


def _goal(o: dict, lang: str) -> str:
    status, months = o["status"], o.get("months_needed")
    texts = {
        "reached": ("L'objectif est déjà atteint.", "الهدف تحقق بالفعل."),
        "on_track": (f"À ce rythme, l'objectif est atteint en {months} mois.", f"بهذا النسق، يتحقق الهدف في {months} شهر."),
        "no_contribution": ("Sans versement mensuel, l'objectif ne peut pas être atteint.",
                            "دون مساهمة شهرية لا يمكن بلوغ الهدف."),
        "insufficient_data": ("Données insuffisantes : il manque le montant visé ou déjà épargné.",
                              "بيانات غير كافية: ينقص المبلغ المستهدف أو المدّخر."),
    }[status]
    return texts[0] if lang == "fr" else texts[1]


def _budget(o: dict, lang: str) -> str:
    left, over = display(o["left_over"]), o.get("over_budget_by") or 0
    if lang == "fr":
        head = (f"Le plan dépasse le revenu de {display(over)}." if over
                else f"Après toutes les enveloppes, il reste {left} par mois.")
        return head + (" Les charges fixes sont couvertes." if o.get("fixed_covered") else
                       " Attention : les charges fixes ne sont pas couvertes.")
    head = f"الخطة تتجاوز الدخل بـ {display(over)}." if over else f"بعد كل الأظرف يبقى {left} في الشهر."
    return head + (" المصاريف الثابتة مغطاة." if o.get("fixed_covered") else " تنبيه: المصاريف الثابتة غير مغطاة.")


OPTION_NAMES = {"cash": ("payer comptant", "الدفع نقدًا"), "installments": ("payer par tranches", "الدفع بالأقساط"),
                "save_first": ("épargner d'abord", "الادخار أولًا")}


def _purchase(o: dict, lang: str) -> str:
    i = 0 if lang == "fr" else 1
    chosen, safe = o["chosen"], o.get("cheapest_safe")
    total = display(o["options"][chosen]["total_paid"])
    if lang == "fr":
        text = f"Votre choix ({OPTION_NAMES[chosen][i]}) coûte {total} au total."
        if safe and safe != chosen:
            text += (f" L'option la moins chère qui garde une réserve est : {OPTION_NAMES[safe][i]} "
                     f"({display(o['options'][safe]['total_paid'])}).")
        return text
    text = f"اختيارك ({OPTION_NAMES[chosen][i]}) يكلّف {total} في المجموع."
    if safe and safe != chosen:
        text += f" الخيار الأقل كلفة مع الحفاظ على احتياطي هو: {OPTION_NAMES[safe][i]} ({display(o['options'][safe]['total_paid'])})."
    return text


SUMMARIES = {"income_smoothing": _income, "loan_comparison": _loan, "scam_spotting": _scam, "goal_projection": _goal,
             "budget_plan": _budget, "purchase_options": _purchase}

MISTAKES_HEAD = {"fr": "Voici vos réponses à revoir :", "ar": "هذه الإجابات التي تحتاج مراجعة:"}
ALL_CORRECT = {"fr": "Toutes vos réponses sont justes. Essayez maintenant une simulation.",
               "ar": "كل إجاباتك صحيحة. جرّب الآن محاكاة."}


def mistakes_text(lang: str, feedback: dict) -> str:
    """Item-level feedback from stored official explanations (quiz), or the simulator summary (simulation)."""
    lang = "fr" if lang == "fr" else "ar"
    if feedback.get("kind") == "simulation":
        return simulation_summary(feedback["engine"], feedback["outputs"], lang) if feedback.get("outputs") else ""
    wrong = [i for i in feedback.get("items", []) if not i["correct"]]
    if not wrong:
        return ALL_CORRECT[lang]
    parts = [MISTAKES_HEAD[lang]]
    for i in wrong:
        expected = "Bonne réponse" if lang == "fr" else "الإجابة الصحيحة"
        parts.append(f"{i['prompt']} {expected} : {i['expected']}. {i['explanation']}")
    return "\n".join(parts)


def simulation_summary(engine: str, outputs: dict, lang: str) -> str:
    return SUMMARIES[engine](outputs, "fr" if lang == "fr" else "ar")


def fallback_text(lang: str, *, consent: bool, engine: str | None = None, outputs: dict | None = None,
                  open_simulation: bool = False, lesson_summary: str | None = None) -> str:
    lang = "fr" if lang == "fr" else "ar"
    prefix = "" if consent else NO_CONSENT[lang]
    if engine and outputs:
        return prefix + simulation_summary(engine, outputs, lang)
    if open_simulation:
        return prefix + OPEN_SIMULATION[lang]
    if lesson_summary:
        return prefix + lesson_summary
    return prefix + OFFLINE[lang] if consent else prefix.strip()
