"""Deterministic mentor replies: refusal, Copilot handoff and the offline/fallback explanation.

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

HANDOFF = {
    "fr": "Pour vos propres dépenses, votre solde ou vos transactions, demandez au Copilot (onglet Copilot) : "
          "il lit vos données réelles. Ici, je vous aide à apprendre avec des situations d'entraînement.",
    "ar": "لمصاريفك أو رصيدك أو معاملاتك، اسأل المساعد Copilot (تبويب Copilot): "
          "هو يقرأ بياناتك الحقيقية. هنا أساعدك على التعلّم بوضعيات تدريبية.",
}

HANDOFF["tn"] = ("باش تعرف قدّاش صرفت ولا قدّاش عندك في الحساب، اسأل الـCopilot (تبويب Copilot): "
                 "هو يقرا المعطيات الحقيقية متاعك. هوني نعاونك تتعلّم بوضعيات تدريب.")

# Shown before the Arabic answer when Derja rendering failed or is not configured.
DERJA_FALLBACK_NOTE = "ما نجمتش نجاوب بالتونسي توّا، هاذي الإجابة بالعربية:"

OFFLINE = {
    "fr": "Le mentor IA n'est pas disponible pour le moment (mode hors-ligne). "
          "Continuez vos missions : les résultats sont calculés par le simulateur.",
    "ar": "المرشد الذكي غير متاح حاليًا (وضع دون اتصال). "
          "واصل مهامك: النتائج يحسبها المحاكي.",
}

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
