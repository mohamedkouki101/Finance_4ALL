"""Delivery channels.

* ``in_app``: functional. The stored notification *is* the delivery.
* ``push_simulated`` / ``sms_simulated``: SIMULATED. Nothing is sent to a
  telecom or push provider; we only record that a delivery would happen and
  the exact text it would show (``Delivery.rendered_text``, lock-screen safe).

Logs carry ids only (no amounts, no message text, no phone numbers).
"""
from __future__ import annotations

import logging
from collections.abc import Callable

from .models import Delivery, Notification

log = logging.getLogger("finforall.notifications.channels")

ChannelFn = Callable[[Notification, Delivery], None]


def _push_simulated(notification: Notification, delivery: Delivery) -> None:
    log.info("[SIMULATED PUSH] notification=%s type=%s", notification.id, notification.type)


def _sms_simulated(notification: Notification, delivery: Delivery) -> None:
    log.info("[SIMULATED SMS] notification=%s chars=%d", notification.id, len(delivery.rendered_text or ""))


CHANNELS: dict[str, ChannelFn] = {
    "push_simulated": _push_simulated,
    "sms_simulated": _sms_simulated,
}
