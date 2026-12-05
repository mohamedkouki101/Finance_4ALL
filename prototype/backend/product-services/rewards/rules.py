"""Visible, versioned reward rules (``rewards-rules-v1``), levels and challenges. FR/AR texts.

Design rules (brief, pillar 2 + CLAUDE.md):
- Reward healthy habits, never spending more: no rule depends on an amount, and
  payment rules fire once (first time), not per transaction.
- Only VERIFIED behavior: completed transactions from the wallet integration, or
  events from other modules (savings, budgets, learning, security settings).
- Never reward giving consent to data collection (consent must stay free).
- Levels measure the variety of responsible habits, not wealth or points.
- Points have no cash value.
"""
from __future__ import annotations

from dataclasses import dataclass

RULE_VERSION = "rewards-rules-v1"


@dataclass(frozen=True)
class Rule:
    code: str
    points: int
    family: str
    cap: str  # once | weekly | per_ref
    weekly_max: int | None = None


RULES: dict[str, Rule] = {r.code: r for r in (
    Rule("first_digital_payment", 50, "payments", "once"),
    Rule("first_bill_payment", 30, "payments", "once"),
    Rule("first_protected_sale", 40, "payments", "once"),
    Rule("first_protected_purchase", 40, "safety", "once"),
    Rule("security_feature", 20, "safety", "per_ref"),
    Rule("savings_week", 15, "saving", "weekly"),
    Rule("budget_week_kept", 20, "budgeting", "weekly"),
    Rule("learning_completed", 10, "learning", "per_ref", weekly_max=3),
)}
CHALLENGE_BONUS = "challenge_bonus"

PAYMENT_TYPES = frozenset({"merchant_payment", "transfer", "bill_payment", "qr_payment"})
SAVINGS_TYPES = frozenset({"savings_deposit"})
# Security features that protect the user WITHOUT sharing more data. Not "security_signals_consent".
SECURITY_FEATURES = frozenset({"lock_screen_privacy", "trusted_contact", "quiet_hours", "spending_threshold"})

FAMILIES = ("payments", "safety", "saving", "budgeting", "learning")
LEVELS = (  # (code, minimum number of distinct habit families)
    ("beginner", 0), ("explorer", 2), ("smart_user", 3), ("independent", 5),
)


def level_for(family_count: int) -> tuple[str, str | None, int | None]:
    """(level, next level, families still needed)."""
    current = [c for c, need in LEVELS if family_count >= need][-1]
    nxt = next(((c, need) for c, need in LEVELS if need > family_count), None)
    return current, (nxt[0] if nxt else None), (nxt[1] - family_count if nxt else None)


@dataclass(frozen=True)
class Challenge:
    code: str
    rule: str
    target: int
    bonus: int


CHALLENGES: dict[str, Challenge] = {c.code: c for c in (
    Challenge("save_3_weeks", "savings_week", 3, 30),
    Challenge("budget_2_weeks", "budget_week_kept", 2, 30),
    Challenge("learn_3", "learning_completed", 3, 20),
)}

DISCLAIMER = {
    "fr": "Les points FinALL n'ont aucune valeur monétaire et ne sont pas de l'argent (prototype).",
    "ar": "نقاط FinALL ليست مالًا وليست لها أي قيمة نقدية (نموذج أولي).",
}

TEXT: dict[str, dict[str, tuple[str, str]]] = {  # code -> lang -> (title, how to earn)
    "first_digital_payment": {"fr": ("Premier paiement numérique", "Réussir votre premier paiement ou transfert avec le portefeuille."),
                              "ar": ("أول دفع رقمي", "إتمام أول عملية دفع أو تحويل بالمحفظة.")},
    "first_bill_payment": {"fr": ("Première facture payée", "Payer une facture depuis le portefeuille pour la première fois."),
                           "ar": ("أول فاتورة مدفوعة", "دفع فاتورة من المحفظة لأول مرة.")},
    "first_protected_sale": {"fr": ("Première vente protégée", "Terminer une première vente avec le paiement protégé."),
                             "ar": ("أول بيع محمي", "إتمام أول عملية بيع بالدفع المحمي.")},
    "first_protected_purchase": {"fr": ("Premier achat protégé", "Terminer un premier achat en ligne avec le paiement protégé."),
                                 "ar": ("أول شراء محمي", "إتمام أول شراء عبر الإنترنت بالدفع المحمي.")},
    "security_feature": {"fr": ("Compte mieux protégé", "Activer une protection : masquer les détails sur l'écran verrouillé, contact de confiance, heures calmes ou limite de dépenses (une fois chacune)."),
                         "ar": ("حساب أكثر أمانًا", "تفعيل حماية: إخفاء التفاصيل على شاشة القفل، جهة اتصال موثوقة، ساعات الهدوء أو حد للإنفاق (مرة لكل واحدة).")},
    "savings_week": {"fr": ("Semaine d'épargne", "Mettre de côté un montant, quel qu'il soit, au moins une fois dans la semaine."),
                     "ar": ("أسبوع ادخار", "ادخار أي مبلغ مرة واحدة على الأقل خلال الأسبوع.")},
    "budget_week_kept": {"fr": ("Limite respectée", "Terminer une semaine sous la limite de dépenses que vous avez choisie."),
                         "ar": ("احترام الحد", "إنهاء أسبوع دون تجاوز حد الإنفاق الذي اخترته.")},
    "learning_completed": {"fr": ("Leçon terminée", "Terminer une leçon ou un quiz (3 par semaine au maximum)."),
                           "ar": ("درس مكتمل", "إكمال درس أو اختبار (3 في الأسبوع كحد أقصى).")},
    "challenge_bonus": {"fr": ("Défi réussi", "Bonus quand vous terminez un défi."),
                        "ar": ("تحدٍّ ناجح", "مكافأة عند إكمال تحدٍّ.")},
    # levels
    "beginner": {"fr": ("Débutant", ""), "ar": ("مبتدئ", "")},
    "explorer": {"fr": ("Explorateur", ""), "ar": ("مستكشف", "")},
    "smart_user": {"fr": ("Utilisateur averti", ""), "ar": ("مستخدم واعٍ", "")},
    "independent": {"fr": ("Indépendant", ""), "ar": ("مستقل", "")},
    # habit families
    "payments": {"fr": ("Paiements numériques", ""), "ar": ("المدفوعات الرقمية", "")},
    "safety": {"fr": ("Sécurité", ""), "ar": ("الأمان", "")},
    "saving": {"fr": ("Épargne", ""), "ar": ("الادخار", "")},
    "budgeting": {"fr": ("Budget", ""), "ar": ("الميزانية", "")},
    "learning": {"fr": ("Apprentissage", ""), "ar": ("التعلّم", "")},
    # challenges
    "save_3_weeks": {"fr": ("Épargner 3 semaines", "Mettre de côté pendant 3 semaines différentes."),
                     "ar": ("ادخار 3 أسابيع", "الادخار خلال 3 أسابيع مختلفة.")},
    "budget_2_weeks": {"fr": ("2 semaines sous la limite", "Respecter votre limite hebdomadaire 2 semaines."),
                       "ar": ("أسبوعان تحت الحد", "احترام حدك الأسبوعي لمدة أسبوعين.")},
    "learn_3": {"fr": ("3 leçons", "Terminer 3 leçons ou quiz."), "ar": ("3 دروس", "إكمال 3 دروس أو اختبارات.")},
}

GRANT_MSG = {
    "fr": ("+{points} points : {title}", "Bravo ! {how} Les points ne sont pas de l'argent."),
    "ar": ("+{points} نقطة: {title}", "أحسنت! {how} النقاط ليست مالًا."),
}


def t(code: str, lang: str) -> tuple[str, str]:
    return TEXT[code]["ar" if lang == "ar" else "fr"]
