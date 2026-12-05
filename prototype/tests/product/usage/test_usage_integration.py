"""Post-merge check with dimension 4. Skipped while the `notifications` package isn't merged."""
from __future__ import annotations

import pytest


def test_protected_purchase_notifies_through_dimension4(client, u, order, act, tmp_path):
    pytest.importorskip("notifications.models")  # the folder exists empty on main (namespace pkg)
    from sqlalchemy import select

    import escrow
    import rewards
    from notifications import config as ntf_config
    from notifications import db as ntf_db
    from notifications.models import Notification

    ntf_config.get_settings.cache_clear()
    ntf_db.configure(f"sqlite:///{tmp_path / 'ntf.db'}")
    ntf_db.init_db()
    assert escrow.hooks.wire_notifications() and rewards.hooks.wire_notifications()
    escrow.hooks.subscribe(rewards.on_escrow_change)

    o = order()
    act(o["id"], "baya", "fund", confirm_amount=o["amount"], confirm_reference=o["reference"])
    act(o["id"], "amine", "mark_delivered")
    act(o["id"], "baya", "confirm_receipt")

    with ntf_db.session_scope() as s:
        got = {(n.user_id, n.type) for n in s.scalars(select(Notification)).all()}
    assert {("amine", "escrow_update"), ("baya", "escrow_update"), ("baya", "reward_earned"),
            ("amine", "reward_earned")} <= got
    ntf_db.get_engine().dispose()
    ntf_config.get_settings.cache_clear()
