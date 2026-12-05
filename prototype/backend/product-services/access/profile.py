"""Context-aware experience profile: deterministic rules, every decision explained.

Inputs: the user's own choices (``acc_preferences``) and two standard client hints sent with the
request (``Save-Data``, ``ECT``), which are used for this answer only and never stored.
The user's explicit choice always wins over a hint. Nothing about the person is inferred
(no disability, literacy or income guess): only what they chose and how the network behaves now.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import AccessPreference

RULE_VERSION = "access-profile-v1"
SLOW_ECT = {"slow-2g", "2g"}

REASONS = {
    "lite_user_on": ("Mode léger activé par vous.", "الوضع الخفيف مفعل بطلبك."),
    "lite_user_off": ("Mode léger désactivé par vous.", "الوضع الخفيف معطل بطلبك."),
    "lite_save_data": ("Votre téléphone demande d'économiser les données.", "هاتفك يطلب توفير البيانات."),
    "lite_slow_network": ("Connexion lente détectée maintenant.", "تم رصد اتصال بطيء الآن."),
    "simplified_user": ("Mode simplifié choisi par vous: moins de choix, étapes guidées.",
                        "الوضع المبسط باختيارك: خيارات أقل وخطوات موجهة."),
    "ussd_suggested": ("Connexion faible: le service USSD marche sans internet.",
                       "اتصال ضعيف: خدمة USSD تعمل بدون إنترنت."),
    "language_default": ("Langue par défaut: français. Vous pouvez la changer.",
                         "اللغة الافتراضية: الفرنسية. يمكنك تغييرها."),
}


def defaults(user_id: str) -> AccessPreference:
    return AccessPreference(user_id=user_id, interface_mode="standard", guided_help=False, text_size="normal",
                            high_contrast=False, reduce_motion=False, screen_reader_hints=False, low_data="auto")


@dataclass(frozen=True)
class Hints:
    save_data: bool = False
    ect: str | None = None  # slow-2g | 2g | 3g | 4g

    @classmethod
    def from_headers(cls, save_data: str | None, ect: str | None) -> Hints:
        ect = (ect or "").strip().lower() or None
        return cls(save_data=(save_data or "").strip().lower() == "on",
                   ect=ect if ect in {"slow-2g", "2g", "3g", "4g"} else None)


def resolve(prefs: AccessPreference, hints: Hints, language: str | None, ussd_status: str | None,
            service_code: str) -> dict:
    reasons: list[str] = []
    slow = hints.ect in SLOW_ECT
    if prefs.low_data == "on":
        lite = True
        reasons.append("lite_user_on")
    elif prefs.low_data == "off":
        lite = False
        reasons.append("lite_user_off")
    else:
        lite = hints.save_data or slow
        if hints.save_data:
            reasons.append("lite_save_data")
        elif slow:
            reasons.append("lite_slow_network")
    simplified = prefs.interface_mode == "simplified"
    if simplified:
        reasons.append("simplified_user")
    suggest_ussd = slow and ussd_status != "active"
    if suggest_ussd:
        reasons.append("ussd_suggested")
    if language is None:
        reasons.append("language_default")
    return {
        "interface_mode": prefs.interface_mode,
        "guided_help": prefs.guided_help or simplified,
        "lite_mode": lite,
        "text_size": prefs.text_size,
        "high_contrast": prefs.high_contrast,
        "reduce_motion": prefs.reduce_motion,
        "screen_reader_hints": prefs.screen_reader_hints,
        "language": language or "fr",
        "language_source": "app_preferences" if language else "default",
        "ussd": {"suggested": suggest_ussd, "status": ussd_status or "not_linked", "service_code": service_code,
                 "simulated": True},
        "reasons": [{"code": c, "fr": REASONS[c][0], "ar": REASONS[c][1]} for c in reasons],
        "hints_used": {"save_data": hints.save_data, "ect": hints.ect, "stored": False},
        "rule_version": RULE_VERSION,
    }
