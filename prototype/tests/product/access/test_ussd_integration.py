"""A USSD transfer goes through dimension 4: receipt alerts for both people, once, even on retry."""
from __future__ import annotations

import pytest


def test_ussd_transfer_alerts_both_people_through_dimension4(phone, numbers, tmp_path):
    pytest.importorskip("notifications.models")
    from sqlalchemy import select

    import ussd
    from notifications import config as ntf_config
    from notifications import db as ntf_db
    from notifications.models import Notification

    ntf_config.get_settings.cache_clear()
    ntf_db.configure(f"sqlite:///{tmp_path / 'ntf.db'}")
    ntf_db.init_db()
    try:
        assert ussd.hooks.wire_notifications()
        p = phone(numbers.baya)
        p.dial()
        p.press("2", "50111222", "42", "1", numbers.pin)
        p.post("2*50111222*42*1*" + numbers.pin)  # aggregator retry: no second alert
        with ntf_db.session_scope() as s:
            rows = s.scalars(select(Notification)).all()
            users = sorted(n.user_id for n in rows)
        assert users == ["baya", "sami"]
    finally:
        ussd.hooks.reset()
        ntf_db.get_engine().dispose()
        ntf_config.get_settings.cache_clear()
