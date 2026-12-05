"""USSD channel service: binds the pure menu to the database, the ledger port and the hooks.

Never logs ``text`` (it contains PIN digits). Balances always come from the ledger port.
"""
from __future__ import annotations

import hashlib
import logging
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import hooks, menu, pin, texts
from .config import get_settings
from .ledger import InsufficientFunds, LedgerUnavailable, get_ledger
from .models import AuditEvent, PhoneLink, Receipt, StepCheck, UssdSession
from .util import aware, mask_phone, naive, tunis_day, tunis_day_bounds_utc, utcnow

log = logging.getLogger(__name__)
RULE_VERSION = "ussd-v1"


class EnrollmentError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def audit(session: Session, link: PhoneLink | None, action: str, phone: str, **details: object) -> None:
    session.add(AuditEvent(user_id=link.user_id if link else None, phone_masked=mask_phone(phone),
                           action=action, details=details))


def resolve_language(link: PhoneLink) -> str:
    return link.language or hooks.app_language(link.user_id) or "fr"


NOTICE_ACTIONS = {"pin_locked", "transfers_blocked", "transfers_unblocked", "pin_changed", "activated",
                  "activation_failed"}


def queue_notice(session: Session, link: PhoneLink, action: str, **params: object) -> None:
    """Security notice sent through dimension 4 once the change is committed (never before)."""
    session.info.setdefault("ussd_notices", []).append(
        (link.user_id, resolve_language(link), action, mask_phone(link.phone_e164), params))


def flush_notices(session: Session) -> None:
    for user_id, lang, action, phone, params in session.info.pop("ussd_notices", []):
        title, body = texts.notice(lang, action, phone=phone, **params)
        hooks.security_notice(user_id, title, body, f"ussd:{action}:{uuid.uuid4().hex}",
                              {"action": action, "channel": "ussd", "simulated": True})


def drop_notices(session: Session) -> None:
    session.info.pop("ussd_notices", None)


def sent_today(session: Session, user_id: str, now: datetime) -> int:
    start, end = tunis_day_bounds_utc(tunis_day(now))
    total = session.scalar(select(func.coalesce(func.sum(Receipt.amount_millimes), 0)).where(
        Receipt.sender_user_id == user_id, Receipt.created_at >= start, Receipt.created_at < end))
    return int(total or 0)


# ------------------------------------------------------------------ menu ports
@dataclass
class _MenuPorts:
    session: Session
    link: PhoneLink
    session_id: str
    now: datetime
    lang: str
    after_commit: list = field(default_factory=list)

    def __post_init__(self) -> None:
        s = get_settings()
        self.brand, self.service_code = s.brand, s.service_code
        self.max_transfer_millimes, self.max_pin_attempts = s.max_transfer_millimes, s.max_pin_attempts
        self._s = s

    @property
    def transfers_blocked(self) -> bool:
        return self.link.transfers_blocked

    def lock_minutes_left(self) -> int:
        until = aware(self.link.locked_until)
        if until is None or until <= self.now:
            return 0
        return max(1, math.ceil((until - self.now).total_seconds() / 60))

    def _cached(self, position: int) -> StepCheck | None:
        return self.session.scalar(select(StepCheck).where(
            StepCheck.session_id == self.session_id, StepCheck.position == position))

    def check_pin(self, position: int, entered: str) -> tuple[str, int]:
        cached = self._cached(position)
        if cached is not None:
            return cached.verdict, cached.attempts_left
        if self.lock_minutes_left():
            return "locked", 0
        link, mx = self.link, self._s.max_pin_attempts
        if pin.verify_pin(entered, link.pin_salt, link.pin_hash):
            link.failed_pin_attempts, verdict, left = 0, "ok", mx
        else:
            link.failed_pin_attempts += 1
            left = mx - link.failed_pin_attempts
            verdict = "wrong"
            if left <= 0:
                link.failed_pin_attempts, left, verdict = 0, 0, "locked"
                link.locked_until = naive(self.now + timedelta(minutes=self._s.lockout_minutes))
                audit(self.session, link, "pin_locked", link.phone_e164, minutes=self._s.lockout_minutes)
                queue_notice(self.session, link, "pin_locked", minutes=self._s.lockout_minutes)
        self.session.add(StepCheck(session_id=self.session_id, position=position, kind="pin",
                                   verdict=verdict, attempts_left=left))
        self.session.flush()
        return verdict, left

    def balance(self) -> int:
        return get_ledger().get_balance(self.link.account_ref)

    def recent(self, n: int):
        return get_ledger().recent(self.link.account_ref, n)

    def today_totals(self) -> tuple[int, int, int]:
        today = tunis_day(self.now)
        entries = [e for e in get_ledger().recent(self.link.account_ref, 50) if tunis_day(e.occurred_at) == today]
        inc = sum(e.amount_millimes for e in entries if e.kind in texts.CREDIT_KINDS)
        out = sum(e.amount_millimes for e in entries if e.kind not in texts.CREDIT_KINDS)
        return inc, out, len(entries)

    def daily_summary(self) -> str | None:
        return hooks.daily_summary(self.link.user_id, self.lang)

    def find_recipient(self, phone_e164: str) -> menu.Recipient | None:
        other = self.session.get(PhoneLink, phone_e164)
        if other is None or other.status != "active":
            return None
        return menu.Recipient(other.phone_e164, other.display_name, other.user_id == self.link.user_id)

    def daily_left(self) -> int:
        return max(self._s.daily_limit_millimes - sent_today(self.session, self.link.user_id, self.now), 0)

    def transfer(self, recipient: menu.Recipient, amount: int, position: int) -> menu.TransferOutcome:
        link, ledger = self.link, get_ledger()
        # The PIN is never part of the key: (session, phone, position of the PIN step, recipient, amount).
        key = hashlib.sha256(
            f"{self.session_id}|{link.phone_e164}|{position}|{recipient.phone_e164}|{amount}".encode()).hexdigest()
        prior = self.session.scalar(select(Receipt).where(Receipt.idem_key == key))
        if prior is not None:  # aggregator retry: same receipt, no second transfer
            return menu.TransferOutcome("sent", prior.reference, self._safe_balance())
        if link.transfers_blocked:
            return menu.TransferOutcome("blocked")
        left = self.daily_left()
        if amount > left:
            return menu.TransferOutcome("over_daily", daily_left_millimes=left)
        to = self.session.get(PhoneLink, recipient.phone_e164)
        try:
            txn_id = ledger.transfer(link.account_ref, to.account_ref, amount, key, note="ussd transfer (simulated)")
        except InsufficientFunds:
            return menu.TransferOutcome("insufficient")
        except LedgerUnavailable:
            log.exception("ledger unavailable for ussd transfer")
            return menu.TransferOutcome("unavailable")
        receipt = Receipt(idem_key=key, session_id=self.session_id, sender_user_id=link.user_id,
                          recipient_user_id=to.user_id, sender_label=link.display_name,
                          recipient_label=to.display_name, amount_millimes=amount, ledger_txn_id=txn_id,
                          ledger_kind=ledger.kind, rule_version=RULE_VERSION,
                          simulated=ledger.kind != "fineract", created_at=naive(self.now))
        self.session.add(receipt)
        self.session.flush()
        receipt.reference = f"FF-{1000 + receipt.id}"
        audit(self.session, link, "transfer", link.phone_e164, reference=receipt.reference,
              ledger_txn_id=txn_id)
        self.session.commit()  # the money moved: record it before anything else can fail
        self.after_commit.append(hooks.UssdTransfer(
            reference=receipt.reference, ledger_txn_id=txn_id, ledger_kind=ledger.kind,
            sender_user_id=link.user_id, sender_account_ref=link.account_ref, sender_label=link.display_name,
            recipient_user_id=to.user_id, recipient_account_ref=to.account_ref, recipient_label=to.display_name,
            amount_millimes=amount, occurred_at=self.now, simulated=receipt.simulated))
        return menu.TransferOutcome("sent", receipt.reference, self._safe_balance())

    def _safe_balance(self) -> int | None:
        try:
            return self.balance()
        except LedgerUnavailable:
            return None

    def set_language(self, lang: str) -> None:
        # One language for app, alerts and USSD when dimension 4 can store it; else a USSD-only choice.
        self.link.language = None if hooks.save_app_language(self.link.user_id, lang) else lang

    def set_transfers_blocked(self, blocked: bool) -> None:
        if self.link.transfers_blocked != blocked:
            self.link.transfers_blocked = blocked
            action = "transfers_blocked" if blocked else "transfers_unblocked"
            audit(self.session, self.link, action, self.link.phone_e164, via="ussd")
            queue_notice(self.session, self.link, action)

    def change_pin(self, new_pin: str) -> None:
        salt = pin.new_salt()
        self.link.pin_salt, self.link.pin_hash = salt, pin.hash_pin(new_pin, salt)
        audit(self.session, self.link, "pin_changed", self.link.phone_e164, via="ussd")
        queue_notice(self.session, self.link, "pin_changed")


@dataclass
class _ActivationPorts:
    session: Session
    link: PhoneLink
    session_id: str
    now: datetime
    lang: str

    def __post_init__(self) -> None:
        s = get_settings()
        self.brand, self.service_code, self._s = s.brand, s.service_code, s

    def check_activation(self, position: int, code: str) -> tuple[str, int]:
        cached = self.session.scalar(select(StepCheck).where(
            StepCheck.session_id == self.session_id, StepCheck.position == position))
        if cached is not None:
            return cached.verdict, cached.attempts_left
        link = self.link
        expires = aware(link.activation_expires_at)
        if link.activation_hash is None or expires is None or expires <= self.now:
            return ("failed" if link.activation_hash is None else "expired"), 0
        if pin.verify_activation(link.phone_e164, code, link.activation_hash):
            verdict, left = "ok", 0
        else:
            link.activation_attempts += 1
            left = self._s.max_activation_attempts - link.activation_attempts
            verdict = "wrong"
            if left <= 0:
                verdict, left = "failed", 0
                link.activation_hash = link.activation_expires_at = None
                audit(self.session, link, "activation_failed", link.phone_e164)
                queue_notice(self.session, link, "activation_failed")
        self.session.add(StepCheck(session_id=self.session_id, position=position, kind="activation",
                                   verdict=verdict, attempts_left=left))
        self.session.flush()
        return verdict, left

    def activate(self, new_pin: str) -> None:
        link = self.link
        if link.status == "active":  # retry of the final step
            return
        salt = pin.new_salt()
        link.pin_salt, link.pin_hash = salt, pin.hash_pin(new_pin, salt)
        link.status, link.failed_pin_attempts, link.locked_until = "active", 0, None
        link.activation_hash = link.activation_expires_at = None
        link.activation_attempts = 0
        audit(self.session, link, "activated", link.phone_e164)
        queue_notice(self.session, link, "activated")


# ------------------------------------------------------------------ USSD request
def handle_request(session: Session, *, session_id: str, phone: str, service_code: str, text: str,
                   now: datetime | None = None) -> str:
    """One aggregator request -> ``CON ...`` / ``END ...``. User errors are screens, not exceptions."""
    settings = get_settings()
    now = now or utcnow()
    if service_code != settings.service_code:
        return texts.render("END", texts.t("fr", "service_unknown"))
    link = session.get(PhoneLink, phone)
    if link is None or link.status == "disabled":
        return texts.render("END", texts.UNKNOWN_NUMBER)
    parts = text.split("*") if text else []
    sess = session.get(UssdSession, session_id)
    if sess is None:
        sess = UssdSession(session_id=session_id, phone_e164=phone, started_at=naive(now), offset=0,
                           flow="activation" if link.status == "pending" else "menu")
        session.add(sess)
    elif sess.phone_e164 != phone:
        return texts.render("END", texts.t(resolve_language(link), "invalid"))
    elif (now - aware(sess.started_at)).total_seconds() > settings.session_ttl_seconds:
        sess.started_at, sess.offset = naive(now), len(parts)  # expired: start again from the menu
    sess.last_seen_at = naive(now)
    sess.offset = min(sess.offset, len(parts))
    rel, lang = parts[sess.offset:], resolve_language(link)
    after: list = []
    try:
        if sess.flow == "activation":
            screen = menu.handle_activation(rel, sess.offset, _ActivationPorts(session, link, session_id, now, lang))
        elif link.status != "active":
            screen = menu.end(texts.UNKNOWN_NUMBER)
        else:
            ports = _MenuPorts(session, link, session_id, now, lang)
            screen = menu.handle(rel, sess.offset, ports)
            after = ports.after_commit
        session.commit()
    except IntegrityError:  # two identical retries raced on the same step: let the next retry answer
        session.rollback()
        drop_notices(session)
        log.warning("ussd concurrent retry session=%s", session_id[:8])
        screen = menu.end(texts.t(lang, "unavailable"))
    flush_notices(session)
    for transfer in after:
        hooks.emit_transfer(transfer)
    log.info("ussd session=%s phone=%s steps=%d -> %s", session_id[:8], mask_phone(phone), len(parts), screen.kind)
    return screen.render()


# ------------------------------------------------------------------ app side (authenticated user)
def link_of(session: Session, user_id: str) -> PhoneLink | None:
    return session.scalar(select(PhoneLink).where(
        PhoneLink.user_id == user_id, PhoneLink.status != "disabled").order_by(PhoneLink.created_at.desc()))


def start_enrollment(session: Session, user_id: str, phone: str, display_name: str,
                     now: datetime | None = None) -> tuple[PhoneLink, str]:
    """Create (or reset) the user's USSD link. Returns the link and the one-time activation code.

    Re-enrolling the same phone is the "forgot my PIN" path: the PIN is cleared until the user
    activates again from that phone.
    """
    settings, now = get_settings(), now or utcnow()
    current = link_of(session, user_id)
    if current is not None and current.phone_e164 != phone:
        raise EnrollmentError("already_linked", "Unlink your current USSD phone first")
    link = session.get(PhoneLink, phone)
    if link is not None and link.user_id != user_id and link.status != "disabled":
        raise EnrollmentError("phone_unavailable", "This phone number cannot be linked")
    account = get_ledger().account_for_user(user_id)
    if not account:
        raise EnrollmentError("no_wallet_account", "No wallet account found for this user")
    code = pin.new_activation_code()
    if link is None:
        link = PhoneLink(phone_e164=phone)
        session.add(link)
    link.user_id, link.account_ref, link.display_name = user_id, account, display_name
    link.status, link.pin_hash, link.pin_salt = "pending", None, None
    link.failed_pin_attempts, link.locked_until, link.transfers_blocked = 0, None, False
    link.activation_hash = pin.activation_hash(phone, code)
    link.activation_expires_at = naive(now + timedelta(minutes=settings.activation_minutes))
    link.activation_attempts, link.synthetic = 0, False
    audit(session, link, "enrollment_started", phone)
    session.commit()
    return link, code


def unlink(session: Session, user_id: str) -> bool:
    link = link_of(session, user_id)
    if link is None:
        return False
    link.status, link.pin_hash, link.pin_salt = "disabled", None, None
    link.activation_hash = link.activation_expires_at = None
    audit(session, link, "unlinked", link.phone_e164, via="app")
    session.commit()
    return True


def set_blocked_from_app(session: Session, user_id: str, blocked: bool) -> PhoneLink | None:
    link = link_of(session, user_id)
    if link is None:
        return None
    if link.transfers_blocked != blocked:
        link.transfers_blocked = blocked
        action = "transfers_blocked" if blocked else "transfers_unblocked"
        audit(session, link, action, link.phone_e164, via="app")
        queue_notice(session, link, action)
        session.commit()
        flush_notices(session)
    return link


def recent_audit(session: Session, user_id: str, limit: int = 10) -> list[AuditEvent]:
    return list(session.scalars(select(AuditEvent).where(AuditEvent.user_id == user_id)
                                .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(limit)))


def receipts_for(session: Session, user_id: str, limit: int, offset: int) -> tuple[list[Receipt], int]:
    cond = or_(Receipt.sender_user_id == user_id, Receipt.recipient_user_id == user_id)
    total = session.scalar(select(func.count()).select_from(Receipt).where(cond)) or 0
    rows = session.scalars(select(Receipt).where(cond).order_by(Receipt.created_at.desc(), Receipt.id.desc())
                           .limit(limit).offset(offset))
    return list(rows), int(total)
