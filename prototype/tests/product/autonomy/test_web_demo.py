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
        assert c.get("/autonomy-demo/js/main.js").status_code == 200
        assert c.get("/autonomy-demo/styles.css").status_code == 200


def test_root_redirects_to_demo():
    with demo_client() as c:
        r = c.get("/", follow_redirects=False)
        assert r.status_code in (302, 307) and r.headers["location"] == "/autonomy-demo/"


MODULES = ("core", "main", "journey", "learn", "lab", "money", "goals", "profile", "mentor")
TABS = ("journey", "learn", "lab", "money", "goals", "profile")


def web_dir():
    from pathlib import Path

    import autonomy

    return Path(autonomy.__file__).parent / "web"


def test_demo_page_has_all_tabs():
    with demo_client() as c:
        html = c.get("/autonomy-demo/").text
    for tab in TABS:
        assert f'data-tab="{tab}"' in html, tab
    assert 'value="demo-nour"' in html
    assert 'type="module"' in html and 'id="mentor-nudges"' in html


def test_js_modules_served():
    with demo_client() as c:
        for name in MODULES:
            r = c.get(f"/autonomy-demo/js/{name}.js")
            assert r.status_code == 200, name
            assert r.headers["content-type"].split(";")[0] in ("application/javascript", "text/javascript"), name


def test_old_single_script_removed():
    assert not (web_dir() / "app.js").exists()


def test_no_inline_random_idempotency_keys():
    """I1: a double-click must resend the same key, so the server replays instead of recording twice."""
    for name in MODULES:
        js = (web_dir() / "js" / f"{name}.js").read_text(encoding="utf-8")
        assert "crypto.randomUUID()" not in js or name == "core", name
        assert '"Idempotency-Key": crypto.randomUUID()' not in js, name


def test_every_tab_has_a_view():
    main = (web_dir() / "js" / "main.js").read_text(encoding="utf-8")
    for tab in TABS:
        assert f'registerView("{tab}"' in main, tab
