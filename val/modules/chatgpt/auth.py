"""Sign in with ChatGPT, so Guinevere can use the person's ChatGPT plan instead of an API key.

Follows OpenAI's contract for open-source and locally run apps
(https://developers.openai.com/siwc/token-sharing-open-source/sign-in):

1. This PC gets an opaque host ID once (urn:uuid:…), kept in data\\chatgpt\\host.json.
2. The browser opens auth.openai.com. The first sign-in registers Guinevere dynamically
   (client_id=dynamic_agent_client); the client ID it's given (oaiapp_…) is saved and reused.
3. The answer comes back to a listener on 127.0.0.1 (PKCE, state and nonce checked), the code is
   swapped for tokens, the ID token is checked against OpenAI's published keys, and the
   chatgpt.tokens.use.direct permission must have been granted.
4. Tokens live in data\\chatgpt\\credentials.json on this PC only. They're refreshed when they run
   out and revoked when the person disconnects.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from val import net
from val.config import app_home

ISSUER = "https://auth.openai.com"
AUTHORIZE = "https://auth.openai.com/api/accounts/authorize"
TOKEN = "https://auth.openai.com/api/accounts/oauth/token"
DISCOVERY = "https://auth.openai.com/.well-known/openid-configuration"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
APP_NAME = "Guinevere"
CALLBACK_PATH = "/auth/callback"
PORTS = (1455, 1456, 1457, 0)
USAGE_URL = "https://chatgpt.com/settings/usage"
TERMINAL_REFRESH = {"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired",
                    "refresh_token_invalidated", "refresh_token_reused"}


class AuthError(Exception):
    pass


def folder() -> Path:
    f = app_home() / "chatgpt"
    f.mkdir(parents=True, exist_ok=True)
    return f


def _write(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def host_id() -> str:
    f = folder() / "host.json"
    data = _read(f)
    if not str(data.get("ext_agent_host_id", "")).startswith("urn:uuid:"):
        data = {"ext_agent_host_id": f"urn:uuid:{uuid.uuid4()}"}
        _write(f, data)
    return data["ext_agent_host_id"]


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64url_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def jwt_claims(token: str) -> dict:
    try:
        return json.loads(_b64url_dec(token.split(".")[1]))
    except Exception:  # noqa: BLE001
        return {}


def verify_id_token(token: str, client_id: str, nonce: str, jwks: dict | None = None, issuer: str = ISSUER) -> dict:
    """Signature (OpenAI's published keys), issuer, audience, expiry and nonce. Returns the claims."""
    try:
        head_b64, body_b64, sig_b64 = token.split(".")
        header = json.loads(_b64url_dec(head_b64))
        claims = json.loads(_b64url_dec(body_b64))
    except Exception as e:  # noqa: BLE001
        raise AuthError("The sign-in answer was damaged. Try again.") from e
    if jwks is None:
        conf = net.get_json(DISCOVERY, timeout=20)
        issuer = conf.get("issuer") or issuer
        jwks = net.get_json(conf["jwks_uri"], timeout=20)
    key = next((k for k in jwks.get("keys", []) if k.get("kid") == header.get("kid")), None)
    if key is None:
        raise AuthError("Couldn't check the sign-in: OpenAI's key wasn't found. Try again.")
    signed = f"{head_b64}.{body_b64}".encode()
    sig = _b64url_dec(sig_b64)
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa, utils
        alg = header.get("alg", "RS256")
        if alg.startswith("RS"):
            n = int.from_bytes(_b64url_dec(key["n"]), "big")
            e = int.from_bytes(_b64url_dec(key["e"]), "big")
            h = {"RS256": hashes.SHA256(), "RS384": hashes.SHA384(), "RS512": hashes.SHA512()}[alg]
            rsa.RSAPublicNumbers(e, n).public_key().verify(sig, signed, padding.PKCS1v15(), h)
        elif alg.startswith("ES"):
            curve = {"P-256": ec.SECP256R1(), "P-384": ec.SECP384R1()}[key["crv"]]
            x = int.from_bytes(_b64url_dec(key["x"]), "big")
            y = int.from_bytes(_b64url_dec(key["y"]), "big")
            half = len(sig) // 2
            der = utils.encode_dss_signature(int.from_bytes(sig[:half], "big"), int.from_bytes(sig[half:], "big"))
            h = hashes.SHA256() if alg == "ES256" else hashes.SHA384()
            ec.EllipticCurvePublicNumbers(x, y, curve).public_key().verify(der, signed, ec.ECDSA(h))
        else:
            raise AuthError(f"Unexpected sign-in signature type {alg}.")
    except AuthError:
        raise
    except Exception as e:  # noqa: BLE001 — InvalidSignature, missing key fields
        raise AuthError("The sign-in answer didn't pass its security check. Try again.") from e
    aud = claims.get("aud")
    auds = aud if isinstance(aud, list) else [aud]
    if claims.get("iss") != issuer or client_id not in auds:
        raise AuthError("The sign-in answer was meant for another app. Try again.")
    if float(claims.get("exp", 0)) < time.time() - 60:
        raise AuthError("The sign-in answer had already expired. Check your PC's clock, then try again.")
    if claims.get("nonce") != nonce:
        raise AuthError("The sign-in answer didn't match this attempt. Try again.")
    return claims


_PAGE = """<!doctype html><meta charset="utf-8"><title>Guinevere</title>
<body style="font:16px system-ui;background:#121316;color:#F4F4F5;display:grid;place-items:center;height:100vh;margin:0">
<div style="text-align:center"><h1 style="font-weight:600">{title}</h1><p style="color:#9F9FA7">{text}</p></div>"""


class _Catcher(BaseHTTPRequestHandler):
    result: dict = {}
    done: threading.Event

    def do_GET(self):  # noqa: N802
        u = urlsplit(self.path)
        if u.path != CALLBACK_PATH:
            self.send_response(404)
            self.end_headers()
            return
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        type(self).result = q
        ok = "code" in q and "error" not in q
        body = _PAGE.format(title="Signed in" if ok else "Sign-in stopped",
                            text="You can close this tab and go back to Guinevere." if ok
                            else "Nothing was connected. You can close this tab.").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        type(self).done.set()

    def log_message(self, *a):  # keep the console quiet
        pass


class ChatGPTAccount:
    def __init__(self):
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self.signing_in = False

    # ------------------------------------------------------------------ stored state
    @property
    def cred_file(self) -> Path:
        return folder() / "credentials.json"

    def creds(self) -> dict:
        return _read(self.cred_file)

    def status(self) -> dict:
        c = self.creds()
        signed = bool(c.get("access_token") or c.get("refresh_token"))
        plan_ok = PLAN_SCOPE in (c.get("scopes") or [])
        return {"signed_in": signed, "email": c.get("email", ""), "plan_usage": signed and plan_ok,
                "plan": c.get("plan", ""), "signing_in": self.signing_in, "usage_url": USAGE_URL,
                "note": c.get("note", "")}

    # ------------------------------------------------------------------ sign in
    def cancel(self) -> None:
        self._cancel.set()

    def sign_in(self, open_browser=webbrowser.open, timeout: float = 300) -> dict:
        if self.signing_in:
            raise AuthError("A sign-in is already open in your browser.")
        self.signing_in = True
        self._cancel.clear()
        try:
            return self._sign_in(open_browser, timeout)
        finally:
            self.signing_in = False

    def _sign_in(self, open_browser, timeout) -> dict:
        saved = self.creds()
        clients = _read(folder() / "clients.json")
        client_id = saved.get("client_id") or clients.get("last") or ""
        first = not client_id
        verifier = _b64url(secrets.token_bytes(48))
        challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
        state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)

        _Catcher.result, _Catcher.done = {}, threading.Event()
        server = None
        for port in PORTS:
            try:
                server = HTTPServer(("127.0.0.1", port), _Catcher)
                break
            except OSError:
                continue
        if server is None:
            raise AuthError("Couldn't open a local port for the sign-in.")
        redirect = f"http://127.0.0.1:{server.server_address[1]}{CALLBACK_PATH}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            params = {"client_id": client_id or "dynamic_agent_client", "ext_agent_host_id": host_id(),
                      "response_type": "code", "redirect_uri": redirect, "scope": SCOPES, "resource": RESOURCE,
                      "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256"}
            if first:
                params["agent_name_hint"] = APP_NAME
            if saved.get("id_token"):
                params["id_token_hint"] = saved["id_token"]
            if saved.get("email"):
                params["login_hint"] = saved["email"]
            open_browser(f"{AUTHORIZE}?{urlencode(params)}")
            end = time.time() + timeout
            while not _Catcher.done.wait(0.25):
                if self._cancel.is_set():
                    raise AuthError("Sign-in cancelled.")
                if time.time() > end:
                    raise AuthError("The sign-in wasn't finished in time. Try again.")
        finally:
            server.shutdown()
            server.server_close()

        q = _Catcher.result
        if q.get("state") != state:
            raise AuthError("The sign-in answer didn't match this attempt. Try again.")
        if q.get("error"):
            if q["error"] == "access_denied":
                raise AuthError("Sign-in was declined in the browser. Nothing was connected.")
            raise AuthError(f"ChatGPT stopped the sign-in ({q.get('error_description') or q['error']}).")
        issued = q.get("client_id") or ""
        if issued and client_id and issued != client_id:
            raise AuthError("The sign-in answer was for a different registration. Try again.")
        client_id = issued or client_id
        if not client_id or client_id == "dynamic_agent_client":
            raise AuthError("ChatGPT didn't register Guinevere. Try again.")
        try:
            r = net.post_form(TOKEN, {"grant_type": "authorization_code", "client_id": client_id, "code": q.get("code", ""),
                                      "code_verifier": verifier, "redirect_uri": redirect, "resource": RESOURCE}, timeout=30)
            tok = r.json()
        except net.NetError as e:
            if b"invalid_grant" in e.body:
                raise AuthError("The sign-in code had expired. Try again.") from e
            raise AuthError(f"Couldn't finish the sign-in: {e}") from e
        claims = verify_id_token(tok.get("id_token", ""), client_id, nonce)
        scopes = (tok.get("scope") or q.get("scope") or "").split()
        auth_claims = claims.get("https://api.openai.com/auth") or {}
        rec = {"email": claims.get("email", ""), "issuer": claims.get("iss", ""), "subject": claims.get("sub", ""),
               "client_id": client_id, "ext_agent_host_id": host_id(), "id_token": tok.get("id_token", ""),
               "access_token": tok.get("access_token", ""), "refresh_token": tok.get("refresh_token", ""),
               "token_type": tok.get("token_type", "Bearer"), "expires_in": int(tok.get("expires_in") or 3600),
               "scopes": scopes, "saved_at": time.time(),
               "plan": str(auth_claims.get("chatgpt_plan_type") or "").title()}
        with self._lock:
            _write(self.cred_file, rec)
            clients[rec["subject"] or "account"] = client_id
            clients["last"] = client_id
            _write(folder() / "clients.json", clients)
        return self.status()

    # ------------------------------------------------------------------ tokens
    def access_token(self, force_refresh: bool = False) -> str:
        with self._lock:
            c = self.creds()
            if not c.get("refresh_token") and not c.get("access_token"):
                raise AuthError("Sign in with ChatGPT first (Settings › ChatGPT).")
            fresh = time.time() < float(c.get("saved_at", 0)) + int(c.get("expires_in", 0)) - 120
            if c.get("access_token") and fresh and not force_refresh:
                return c["access_token"]
            if not c.get("refresh_token"):
                raise AuthError("The ChatGPT sign-in ran out. Sign in again in Settings › ChatGPT.")
            try:
                r = net.post_form(TOKEN, {"grant_type": "refresh_token", "client_id": c["client_id"],
                                          "refresh_token": c["refresh_token"], "resource": RESOURCE}, timeout=30)
                tok = r.json()
            except net.NetError as e:
                code = ""
                try:
                    code = json.loads(e.body.decode() or "{}").get("error", "")
                except ValueError:
                    pass
                if code in TERMINAL_REFRESH or e.status in (400, 401):
                    c.update(access_token="", refresh_token="", note="The sign-in ran out. Sign in again.")
                    _write(self.cred_file, c)
                    raise AuthError("The ChatGPT sign-in ran out. Sign in again in Settings › ChatGPT.") from e
                raise AuthError(f"Couldn't renew the ChatGPT sign-in: {e}") from e
            c.update(access_token=tok.get("access_token", ""), refresh_token=tok.get("refresh_token") or c["refresh_token"],
                     expires_in=int(tok.get("expires_in") or 3600), saved_at=time.time(), note="")
            if tok.get("scope"):
                c["scopes"] = tok["scope"].split()
            if tok.get("id_token"):
                c["id_token"] = tok["id_token"]
            _write(self.cred_file, c)
            return c["access_token"]

    def sign_out(self) -> dict:
        """Revokes the refresh token at OpenAI, then forgets the tokens. The registration (client ID)
        and this PC's host ID are kept, as OpenAI asks."""
        c = self.creds()
        confirmed = True
        if c.get("refresh_token"):
            confirmed = False
            try:
                conf = net.get_json(DISCOVERY, timeout=15)
                net.post_form(conf["revocation_endpoint"], {"token": c["refresh_token"], "token_type_hint": "refresh_token",
                                                            "client_id": c.get("client_id", "")}, timeout=20)
                confirmed = True
            except Exception:  # noqa: BLE001
                confirmed = False
        with self._lock:
            try:
                self.cred_file.unlink()
            except OSError:
                pass
        return {"ok": True, "confirmed": confirmed}
