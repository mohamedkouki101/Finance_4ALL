"""Security engine: explainable, rules-based anomaly detection (PDF pillar 4, "rules first").

Output = a risk *indicator* (score, level, reasons, recommended action), never a
fraud verdict, and it never blocks, delays or reverses anything.

Fairness rules:
* Short or empty history is never a penalty: the amount check is SKIPPED
  (and says so) until there are enough past payments.
* Device and region signals are used only with the user's consent and are
  stored as salted hashes. They are never used for anything except these checks.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import money, templates
from .config import get_settings
from .models import NotificationPreference, ObservedSpending, RiskAssessment, SecurityBaseline
from .periods import to_naive_utc, utcnow
from .schemas import TransactionEvent

RISK_RULE_VERSION = "risk-rules-v1"

# Rule parameters (visible, testable). Points add up to a score.
MIN_HISTORY = 5  # past completed payments needed before judging an amount as unusual
BASELINE_DAYS = 90
AMOUNT_RATIO = 4  # amount >= 4x the user's median payment ...
AMOUNT_FLOOR_MILLIMES = 100_000  # ... and at least 100 DT (everyday amounts are never flagged)
VELOCITY_COUNT, VELOCITY_MINUTES = 4, 10
FAILURE_COUNT, FAILURE_MINUTES = 3, 15
FAILED_AUTH_COUNT = 2
DUPLICATE_MINUTES = 5

POINTS = {
    "amount_deviation": 35,
    "velocity": 30,
    "repeated_failures": 25,
    "new_device": 30,
    "new_region": 20,
    "failed_auth": 25,
    "possible_duplicate": 30,
}
LEVELS = ((70, "high"), (30, "medium"), (1, "low"))
ACTIONS = {
    "none": "none",
    "low": "record_only",
    "medium": "ask_user_to_confirm",
    "high": "ask_user_to_confirm_and_suggest_provider_verification",
}

CHECK_NAMES = {
    "fr": {
        "amount_deviation": "montant",
        "velocity": "fréquence",
        "repeated_failures": "échecs répétés",
        "new_device": "appareil",
        "new_region": "région",
        "failed_auth": "authentification",
        "possible_duplicate": "doublon",
    },
    "ar": {
        "amount_deviation": "المبلغ",
        "velocity": "التواتر",
        "repeated_failures": "الإخفاقات المتكررة",
        "new_device": "الجهاز",
        "new_region": "المنطقة",
        "failed_auth": "التحقق",
        "possible_duplicate": "التكرار",
    },
}
_NO_ISSUE = {"fr": "Sans anomalie : {names}.", "ar": "دون ملاحظات: {names}."}
_NONE = {"fr": "Aucun signal inhabituel.", "ar": "لا توجد إشارات غير معتادة."}


def hash_signal(value: str) -> str:
    salt = get_settings().signal_salt
    return hashlib.sha256(f"{salt}:{value.strip().lower()}".encode()).hexdigest()


def level_for(score: int) -> str:
    for floor, level in LEVELS:
        if score >= floor:
            return level
    return "none"


def explanation(lang: str, level: str, reasons: list[dict], checks: list[dict]) -> str:
    lang = lang if lang in CHECK_NAMES else "fr"
    passed = [CHECK_NAMES[lang][c["code"]] for c in checks if c["result"] == "passed"]
    if not reasons:
        head = _NONE[lang]
    else:
        lvl = templates.RISK_LEVELS[lang][level]
        head = f"{lvl.capitalize()} — " + templates.join_reasons(lang, [r["detail"] for r in reasons]) + "."
    tail = (" " + _NO_ISSUE[lang].format(names=", ".join(passed))) if passed else ""
    return head + tail


def _count(session: Session, user_id: str, status: str, start: datetime, end: datetime) -> int:
    return int(
        session.scalar(
            select(func.count()).where(
                ObservedSpending.user_id == user_id,
                ObservedSpending.status == status,
                ObservedSpending.reversed.is_(False),
                ObservedSpending.occurred_at >= start,
                ObservedSpending.occurred_at <= end,
            )
        )
        or 0
    )


def _baseline_signal(session: Session, user_id: str, signal: str, raw: str) -> str:
    """Return 'first' (nothing known yet), 'known' or 'new', and record the value."""
    h = raw[7:] if raw.startswith("sha256:") else hash_signal(raw)  # retries use the stored hash
    known = session.scalars(
        select(SecurityBaseline).where(SecurityBaseline.user_id == user_id, SecurityBaseline.signal == signal)
    ).all()
    match = next((k for k in known if k.value_hash == h), None)
    now = to_naive_utc(utcnow())
    if match:
        match.last_seen = now
        return "known"
    session.add(SecurityBaseline(user_id=user_id, signal=signal, value_hash=h, first_seen=now, last_seen=now))
    session.flush()
    return "new" if known else "first"


def assess(session: Session, event: TransactionEvent, prefs: NotificationPreference) -> RiskAssessment | None:
    """Evaluate one debit (completed or failed). Idempotent per (user, txn)."""
    if event.direction != "debit" or event.status not in ("completed", "failed"):
        return None
    existing = session.scalar(
        select(RiskAssessment).where(RiskAssessment.user_id == event.user_id, RiskAssessment.txn_id == event.txn_id)
    )
    if existing:
        return None

    lang = prefs.language
    user = event.user_id
    amount = money.to_millimes(event.amount)
    occ = to_naive_utc(event.occurred_at)
    reasons: list[dict] = []
    checks: list[dict] = []

    def hit(code: str, **params) -> None:
        reasons.append({"code": code, "points": POINTS[code], "detail": templates.reason_text(lang, code, params)})
        checks.append({"code": code, "result": "triggered", "note": None})

    def ok(code: str, note: str | None = None) -> None:
        checks.append({"code": code, "result": "passed", "note": note})

    def skip(code: str, note: str) -> None:
        checks.append({"code": code, "result": "skipped", "note": note})

    # 1. Unusual amount vs the user's own history (completed payments only)
    if event.status == "completed":
        history = sorted(
            session.scalars(
                select(ObservedSpending.amount_millimes).where(
                    ObservedSpending.user_id == user,
                    ObservedSpending.status == "completed",
                    ObservedSpending.reversed.is_(False),
                    ObservedSpending.txn_id != event.txn_id,
                    ObservedSpending.occurred_at >= occ - timedelta(days=BASELINE_DAYS),
                    ObservedSpending.occurred_at < occ,
                )
            ).all()
        )
        if len(history) < MIN_HISTORY:
            skip("amount_deviation", f"insufficient history ({len(history)}<{MIN_HISTORY}); never counted against the user")
        else:
            median = history[(len(history) - 1) // 2]
            if median > 0 and amount >= AMOUNT_RATIO * median and amount >= AMOUNT_FLOOR_MILLIMES:
                hit("amount_deviation", ratio=f"{amount / median:.1f}", median=money.display(median))
            else:
                ok("amount_deviation")

        # 2. Velocity: many completed payments in a short window (current one included)
        n = _count(session, user, "completed", occ - timedelta(minutes=VELOCITY_MINUTES), occ)
        if n >= VELOCITY_COUNT:
            hit("velocity", count=n, minutes=VELOCITY_MINUTES)
        else:
            ok("velocity")

        # 3. Possible duplicate: same amount + counterparty, different txn, within a few minutes
        dup = session.scalar(
            select(func.count()).where(
                ObservedSpending.user_id == user,
                ObservedSpending.status == "completed",
                ObservedSpending.reversed.is_(False),
                ObservedSpending.txn_id != event.txn_id,
                ObservedSpending.amount_millimes == amount,
                ObservedSpending.counterparty_label == event.counterparty_label,
                ObservedSpending.occurred_at >= occ - timedelta(minutes=DUPLICATE_MINUTES),
                ObservedSpending.occurred_at <= occ + timedelta(minutes=DUPLICATE_MINUTES),
            )
        )
        if event.counterparty_label and dup:
            hit("possible_duplicate", minutes=DUPLICATE_MINUTES)
        elif event.counterparty_label:
            ok("possible_duplicate")
        else:
            skip("possible_duplicate", "counterparty not provided")

    # 4. Repeated failures (failed debits, current one included)
    f = _count(session, user, "failed", occ - timedelta(minutes=FAILURE_MINUTES), occ)
    if f >= FAILURE_COUNT:
        hit("repeated_failures", count=f, minutes=FAILURE_MINUTES)
    else:
        ok("repeated_failures")

    # 5. Failed authentication attempts reported by the wallet
    if event.auth_failed_attempts is None:
        skip("failed_auth", "not provided by the wallet")
    elif event.auth_failed_attempts >= FAILED_AUTH_COUNT:
        hit("failed_auth", count=event.auth_failed_attempts)
    else:
        ok("failed_auth")

    # 6/7. Device and coarse region: consent required
    for code, signal, raw in (
        ("new_device", "device", event.device_id),
        ("new_region", "region", event.location_region),
    ):
        if not prefs.security_signals_consent:
            skip(code, "no consent for device/location signals")
        elif not raw:
            skip(code, "not provided")
        else:
            state = _baseline_signal(session, user, signal, raw)
            if state == "new":
                hit(code)
            else:
                ok(code, "first value recorded" if state == "first" else None)

    score = sum(r["points"] for r in reasons)
    level = level_for(score)
    assessment = RiskAssessment(
        user_id=user,
        txn_id=event.txn_id,
        source_event_id=event.event_id,
        risk_score=score,
        risk_level=level,
        reasons=reasons,
        checks=checks,
        recommended_action=ACTIONS[level],
        rule_version=RISK_RULE_VERSION,
        simulated=event.simulated,
    )
    session.add(assessment)
    session.flush()
    return assessment


def provider_verification(level: str) -> str:
    """Step-up authentication belongs to the wallet provider; no integration exists yet."""
    return "suggested_not_supported_simulated" if level in ("medium", "high") else "not_needed"
