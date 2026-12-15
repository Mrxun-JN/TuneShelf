"""Adapted from seasonyuu/FnMusic, scripts/verify_api.py (Apache-2.0).
https://github.com/seasonyuu/FnMusic/blob/main/scripts/verify_api.py
Original SHA256 3c5126916872727995334feff640e9ab265a853bfdd556989dc7a567cfd66839
Only client transport and response types retained. No probes or CLI.
See LICENSE-FnMusic.txt.
"""
from __future__ import annotations

import argparse
import hashlib
import http.cookiejar
import json
import os
import random
import socket
import ssl
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPCookieProcessor, HTTPSHandler, Request, build_opener


AUTHX_API_KEY = "6D5602D4-A342-4799-A0F0-BB795E7167D0"
MAX_BODY_BYTES = 2 * 1024 * 1024
AUTHX_PREFIX = "NDzZTVxnRKP8Z0jXg1VAMonaG8akvh"
@dataclass
class Config:
    base_url: str
    username: str | None
    password: str | None
    cookie: str | None
    timeout: float
    verify_tls: bool
    search_query: str
    output: Path
    include_write: bool
    confirm_destructive: bool
    login_username_field: str
    login_password_field: str
    write_scope: str


@dataclass
class HttpResponse:
    status: int
    url: str
    headers: dict[str, str]
    body: bytes
    elapsed_ms: int

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "").split(";", 1)[0].strip().lower()

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))


class ApiClient:
    def __init__(self, config: Config):
        self.config = config
        self.cookies = http.cookiejar.CookieJar()
        context = ssl.create_default_context()
        if not config.verify_tls:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        self.opener = build_opener(HTTPCookieProcessor(self.cookies), HTTPSHandler(context=context))

    @staticmethod
    def _md5(value: str) -> str:
        return hashlib.md5(value.encode("utf-8"), usedforsecurity=False).hexdigest()

    def _authx(self, method: str, url: str, json_text: str | None) -> str:
        parts = urlsplit(url)
        if method.upper() == "GET":
            # The Web client parses the URL, discards null-like values, sorts
            # parameter names, URL-encodes them, then hashes the decoded string.
            query_values: dict[str, str] = {}
            for key, value in parse_qsl(parts.query, keep_blank_values=True):
                if value not in {"undefined", "null"}:
                    query_values[key] = value
            canonical = urlencode(sorted(query_values.items())).replace("+", "%20")
            data_hash = self._md5(unquote(canonical))
        else:
            data_hash = self._md5(json_text or "")
        nonce = str(random.SystemRandom().randint(100000, 999999))
        timestamp = str(time.time_ns() // 1_000_000)
        signing_text = "_".join(
            (AUTHX_PREFIX, parts.path, nonce, timestamp, data_hash, AUTHX_API_KEY)
        )
        return f"nonce={nonce}&timestamp={timestamp}&sign={self._md5(signing_text)}"

    def set_music_token(self, token: str) -> None:
        """Mirror the Web client cookie without persisting the token."""
        parts = urlsplit(self.config.base_url)
        if not parts.hostname:
            raise ValueError("base URL has no hostname")
        self.cookies.set_cookie(
            http.cookiejar.Cookie(
                version=0,
                name="music-token",
                value=quote(token, safe=""),
                port=None,
                port_specified=False,
                domain=parts.hostname,
                domain_specified=True,
                domain_initial_dot=False,
                path="/",
                path_specified=True,
                secure=parts.scheme == "https",
                expires=None,
                discard=True,
                comment=None,
                comment_url=None,
                rest={"SameSite": "Strict"},
                rfc2109=False,
            )
        )

    def api_url(self, endpoint: str) -> str:
        return urljoin(self.config.base_url.rstrip("/") + "/", endpoint.lstrip("/"))

    def request(
        self,
        method: str,
        endpoint: str,
        *,
        query: dict[str, Any] | None = None,
        json_body: Any | None = None,
        headers: dict[str, str] | None = None,
        max_body: int = MAX_BODY_BYTES,
    ) -> HttpResponse:
        url = self.api_url(endpoint)
        if query:
            url += ("&" if "?" in url else "?") + urlencode(query)
        body = None
        json_text = None
        request_headers = {
            "Accept": "application/json, text/plain, */*",
            "User-Agent": "fn-music-api-verifier/1.0",
            "Referer": self.config.base_url.rstrip("/") + "/",
        }
        if self.config.cookie:
            request_headers["Cookie"] = self.config.cookie
        if json_body is not None:
            json_text = json.dumps(json_body, ensure_ascii=False, separators=(",", ":"))
            body = json_text.encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        request_headers["authx"] = self._authx(method, url, json_text)
        if headers:
            request_headers.update(headers)
        request = Request(url, data=body, headers=request_headers, method=method)
        started = time.perf_counter()
        try:
            response = self.opener.open(request, timeout=self.config.timeout)
            response_body = response.read(max_body + 1)
            if len(response_body) > max_body:
                response_body = response_body[:max_body]
            return HttpResponse(
                status=response.status,
                url=response.geturl(),
                headers={key.lower(): value for key, value in response.headers.items()},
                body=response_body,
                elapsed_ms=round((time.perf_counter() - started) * 1000),
            )
        except HTTPError as exc:
            response_body = exc.read(min(max_body, 64 * 1024))
            return HttpResponse(
                status=exc.code,
                url=exc.geturl(),
                headers={key.lower(): value for key, value in exc.headers.items()},
                body=response_body,
                elapsed_ms=round((time.perf_counter() - started) * 1000),
            )
