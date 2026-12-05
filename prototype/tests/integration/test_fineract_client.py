"""B2 — the Fineract REST client (mifos_integration/client.py), tested against a local fake server."""
import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from mifos_integration.client import FineractClient, FineractError, FineractUnavailable

seen = {}


class FakeFineract(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        seen["path"], seen["headers"] = self.path, dict(self.headers)
        if self.path.startswith("/fineract-provider/api/v1/clients"):
            self._reply(200, {"totalFilteredRecords": 0, "pageItems": []})
        elif self.path == "/fineract-provider/actuator/health":
            self._reply(200, {"status": "UP"})
        else:
            self._reply(404, {"defaultUserMessage": "not found"})

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        seen["path"], seen["body"] = self.path, json.loads(self.rfile.read(length))
        self._reply(400, {"defaultUserMessage": "bad", "errors": [{"parameterName": "x"}]}) if seen["body"].get("bad") \
            else self._reply(200, {"resourceId": 7})


@pytest.fixture(scope="module")
def server():
    srv = HTTPServer(("127.0.0.1", 0), FakeFineract)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/fineract-provider/api/v1"
    srv.shutdown()


def client(base):
    return FineractClient(base, tenant="default", username="svc", password="secret", verify_tls=True)


def test_sends_tenant_header_and_basic_auth(server):
    assert client(server).get("/clients") == {"totalFilteredRecords": 0, "pageItems": []}
    headers = {k.lower(): v for k, v in seen["headers"].items()}
    assert headers["fineract-platform-tenantid"] == "default"
    assert headers["authorization"] == "Basic " + base64.b64encode(b"svc:secret").decode()


def test_query_params_are_encoded(server):
    client(server).get("/clients", params={"limit": 5, "displayName": "a b"})
    assert seen["path"] == "/fineract-provider/api/v1/clients?limit=5&displayName=a+b"


def test_post_sends_json_and_returns_json(server):
    assert client(server).post("/clients", {"firstname": "Baya"}) == {"resourceId": 7}
    assert seen["body"] == {"firstname": "Baya"}


def test_http_error_becomes_fineract_error_with_status(server):
    with pytest.raises(FineractError) as err:
        client(server).post("/clients", {"bad": True})
    assert err.value.status == 400
    assert "bad" in str(err.value)


def test_health_uses_the_actuator_endpoint(server):
    assert client(server).healthy() is True


def test_unreachable_server_is_unavailable():
    with pytest.raises(FineractUnavailable):
        FineractClient("http://127.0.0.1:9/fineract-provider/api/v1", "default", "u", "p", timeout=1).get("/clients")


def test_password_never_appears_in_repr():
    assert "secret" not in repr(FineractClient("https://x/fineract-provider/api/v1", "default", "svc", "secret"))
