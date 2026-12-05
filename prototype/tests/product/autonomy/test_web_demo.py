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


MODULES = ("core", "main", "journey", "learn", "lab", "money", "goals", "profile", "mentor", "season")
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


SEASON_KEYS = ("seasonsTitle", "seasonsLead", "monthCard", "setAsideLabel", "playMonth", "predictTitle", "skip",
               "shortBy", "whyMatters", "debriefTitle2", "replayFrom", "replayTitle", "discussMentor", "growthTitle",
               "thenNow", "patternsGone", "selfCheckTitle", "selfCheckScale", "ruleTry", "nextMonth")


def test_demo_serves_season_ui():
    with demo_client() as c:
        r = c.get("/autonomy-demo/js/season.js")
        assert r.status_code == 200
        assert r.headers["content-type"].split(";")[0] in ("application/javascript", "text/javascript")
    js = (web_dir() / "js" / "season.js").read_text(encoding="utf-8")
    for path in ("/seasons", "/season-runs/", "/predictions", "/hint", "/lab/season-replay"):
        assert path in js, path
    assert "season_run_id" in (web_dir() / "js" / "mentor.js").read_text(encoding="utf-8")
    profile = (web_dir() / "js" / "profile.js").read_text(encoding="utf-8")
    assert "growth_story" in profile and "/self-checks" in profile
    learn = (web_dir() / "js" / "learn.js").read_text(encoding="utf-8")
    assert "lesson.story" in learn and "lesson.rule" in learn


def test_ui_strings_fr_ar_for_season_keys():
    import re

    core = (web_dir() / "js" / "core.js").read_text(encoding="utf-8")
    for key in SEASON_KEYS:
        assert len(re.findall(rf"\b{key}:", core)) >= 2, key  # fr and ar (tn inherits ar)


def test_season_module_never_computes_money():
    js = (web_dir() / "js" / "season.js").read_text(encoding="utf-8")
    assert "* 1000" not in js and "/ 1000" not in js  # amounts come from the API and money()
