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


def test_language_sync_and_security_notice_through_dimension4(phone, numbers, tmp_path):
    """Needs dimension 4 v4.2 (set_user_language + account_security). Skipped with an older version."""
    pytest.importorskip("notifications.models")
    import notifications

    if not hasattr(notifications, "set_user_language"):
        pytest.skip("dimension 4 older than v4.2 on this branch")
    from sqlalchemy import select

    import ussd
    from notifications import config as ntf_config
    from notifications import db as ntf_db
    from notifications import get_user_language
    from notifications.models import Notification

    ntf_config.get_settings.cache_clear()
    ntf_db.configure(f"sqlite:///{tmp_path / 'ntf2.db'}")
    ntf_db.init_db()
    try:
        assert ussd.hooks.wire_notifications()
        p = phone(numbers.baya)
        p.dial()
        p.press("0", "2")
        assert get_user_language("baya") == "ar"
        assert phone(numbers.baya).dial().startswith("CON (محاكاة)")
        q = phone(numbers.baya)
        q.dial()
        q.press("1", "0000", "1111", "2222")
        with ntf_db.session_scope() as s:
            rows = s.scalars(select(Notification).where(Notification.type == "account_security")).all()
            assert [(n.user_id, n.title) for n in rows] == [("baya", "تم قفل الرمز السري لـ USSD")]
    finally:
        ussd.hooks.reset()
        ntf_db.get_engine().dispose()
        ntf_config.get_settings.cache_clear()
