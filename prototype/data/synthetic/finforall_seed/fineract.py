"""Minimal Fineract REST client for the seed loader (stdlib only).

Developer tooling: it runs on the developer's PC with admin credentials from
prototype/.env. It is never shipped to the app, the backend's request path or an LLM.
Credentials are never logged.
"""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request

DATE_FMT = "yyyy-MM-dd"
LOCALE = "en"


class FineractError(RuntimeError):
    def __init__(self, method: str, path: str, status: int, body: str):
        self.status = status
        self.body = body
        super().__init__(f"{method} {path} -> HTTP {status}: {body[:600]}")


class Fineract:
    def __init__(self, base_url: str, tenant: str, username: str, password: str, timeout: int = 60):
        self.base = base_url.rstrip("/") + "/"
        self.tenant = tenant
        self.timeout = timeout
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        self._auth = f"Basic {token}"

    def call(self, method: str, path: str, body: dict | None = None, auth: str | None = None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path.lstrip("/"), data=data, method=method)
        req.add_header("Fineract-Platform-TenantId", self.tenant)
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        if auth != "":                     # auth="" -> anonymous (e.g. self-registration)
            req.add_header("Authorization", auth or self._auth)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read().decode()
        except urllib.error.HTTPError as e:
            raise FineractError(method, path, e.code, e.read().decode(errors="replace")) from None
        return json.loads(raw) if raw else None

    def get(self, path):
        return self.call("GET", path)

    def post(self, path, body=None):
        return self.call("POST", path, body if body is not None else {})

    def put(self, path, body):
        return self.call("PUT", path, body)

    @staticmethod
    def basic(username: str, password: str) -> str:
        return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()
