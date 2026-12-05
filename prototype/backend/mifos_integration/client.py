"""The ONLY code in FINFORALL that talks to Apache Fineract (CLAUDE.md §2). REST only, never its database.

Verified against the apache/fineract README: base path /fineract-provider/api/v1, HTTP Basic auth,
tenant header `Fineract-Platform-TenantId`, health at /fineract-provider/actuator/health,
HTTPS with a self-signed certificate by default.

Holds the service-account credentials: never log them, never pass them to the app or the LLM.
Standard library only (no extra dependency).
"""
from __future__ import annotations

import base64
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class FineractUnavailable(Exception):
    """Fineract could not be reached (down, timeout, TLS problem)."""


class FineractError(Exception):
    def __init__(self, status: int, body: Any):
        self.status, self.body = status, body
        message = body.get("defaultUserMessage") if isinstance(body, dict) else body
        super().__init__(f"Fineract HTTP {status}: {message}")


class FineractClient:
    def __init__(self, base_url: str, tenant: str, username: str, password: str,
                 verify_tls: bool = True, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.tenant = tenant
        self._auth = "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()
        self._ssl = ssl.create_default_context()
        if not verify_tls:  # local self-signed certificate only
            self._ssl.check_hostname = False
            self._ssl.verify_mode = ssl.CERT_NONE
        self.timeout = timeout

    def __repr__(self) -> str:
        return f"FineractClient(base_url={self.base_url!r}, tenant={self.tenant!r})"

    @classmethod
    def from_env(cls) -> "FineractClient":
        return cls(
            base_url=os.environ.get("FINERACT_BASE_URL", "https://localhost:8443/fineract-provider/api/v1"),
            tenant=os.environ.get("FINERACT_TENANT", "default"),
            username=os.environ["FINERACT_USERNAME"],
            password=os.environ["FINERACT_PASSWORD"],
            verify_tls=os.environ.get("FINERACT_VERIFY_TLS", "true").lower() != "false",
        )

    def get(self, path: str, params: dict | None = None) -> Any:
        return self._request("GET", path, params=params)

    def post(self, path: str, body: dict, params: dict | None = None) -> Any:
        return self._request("POST", path, body=body, params=params)

    def put(self, path: str, body: dict, params: dict | None = None) -> Any:
        return self._request("PUT", path, body=body, params=params)

    def healthy(self) -> bool:
        root = self.base_url.rsplit("/api/v1", 1)[0]
        try:
            return self._send("GET", f"{root}/actuator/health").get("status") == "UP"
        except (FineractUnavailable, FineractError):
            return False

    def _request(self, method: str, path: str, body: dict | None = None, params: dict | None = None) -> Any:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return self._send(method, url, body)

    def _send(self, method: str, url: str, body: dict | None = None) -> Any:
        headers = {"Authorization": self._auth, "Fineract-Platform-TenantId": self.tenant, "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout, context=self._ssl) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = raw.decode(errors="replace")
            raise FineractError(exc.code, parsed) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError) as exc:
            raise FineractUnavailable(str(getattr(exc, "reason", exc))) from None
        return json.loads(raw) if raw else {}
