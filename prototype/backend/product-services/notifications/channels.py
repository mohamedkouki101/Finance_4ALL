"""Delivery channels.

* ``in_app``: functional. The stored notification *is* the delivery.
* ``push_simulated`` / ``sms_simulated``: SIMULATED. Nothing is sent to a
  telecom or push provider; we only record that a delivery would happen.

Logs carry ids only (no amounts, no message text, no phone numbers).
"""
from __future__ import annotations

import logging
from collections.abc import Callable

from .models import Notification
from .templates import sms_text

log = logging.getLogger("finforall.notifications.channels")

ChannelFn = Callable[[Notification], None]


def _push_simulated(notification: Notification) -> None:
    log.info("[SIMULATED PUSH] notification=%s type=%s", notification.id, notification.type)


def _sms_simulated(notification: Notification) -> None:
    text = sms_text(notification.title, notification.body)
    log.info("[SIMULATED SMS] notification=%s chars=%d", notification.id, len(text))


CHANNELS: dict[str, ChannelFn] = {
    "push_simulated": _push_simulated,
    "sms_simulated": _sms_simulated,
}
