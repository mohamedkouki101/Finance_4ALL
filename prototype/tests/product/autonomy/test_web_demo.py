import os

from fastapi.testclient import TestClient


def demo_client():
    from autonomy.dev_app import app

    return TestClient(app)


def test_dev_app_does_not_load_dotenv_in_tests():
    import autonomy.dev_app  # noqa: F401

    assert "GROQ_API_KEYS" not in os.environ and "GROQ_API_KEY" not in os.environ


def test_health():
    with demo_client() as c:
        assert c.get("/health").json() == {"status": "ok", "module": "autonomy"}


def test_demo_page_served():
    with demo_client() as c:
        r = c.get("/autonomy-demo/")
        assert r.status_code == 200 and 'id="app"' in r.text
        assert c.get("/autonomy-demo/app.js").status_code == 200
        assert c.get("/autonomy-demo/styles.css").status_code == 200


def test_root_redirects_to_demo():
    with demo_client() as c:
        r = c.get("/", follow_redirects=False)
        assert r.status_code in (302, 307) and r.headers["location"] == "/autonomy-demo/"


def test_demo_submits_reuse_one_idempotency_key_per_form():
    """I1: a double-click must resend the same key, so the server replays instead of recording twice."""
    from pathlib import Path

    import autonomy

    js = (Path(autonomy.__file__).parent / "web" / "app.js").read_text(encoding="utf-8")
    assert '"Idempotency-Key": crypto.randomUUID()' not in js
