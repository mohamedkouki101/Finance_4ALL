"""HTTP API of the USSD channel (dimension 1, Access). SIMULATED: no telecom operator.

- ``POST /api/v1/ussd``: aggregator callback (form fields ``sessionId, serviceCode, phoneNumber, text``),
  answers ``text/plain`` starting with ``CON`` or ``END``. HTTP 200 even for user errors.
- ``/api/v1/ussd/enrollments`` and ``/api/v1/ussd/me*``: the signed-in app user links a phone,
  sees the channel status and their USSD receipts, blocks transfers or unlinks.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from . import service, texts
from .auth import get_current_user_id, require_gateway_token
from .config import get_settings
from .db import get_session
from .schemas import AuditOut, BlockIn, EnrollmentIn, EnrollmentOut, LinkOut, ReceiptOut, ReceiptPage
from .util import amount_str, aware, mask_phone, normalize_phone, utcnow

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["ussd (simulated)"])

MAX_BODY = 2048
SESSION_ID = re.compile(r"^[A-Za-z0-9_\-:.]{1,128}$")
TEXT = re.compile(r"^[0-9*#.,]{0,300}$")  # keypad + decimal mark typed in the simulator


def _bad(message: str) -> HTTPException:
    return HTTPException(400, {"code": "malformed_request", "message": message})


def parse_form(raw: bytes) -> dict[str, str]:
    if len(raw) > MAX_BODY:
        raise HTTPException(413, {"code": "too_large", "message": "Request body too large"})
    try:
        fields = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
    except UnicodeDecodeError as exc:
        raise _bad("Body must be UTF-8 form data") from exc
    return {k: v[0] for k, v in fields.items()}


def _phone(raw: str) -> str | None:
    raw = raw.strip()
    if raw.isdigit() and len(raw) >= 10:  # an unencoded "+" arrives as a space: "+216..." -> " 216..."
        raw = "+" + raw
    return normalize_phone(raw)


@router.post("/ussd", response_class=PlainTextResponse, dependencies=[Depends(require_gateway_token)],
             summary="USSD aggregator callback (simulated)")
async def ussd_callback(request: Request, session: Session = Depends(get_session)) -> PlainTextResponse:
    form = parse_form(await request.body())
    session_id, phone_raw = form.get("sessionId", ""), form.get("phoneNumber", "")
    service_code, text = form.get("serviceCode", ""), form.get("text", "")
    if not SESSION_ID.match(session_id):
        raise _bad("sessionId is missing or invalid")
    phone = _phone(phone_raw)
    if phone is None:
        raise _bad("phoneNumber must be E.164")
    if not service_code:
        raise _bad("serviceCode is missing")
    if not TEXT.match(text):
        reply = texts.render("END", texts.t("fr", "invalid"))
    else:
        reply = service.handle_request(session, session_id=session_id, phone=phone,
                                       service_code=service_code, text=text)
    return PlainTextResponse(reply, media_type="text/plain; charset=utf-8")


# ------------------------------------------------------------------ app side
def _link_out(session: Session, link) -> LinkOut:
    s, now = get_settings(), utcnow()
    sent = service.sent_today(session, link.user_id, now)
    locked = aware(link.locked_until)
    return LinkOut(
        phone_masked=mask_phone(link.phone_e164), status=link.status, display_name=link.display_name,
        transfers_blocked=link.transfers_blocked, locked_until=locked if locked and locked > now else None,
        language=link.language, service_code=s.service_code, max_transfer=amount_str(s.max_transfer_millimes),
        daily_limit=amount_str(s.daily_limit_millimes), sent_today=amount_str(sent),
        daily_left=amount_str(max(s.daily_limit_millimes - sent, 0)),
        recent_activity=[AuditOut(action=a.action, at=aware(a.created_at), details=a.details or {})
                         for a in service.recent_audit(session, link.user_id)],
    )


def _not_linked() -> HTTPException:
    return HTTPException(404, {"code": "not_linked", "message": "No USSD phone linked to this account"})


@router.post("/ussd/enrollments", response_model=EnrollmentOut, status_code=201,
             summary="Link a phone to USSD: returns a one-time activation code (simulated channel)")
def enroll(body: EnrollmentIn, user_id: str = Depends(get_current_user_id),
           session: Session = Depends(get_session)) -> EnrollmentOut:
    try:
        link, code = service.start_enrollment(session, user_id, body.phone, body.display_name)
    except service.EnrollmentError as exc:
        raise HTTPException(409, {"code": exc.code, "message": exc.message}) from exc
    sc = get_settings().service_code
    return EnrollmentOut(
        phone_masked=mask_phone(link.phone_e164), status="pending", activation_code=code,
        expires_at=aware(link.activation_expires_at), service_code=sc,
        instructions={
            "fr": f"Depuis ce téléphone, composez {sc}, tapez ce code puis choisissez votre PIN. Ne le partagez jamais.",
            "ar": f"من هذا الهاتف اطلب {sc} واكتب هذا الرمز ثم اختر رمزك السري. لا تشاركه أبدا.",
        },
    )


@router.get("/ussd/me", response_model=LinkOut, summary="My USSD channel: status, limits, recent security events")
def me(user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)) -> LinkOut:
    link = service.link_of(session, user_id)
    if link is None:
        raise _not_linked()
    return _link_out(session, link)


@router.put("/ussd/me/transfers-block", response_model=LinkOut, summary="Block or unblock my USSD transfers")
def block(body: BlockIn, user_id: str = Depends(get_current_user_id),
          session: Session = Depends(get_session)) -> LinkOut:
    link = service.set_blocked_from_app(session, user_id, body.blocked)
    if link is None:
        raise _not_linked()
    return _link_out(session, link)


@router.delete("/ussd/me", status_code=204, summary="Unlink my phone from USSD")
def delete_link(user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)) -> Response:
    if not service.unlink(session, user_id):
        raise _not_linked()
    return Response(status_code=204)


@router.get("/ussd/receipts", response_model=ReceiptPage, summary="My USSD transfer receipts (sent and received)")
def receipts(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
             user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)) -> ReceiptPage:
    rows, total = service.receipts_for(session, user_id, limit, offset)
    items = []
    for r in rows:
        sent = r.sender_user_id == user_id
        items.append(ReceiptOut(
            reference=r.reference, direction="sent" if sent else "received",
            counterparty_label=r.recipient_label if sent else r.sender_label, amount=amount_str(r.amount_millimes),
            created_at=aware(r.created_at), ledger_txn_id=r.ledger_txn_id, ledger_kind=r.ledger_kind,
            rule_version=r.rule_version, simulated=r.simulated))
    return ReceiptPage(items=items, total=total, limit=limit, offset=offset)
