"""Multi-key Groq pool: rotation, 429 cool-down, auth failures, .env loading. No network, no real keys."""
import pytest
from langchain_core.messages import AIMessage


class FakeHTTPError(Exception):
    def __init__(self, status_code, retry_after=None):
        super().__init__(f"status {status_code}")
        self.status_code = status_code
        self.response = type("R", (), {"headers": {"retry-after": retry_after} if retry_after else {}})()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make(keys, behaviour, clock=None):
    """behaviour: key -> Exception to raise, or None to answer with the key name."""
    from autonomy.agent.keys import KeyPool, RotatingChatModel

    used = []

    class Model:
        def __init__(self, key):
            self.key = key

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            used.append(self.key)
            err = behaviour.get(self.key)
            if err is not None:
                raise err
            return AIMessage(content=f"from {self.key}")

    pool = KeyPool(keys, clock=clock or Clock())
    return RotatingChatModel(pool, Model), pool, used


def test_requests_rotate_across_keys():
    model, _, used = make(["k1", "k2", "k3"], {})
    bound = model.bind_tools([])
    for _ in range(3):
        bound.invoke([])
    assert used == ["k1", "k2", "k3"]


def test_rate_limited_key_fails_over_and_cools_down():
    clock = Clock()
    model, pool, used = make(["k1", "k2"], {"k1": FakeHTTPError(429, retry_after="30")}, clock)
    bound = model.bind_tools([])
    assert bound.invoke([]).content == "from k2"
    assert pool.available() == [1]
    used.clear()
    bound.invoke([])
    assert used == ["k2"]  # k1 still resting
    clock.t += 31
    assert pool.available() == [0, 1]


def test_auth_failure_disables_key_for_good():
    clock = Clock()
    model, pool, _ = make(["bad", "good"], {"bad": FakeHTTPError(401)}, clock)
    assert model.bind_tools([]).invoke([]).content == "from good"
    clock.t += 10_000
    assert pool.available() == [1]


def test_all_keys_exhausted_raises():
    from autonomy.agent.keys import AllKeysUnavailable

    model, _, _ = make(["k1", "k2"], {"k1": FakeHTTPError(429), "k2": FakeHTTPError(429)})
    with pytest.raises(AllKeysUnavailable):
        model.bind_tools([]).invoke([])


def test_other_errors_are_not_retried_on_every_key():
    model, _, used = make(["k1", "k2"], {"k1": TimeoutError("slow")})
    with pytest.raises(TimeoutError):
        model.bind_tools([]).invoke([])
    assert used == ["k1"]


def test_errors_never_contain_the_key():
    from autonomy.agent.keys import AllKeysUnavailable

    model, _, _ = make(["gsk_secret_1"], {"gsk_secret_1": FakeHTTPError(429)})
    with pytest.raises(AllKeysUnavailable) as exc:
        model.bind_tools([]).invoke([])
    assert "gsk_secret_1" not in str(exc.value) and "gsk_secret_1" not in repr(exc.value)


def test_settings_parse_key_list(monkeypatch):
    from autonomy.config import get_settings

    monkeypatch.setenv("GROQ_API_KEYS", "k1, k2\nk3;k1")
    monkeypatch.setenv("GROQ_API_KEY", "k0")
    get_settings.cache_clear()
    try:
        assert get_settings().groq_api_keys == ("k0", "k1", "k2", "k3")
    finally:
        get_settings.cache_clear()


def test_env_file_loader_does_not_override(tmp_path, monkeypatch):
    from autonomy.config import load_env_file

    env = tmp_path / ".env"
    env.write_text('# comment\nAUT_TEST_A="one"\nAUT_TEST_B=two\n\nexport AUT_TEST_C=three\n', encoding="utf-8")
    monkeypatch.setenv("AUT_TEST_B", "already")
    monkeypatch.delenv("AUT_TEST_A", raising=False)
    monkeypatch.delenv("AUT_TEST_C", raising=False)
    assert load_env_file(env) == 2
    import os

    assert (os.environ["AUT_TEST_A"], os.environ["AUT_TEST_B"], os.environ["AUT_TEST_C"]) == ("one", "already", "three")


def test_env_file_missing_is_fine(tmp_path):
    from autonomy.config import load_env_file

    assert load_env_file(tmp_path / "nope.env") == 0


def test_status_counts_keys_never_shows_them(client, baya_headers, monkeypatch):
    from autonomy.config import get_settings

    monkeypatch.setenv("GROQ_API_KEYS", "gsk_a,gsk_b")
    get_settings.cache_clear()
    try:
        body = client.get("/api/v1/autonomy/mentor/status", headers=baya_headers).json()
    finally:
        get_settings.cache_clear()
    assert body["llm_configured"] is True and body["keys_configured"] == 2
    assert "gsk_" not in str(body)
