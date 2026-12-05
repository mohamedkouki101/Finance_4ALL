"""USSD menu as a pure state machine: no I/O here, everything goes through ``Ports``.

The aggregator sends the whole path typed so far in ``text`` (``2*50111222*50*1*4321``), so each
request replays the path from the start. Side effects stay safe on replay because the ports are
idempotent per input position: a PIN entry is judged once per (session, position) and a transfer
runs once per idempotency key.

Flows (at most 5 inputs each, plus PIN retries):
  1 Balance            PIN
  2 Send               recipient -> amount -> confirm -> PIN -> receipt
  3 Recent activity    PIN
  4 Today              PIN
  5 Security           1 block (no PIN, protective) / unblock (PIN) · 2 change PIN (old, new, confirm)
  6 Help               no PIN
  0 Language           1 fr / 2 ar
``00`` anywhere goes back to the main menu.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from . import texts
from .ledger import LedgerEntry
from .pin import is_pin_shape, is_weak_pin
from .util import TUNIS, display, local_to_e164, mask_phone, parse_amount

BACK = "00"
RECENT_COUNT = 3


@dataclass(frozen=True)
class Screen:
    kind: str  # CON | END
    body: str

    def render(self) -> str:
        return texts.render(self.kind, self.body)


@dataclass(frozen=True)
class Recipient:
    phone_e164: str
    name: str
    is_self: bool

    @property
    def short_name(self) -> str:
        """At most 12 characters on screen, so the Arabic screens stay within 80."""
        return self.name if len(self.name) <= 12 else self.name[:11] + "."


@dataclass(frozen=True)
class TransferOutcome:
    status: str  # sent | insufficient | over_daily | unavailable | blocked
    reference: str | None = None
    balance_millimes: int | None = None
    daily_left_millimes: int | None = None


class Ports(Protocol):
    lang: str
    brand: str
    service_code: str
    max_transfer_millimes: int
    max_pin_attempts: int
    transfers_blocked: bool

    def lock_minutes_left(self) -> int: ...
    def check_pin(self, position: int, pin: str) -> tuple[str, int]: ...  # (ok|wrong|locked, attempts left)
    def balance(self) -> int: ...
    def recent(self, n: int) -> list[LedgerEntry]: ...
    def today_totals(self) -> tuple[int, int, int]: ...  # (in, out, count), Tunis day
    def daily_summary(self) -> str | None: ...
    def find_recipient(self, phone_e164: str) -> Recipient | None: ...
    def daily_left(self) -> int: ...
    def transfer(self, recipient: Recipient, amount_millimes: int, position: int) -> TransferOutcome: ...
    def set_language(self, lang: str) -> None: ...
    def set_transfers_blocked(self, blocked: bool) -> None: ...
    def change_pin(self, new_pin: str) -> None: ...


class ActivationPorts(Protocol):
    lang: str
    brand: str
    service_code: str

    def check_activation(self, position: int, code: str) -> tuple[str, int]: ...  # ok|wrong|expired|failed
    def activate(self, pin: str) -> None: ...


class _Inputs:
    """Inputs after the session offset and after the last ``00`` (back to menu)."""

    def __init__(self, parts: list[str], base: int) -> None:
        if BACK in parts:
            cut = len(parts) - 1 - parts[::-1].index(BACK)
            base += cut + 1
            parts = parts[cut + 1:]
        self.parts, self.base, self.i = parts, base, 0

    def next(self) -> str | None:
        if self.i >= len(self.parts):
            return None
        self.i += 1
        return self.parts[self.i - 1].strip()

    @property
    def position(self) -> int:
        """Absolute position (in the full ``text``) of the input just read."""
        return self.base + self.i - 1


def con(body: str) -> Screen:
    return Screen("CON", body)


def end(body: str) -> Screen:
    return Screen("END", body)


def _pin_gate(inp: _Inputs, p: Ports) -> Screen | None:
    """Ask for the PIN until it is right. Returns None when verified, else the screen to show."""
    minutes = p.lock_minutes_left()
    if minutes:
        return end(texts.t(p.lang, "locked", minutes=minutes))
    left = None
    while True:
        pin = inp.next()
        if pin is None:
            return con(texts.t(p.lang, "pin") if left is None else texts.t(p.lang, "pin_wrong", left=left))
        verdict, left = p.check_pin(inp.position, pin)
        if verdict == "ok":
            return None
        if verdict == "locked":
            return end(texts.t(p.lang, "pin_locked_now", max=p.max_pin_attempts, minutes=max(p.lock_minutes_left(), 1)))


def _new_pin(inp: _Inputs, lang: str, first_key: str) -> tuple[Screen | None, str | None]:
    """Choose + confirm a new PIN. Returns (screen, None) while asking, or (None, pin) when done."""
    asked = first_key
    while True:
        pin = inp.next()
        if pin is None:
            return con(texts.t(lang, asked)), None
        if is_pin_shape(pin) and not is_weak_pin(pin):
            break
        asked = "weak_pin"
    confirm = inp.next()
    if confirm is None:
        return con(texts.t(lang, "confirm_pin")), None
    if confirm != pin:
        return end(texts.t(lang, "pin_mismatch")), None
    return None, pin


def handle(parts: list[str], base: int, p: Ports) -> Screen:
    inp = _Inputs(parts, base)
    lang = p.lang
    choice = inp.next()
    if choice is None:
        return con(texts.t(lang, "menu", brand=p.brand))

    if choice == "1":
        return _pin_gate(inp, p) or end(texts.t(lang, "balance", amount=display(p.balance())))

    if choice == "2":
        return _send(inp, p)

    if choice == "3":
        return _pin_gate(inp, p) or end(_recent(p))

    if choice == "4":
        gate = _pin_gate(inp, p)
        if gate:
            return gate
        provided = p.daily_summary()
        if provided:
            return end(provided)
        inc, out, n = p.today_totals()
        return end(texts.t(lang, "summary", inc=display(inc), out=display(out), n=n))

    if choice == "5":
        return _security(inp, p)

    if choice == "6":
        return end(texts.t(lang, "help"))

    if choice == "0":
        pick = inp.next()
        if pick is None:
            return con(texts.t(lang, "lang_menu"))
        chosen = {"1": "fr", "2": "ar"}.get(pick)
        if chosen is None:
            return end(texts.t(lang, "invalid"))
        p.set_language(chosen)
        return end(texts.t(chosen, "lang_saved"))

    return end(texts.t(lang, "invalid"))


def _send(inp: _Inputs, p: Ports) -> Screen:
    lang = p.lang
    if p.transfers_blocked:
        return end(texts.t(lang, "blocked"))
    raw_to = inp.next()
    if raw_to is None:
        return con(texts.t(lang, "ask_recipient"))
    phone = local_to_e164(raw_to)
    recipient = p.find_recipient(phone) if phone else None
    if recipient is None:
        return end(texts.t(lang, "bad_recipient"))
    if recipient.is_self:
        return end(texts.t(lang, "self_recipient"))
    raw_amount = inp.next()
    if raw_amount is None:
        return con(texts.t(lang, "ask_amount", max=display(p.max_transfer_millimes)))
    amount = parse_amount(raw_amount)
    if amount is None:
        return end(texts.t(lang, "bad_amount"))
    if amount > p.max_transfer_millimes:
        return end(texts.t(lang, "over_limit", max=display(p.max_transfer_millimes)))
    left = p.daily_left()
    if amount > left:
        return end(texts.t(lang, "over_daily", left=display(left)))
    confirm = inp.next()
    if confirm is None:
        return con(texts.t(lang, "confirm", amount=display(amount), name=recipient.short_name,
                           phone=mask_phone(recipient.phone_e164)[5:]))
    if confirm != "1":
        return end(texts.t(lang, "cancelled"))
    gate = _pin_gate(inp, p)
    if gate:
        return gate
    out = p.transfer(recipient, amount, inp.position)
    if out.status == "sent":
        return end(texts.t(lang, "sent", amount=display(amount), name=recipient.short_name, ref=out.reference,
                           balance=display(out.balance_millimes or 0)))
    if out.status == "over_daily":
        return end(texts.t(lang, "over_daily", left=display(out.daily_left_millimes or 0)))
    if out.status == "blocked":
        return end(texts.t(lang, "blocked"))
    return end(texts.t(lang, "insufficient" if out.status == "insufficient" else "unavailable"))


def _recent(p: Ports) -> str:
    entries = p.recent(RECENT_COUNT)
    if not entries:
        return texts.t(p.lang, "recent_empty")
    lines = [texts.t(p.lang, "recent_header")]
    for e in entries:
        sign = "+" if e.kind in texts.CREDIT_KINDS else "-"
        label = texts.KINDS[p.lang if p.lang in texts.KINDS else "fr"].get(e.kind, e.kind)
        lines.append(f"{sign}{display(e.amount_millimes)[:-3]} {label} {_day(e.occurred_at)}")
    return "\n".join(lines)


def _day(dt: datetime) -> str:
    return dt.astimezone(TUNIS).strftime("%d/%m")


def _security(inp: _Inputs, p: Ports) -> Screen:
    lang = p.lang
    pick = inp.next()
    if pick is None:
        toggle = texts.t(lang, "toggle_unblock" if p.transfers_blocked else "toggle_block")
        return con(texts.t(lang, "security", toggle=toggle))
    if pick == "1" and not p.transfers_blocked:
        p.set_transfers_blocked(True)  # protective: no PIN needed to stop transfers
        return end(texts.t(lang, "blocked_done"))
    if pick == "1":
        gate = _pin_gate(inp, p)
        if gate:
            return gate
        p.set_transfers_blocked(False)
        return end(texts.t(lang, "unblocked_done"))
    if pick == "2":
        gate = _pin_gate(inp, p)
        if gate:
            return gate
        screen, new_pin = _new_pin(inp, lang, "new_pin")
        if screen:
            return screen
        p.change_pin(new_pin)
        return end(texts.t(lang, "pin_changed"))
    return end(texts.t(lang, "invalid"))


def handle_activation(parts: list[str], base: int, p: ActivationPorts) -> Screen:
    """Pending enrollment: code shown once in the app -> choose PIN -> confirm. The network-provided
    phone number proves the user holds this phone."""
    inp = _Inputs(parts, base)
    lang = p.lang
    left = None
    while True:
        code = inp.next()
        if code is None:
            return con(texts.t(lang, "activation", brand=p.brand) if left is None
                       else texts.t(lang, "activation_wrong", left=left))
        verdict, left = p.check_activation(inp.position, code)
        if verdict == "ok":
            break
        if verdict == "expired":
            return end(texts.t(lang, "activation_expired"))
        if verdict == "failed":
            return end(texts.t(lang, "activation_failed"))
    screen, pin = _new_pin(inp, lang, "choose_pin")
    if screen:
        return screen
    p.activate(pin)
    return end(texts.t(lang, "activated", code=p.service_code))
