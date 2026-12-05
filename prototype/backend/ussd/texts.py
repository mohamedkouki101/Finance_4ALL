"""USSD screens in French and Arabic, plus ``render()``, which enforces the screen length.

Real networks carry at most 160 octets per USSD screen: 182 characters when every character
is in the GSM-7 basic set, but only 80 when one character forces UCS-2 (all Arabic, and
French letters such as ç, ê, ô). The French texts therefore avoid those letters.
Tone: plain and non-judgmental. Every money screen says it is simulated.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)

GSM7_LIMIT = 182
UCS2_LIMIT = 80
_GSM7 = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)

TEXTS: dict[str, dict[str, str]] = {
    "fr": {
        "menu": "{brand} (SIMULATION)\n1 Solde\n2 Envoyer\n3 Derniers mouvements\n4 Bilan du jour\n"
                "5 Sécurité\n6 Aide\n0 Langue",
        "pin": "Entrez votre PIN (4 chiffres).\nNe le partagez jamais.",
        "pin_wrong": "PIN incorrect. Essais restants: {left}\nEntrez votre PIN:",
        "pin_locked_now": "PIN bloqué après {max} essais. Réessayez dans {minutes} min.",
        "locked": "Accès bloqué. Réessayez dans {minutes} min.",
        "balance": "Solde: {amount}\n(données simulées)",
        "ask_recipient": "Numéro du destinataire (8 chiffres):",
        "bad_recipient": "Destinataire introuvable. Vérifiez le numéro.",
        "self_recipient": "Vous ne pouvez pas vous envoyer de l'argent.",
        "ask_amount": "Montant en DT (max {max}):",
        "bad_amount": "Montant invalide.",
        "over_limit": "Montant au-dessus de la limite ({max} par envoi).",
        "over_daily": "Limite du jour atteinte. Reste aujourd'hui: {left}.",
        "confirm": "Envoyer {amount} à {name} ({phone})?\n1 Oui\n2 Non",
        "cancelled": "Opération annulée. Aucun envoi.",
        "insufficient": "Solde insuffisant. Aucun envoi.",
        "sent": "Envoyé: {amount} à {name}.\nRéf. {ref}\nSolde: {balance}\n(simulation)",
        "unavailable": "Service indisponible. Aucun envoi. Réessayez plus tard.",
        "blocked": "Vos envois USSD sont bloqués (par vous). Menu 5 pour débloquer.",
        "recent_header": "Derniers mouvements (DT):",
        "recent_empty": "Aucun mouvement.",
        "summary": "Aujourd'hui (simulation):\nEntrées {inc}\nSorties {out}\nOpérations: {n}\nBilan détaillé: prochainement.",
        "security": "Sécurité\n1 {toggle}\n2 Changer mon PIN",
        "toggle_block": "Bloquer mes envois",
        "toggle_unblock": "Débloquer mes envois",
        "blocked_done": "Envois USSD bloqués. Pour débloquer: menu 5 avec votre PIN, ou l'application.",
        "unblocked_done": "Envois USSD débloqués.",
        "new_pin": "Nouveau PIN (4 chiffres):",
        "weak_pin": "PIN trop simple (ex: 1234, 1111). Choisissez-en un autre:",
        "confirm_pin": "Confirmez le nouveau PIN:",
        "pin_mismatch": "Les PIN ne correspondent pas. Rien n'a été modifié.",
        "pin_changed": "PIN modifié.",
        "help": "Aide (simulation)\nNe partagez jamais votre PIN, avec personne.\n"
                "Téléphone perdu? Bloquez vos envois dans l'application.\n00 = retour au menu",
        "lang_menu": "1 Français\n2 العربية",
        "lang_saved": "Langue enregistrée.",
        "invalid": "Choix invalide.",
        "activation": "{brand} (SIMULATION)\nActivation USSD\nCode d'activation (6 chiffres, dans l'application):",
        "activation_wrong": "Code incorrect. Essais restants: {left}\nCode d'activation:",
        "activation_failed": "Activation annulée. Recommencez depuis l'application.",
        "activation_expired": "Code expiré. Recommencez depuis l'application.",
        "choose_pin": "Choisissez votre PIN (4 chiffres):",
        "activated": "USSD activé. Composez {code} pour commencer.",
        "service_unknown": "Code de service inconnu.",
    },
    "ar": {
        "menu": "(محاكاة)\n1 الرصيد\n2 إرسال\n3 آخر العمليات\n4 ملخص اليوم\n5 الأمان\n6 مساعدة\n0 اللغة",
        "pin": "أدخل رمزك السري (4 أرقام).\nلا تشاركه أبدا.",
        "pin_wrong": "رمز خاطئ. المحاولات المتبقية: {left}\nأدخل رمزك السري:",
        "pin_locked_now": "تم القفل بعد {max} محاولات. أعد المحاولة بعد {minutes} دقيقة.",
        "locked": "الدخول مقفل. أعد المحاولة بعد {minutes} دقيقة.",
        "balance": "الرصيد: {amount}\n(بيانات محاكاة)",
        "ask_recipient": "رقم المستلم (8 أرقام):",
        "bad_recipient": "المستلم غير موجود. تحقق من الرقم.",
        "self_recipient": "لا يمكنك الإرسال إلى نفسك.",
        "ask_amount": "المبلغ بالدينار (الأقصى {max}):",
        "bad_amount": "مبلغ غير صالح.",
        "over_limit": "المبلغ يتجاوز الحد ({max} لكل إرسال).",
        "over_daily": "تم بلوغ الحد اليومي. المتبقي اليوم: {left}.",
        "confirm": "إرسال {amount} إلى {name} ({phone})؟\n1 نعم\n2 لا",
        "cancelled": "تم الإلغاء. لم يتم أي إرسال.",
        "insufficient": "الرصيد غير كاف. لم يتم أي إرسال.",
        "sent": "أرسلت {amount} إلى {name}\nمرجع {ref}\nالرصيد {balance}\n(محاكاة)",
        "unavailable": "الخدمة غير متاحة. لم يتم أي إرسال.",
        "blocked": "الإرسال مقفل بطلبك. القائمة 5 لإلغاء القفل.",
        "recent_header": "آخر العمليات (DT):",
        "recent_empty": "لا توجد عمليات.",
        "summary": "اليوم (محاكاة):\nالمداخيل {inc}\nالمصاريف {out}\nالعمليات: {n}",
        "security": "الأمان\n1 {toggle}\n2 تغيير الرمز السري",
        "toggle_block": "قفل الإرسال",
        "toggle_unblock": "إلغاء قفل الإرسال",
        "blocked_done": "تم قفل الإرسال. لإلغائه: القائمة 5 مع الرمز أو التطبيق.",
        "unblocked_done": "تم إلغاء قفل الإرسال.",
        "new_pin": "الرمز الجديد (4 أرقام):",
        "weak_pin": "رمز سهل جدا. اختر رمزا آخر:",
        "confirm_pin": "أكد الرمز الجديد:",
        "pin_mismatch": "الرمزان غير متطابقين. لم يتغير شيء.",
        "pin_changed": "تم تغيير الرمز السري.",
        "help": "لا تشارك رمزك السري أبدا.\nفقدت هاتفك؟ اقفل الإرسال من التطبيق.\n00 للقائمة",
        "lang_menu": "1 Français\n2 العربية",
        "lang_saved": "تم حفظ اللغة.",
        "invalid": "اختيار غير صالح.",
        "activation": "تفعيل USSD (محاكاة)\nرمز التفعيل (6 أرقام من التطبيق):",
        "activation_wrong": "رمز خاطئ. المحاولات المتبقية: {left}\nرمز التفعيل:",
        "activation_failed": "تم إلغاء التفعيل. أعد من التطبيق.",
        "activation_expired": "انتهت صلاحية الرمز. أعد من التطبيق.",
        "choose_pin": "اختر رمزك السري (4 أرقام):",
        "activated": "تم التفعيل. اطلب {code} للبدء.",
        "service_unknown": "رمز الخدمة غير معروف.",
    },
}

KINDS = {
    "fr": {"deposit": "Versement", "withdrawal": "Retrait", "transfer_in": "Transfert entrant",
           "transfer_out": "Transfert sortant", "merchant_payment": "Paiement marchand"},
    "ar": {"deposit": "إيداع", "withdrawal": "سحب", "transfer_in": "وارد", "transfer_out": "صادر",
           "merchant_payment": "شراء"},
}
CREDIT_KINDS = {"deposit", "transfer_in"}

# Security notices sent through dimension 4 (app notification + the user's simulated push/SMS).
# Never an amount, a PIN or a full phone number. Calm wording: what happened, what to do if it wasn't you.
NOTICES: dict[str, dict[str, tuple[str, str]]] = {
    "fr": {
        "pin_locked": ("Code PIN USSD bloqué",
                       "3 PIN incorrects ont été saisis sur votre numéro {phone}. L'accès USSD est bloqué "
                       "{minutes} min. Si ce n'était pas vous, bloquez vos envois dans l'application."),
        "transfers_blocked": ("Envois USSD bloqués",
                              "Vos envois par USSD sont bloqués. Pour les débloquer: menu 5 avec votre PIN, "
                              "ou l'application."),
        "transfers_unblocked": ("Envois USSD débloqués",
                                "Vos envois par USSD sont de nouveau possibles. Si ce n'était pas vous, "
                                "bloquez-les dans l'application et changez votre PIN."),
        "pin_changed": ("Code PIN USSD modifié",
                        "Votre PIN USSD vient d'être modifié. Si ce n'était pas vous, bloquez vos envois "
                        "dans l'application."),
        "activated": ("USSD activé",
                      "Le numéro {phone} peut maintenant utiliser le service USSD (simulation). "
                      "Si ce n'était pas vous, retirez-le dans l'application."),
        "activation_failed": ("Activation USSD annulée",
                              "3 codes incorrects ont été saisis pour le numéro {phone}. Recommencez depuis "
                              "l'application si vous le souhaitez."),
    },
    "ar": {
        "pin_locked": ("تم قفل الرمز السري لـ USSD",
                       "تم إدخال 3 رموز خاطئة على رقمك {phone}. الدخول عبر USSD مقفل {minutes} دقيقة. "
                       "إذا لم تكن أنت، اقفل الإرسال من التطبيق."),
        "transfers_blocked": ("تم قفل الإرسال عبر USSD",
                              "الإرسال عبر USSD مقفل. لإلغاء القفل: القائمة 5 مع رمزك السري أو التطبيق."),
        "transfers_unblocked": ("تم إلغاء قفل الإرسال عبر USSD",
                                "يمكنك الإرسال عبر USSD من جديد. إذا لم تكن أنت، اقفله من التطبيق وغير رمزك السري."),
        "pin_changed": ("تم تغيير الرمز السري لـ USSD",
                        "تم تغيير رمزك السري لـ USSD. إذا لم تكن أنت، اقفل الإرسال من التطبيق."),
        "activated": ("تم تفعيل USSD",
                      "يمكن للرقم {phone} الآن استعمال خدمة USSD (محاكاة). إذا لم تكن أنت، احذفه من التطبيق."),
        "activation_failed": ("تم إلغاء تفعيل USSD",
                              "تم إدخال 3 رموز خاطئة للرقم {phone}. يمكنك إعادة المحاولة من التطبيق."),
    },
}


def notice(lang: str, action: str, **params: object) -> tuple[str, str]:
    title, body = (NOTICES.get(lang) or NOTICES["fr"])[action]
    return title, body.format(**params)


# Shown before the user's language is known (unknown number): both languages, still within 80.
UNKNOWN_NUMBER = "Numéro non inscrit.\nرقم غير مسجل."


def limit_for(body: str) -> int:
    return GSM7_LIMIT if set(body) <= _GSM7 else UCS2_LIMIT


def fits(body: str) -> bool:
    return len(body) <= limit_for(body)


def t(lang: str, key: str, **params: object) -> str:
    table = TEXTS.get(lang) or TEXTS["fr"]
    return table[key].format(**params)


def render(kind: str, body: str) -> str:
    """``CON``/``END`` + body, cut to the network limit (tests make sure no screen needs the cut)."""
    limit = limit_for(body)
    if len(body) > limit:
        log.warning("ussd screen over %s chars (%s), truncated", limit, len(body))
        body = body[: limit - 3] + "..."
    return f"{kind} {body}"
