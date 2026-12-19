"""Small HTTP helpers on the standard library (no extra packages to install).

Used by Save page, Papers, ChatGPT and Faceclaims. Every request has a timeout and a size cap,
so a slow or huge reply can't hang or flood Guinevere.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

# Many sites refuse requests that don't look like a browser.
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 Guinevere")
APP_UA = "Guinevere/1.0 (personal desktop app)"
MAX_BYTES = 40 * 1024 * 1024


class NetError(Exception):
    """A request failed. `status` is the HTTP status when there was one."""

    def __init__(self, message: str, status: int | None = None, body: bytes = b""):
        super().__init__(message)
        self.status = status
        self.body = body


class Reply:
    def __init__(self, data: bytes, url: str, content_type: str, status: int = 200):
        self.data, self.url, self.content_type, self.status = data, url, content_type, status

    @property
    def charset(self) -> str:
        for part in self.content_type.split(";")[1:]:
            k, _, v = part.strip().partition("=")
            if k.lower() == "charset" and v:
                return v.strip('"\' ')
        return ""

    def text(self) -> str:
        cs = self.charset or "utf-8"
        try:
            return self.data.decode(cs, errors="replace")
        except LookupError:
            return self.data.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.data.decode("utf-8", errors="replace"))


def _friendly(e: Exception, url: str) -> str:
    host = urllib.parse.urlsplit(url).hostname or url
    if isinstance(e, urllib.error.HTTPError):
        return {401: f"{host} asks for a sign-in.", 403: f"{host} refused the request.",
                404: f"{host} says this page doesn't exist.", 429: f"{host} says too many requests. Try again in a minute."
                }.get(e.code, f"{host} answered with error {e.code}.")
    reason = getattr(e, "reason", e)
    if "timed out" in str(reason).lower():
        return f"{host} took too long to answer."
    return f"Couldn't reach {host} ({reason})."


def request(url: str, *, data: bytes | None = None, headers: dict | None = None, method: str | None = None,
            timeout: float = 30, max_bytes: int = MAX_BYTES, ua: str = BROWSER_UA) -> Reply:
    h = {"User-Agent": ua, "Accept-Language": "en;q=0.9,*;q=0.5"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — http(s) only, checked by callers
            body = r.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise NetError("The file is too big to fetch.")
            return Reply(body, r.geturl(), r.headers.get("Content-Type", ""), r.status)
    except urllib.error.HTTPError as e:
        body = b""
        try:
            body = e.read(200_000)
        except Exception:  # noqa: BLE001
            pass
        raise NetError(_friendly(e, url), e.code, body) from None
    except NetError:
        raise
    except Exception as e:  # noqa: BLE001 — URLError, socket errors, bad URLs
        raise NetError(_friendly(e, url)) from None


def get(url: str, **kw) -> Reply:
    return request(url, **kw)


def get_json(url: str, **kw):
    kw.setdefault("ua", APP_UA)
    kw.setdefault("headers", {"Accept": "application/json"})
    return request(url, **kw).json()


def post_form(url: str, fields: dict, **kw) -> Reply:
    kw.setdefault("ua", APP_UA)
    hdr = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
    hdr.update(kw.pop("headers", {}) or {})
    return request(url, data=urllib.parse.urlencode(fields).encode(), headers=hdr, method="POST", **kw)


def is_web_url(url: str) -> bool:
    p = urllib.parse.urlsplit((url or "").strip())
    return p.scheme in ("http", "https") and bool(p.hostname)
