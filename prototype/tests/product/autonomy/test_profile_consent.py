from autonomy.models import DIMENSIONS


def test_me_creates_profile_with_defaults(client, baya_headers):
    body = client.get("/api/v1/autonomy/me", headers=baya_headers).json()
    assert body["user_id"] == "baya"
    assert body["language"] == "fr"
    assert body["stages"] == {d: "none" for d in DIMENSIONS}


def test_patch_language_ar(client, baya_headers):
    r = client.patch("/api/v1/autonomy/me", json={"language": "ar"}, headers=baya_headers)
    assert r.status_code == 200 and r.json()["language"] == "ar"
    assert client.get("/api/v1/autonomy/me", headers=baya_headers).json()["language"] == "ar"


def test_patch_language_tn_allowed(client, baya_headers):
    client.patch("/api/v1/autonomy/me", json={"language": "tn"}, headers=baya_headers)
    body = client.get("/api/v1/autonomy/me", headers=baya_headers).json()
    assert body["language"] == "tn" and body["language_experimental"] is True


def test_patch_language_invalid_is_422(client, baya_headers):
    assert client.patch("/api/v1/autonomy/me", json={"language": "en"}, headers=baya_headers).status_code == 422


def test_grant_and_withdraw_consent(client, baya_headers, session):
    from autonomy.consent import has_consent

    scope = "aut.personalize.savings_goals"
    assert client.post("/api/v1/autonomy/consents", json={"scope": scope}, headers=baya_headers).status_code == 201
    assert has_consent(session, "baya", scope)
    assert client.delete(f"/api/v1/autonomy/consents/{scope}", headers=baya_headers).status_code == 204
    session.expire_all()
    assert not has_consent(session, "baya", scope)
    rows = client.get("/api/v1/autonomy/consents", headers=baya_headers).json()
    row = next(r for r in rows if r["scope"] == scope)
    assert row["granted"] is False and row["withdrawn_at"]


def test_consent_is_per_user(client, baya_headers, amine_headers):
    client.post("/api/v1/autonomy/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=baya_headers)
    assert client.get("/api/v1/autonomy/consents", headers=amine_headers).json() == []


def test_unknown_scope_is_422(client, baya_headers):
    assert client.post("/api/v1/autonomy/consents", json={"scope": "all.my.data"}, headers=baya_headers).status_code == 422
