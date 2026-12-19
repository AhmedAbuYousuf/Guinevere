"""Asks ChatGPT (through the person's plan) and reads the streamed answer.

POST https://api.openai.com/v1/responses with store=false and stream=true, as the plan-usage
preview requires. Text arrives as response.output_text.delta events; only a response.completed
event counts as success.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import re
import urllib.error
import urllib.request
from pathlib import Path

from val.modules.chatgpt.auth import USAGE_URL, AuthError, ChatGPTAccount

RESPONSES = "https://api.openai.com/v1/responses"
MODELS = "https://api.openai.com/v1/models"

FRIENDLY = {
    "subscription_sharing_usage_limit_exceeded": f"Guinevere has reached its ChatGPT limit for now. You can raise it in ChatGPT › Settings › Usage ({USAGE_URL}).",
    "subscription_sharing_usage_unavailable": "ChatGPT couldn't check your plan's usage just now. Try again in a minute.",
    "subscription_sharing_user_not_eligible": "This ChatGPT account can't share its plan with apps (it needs Plus or Pro, and your workspace must allow it).",
    "subscription_sharing_unsupported_capability": "ChatGPT didn't accept part of this request.",
    "subscription_sharing_route_not_supported": "ChatGPT didn't accept this kind of request.",
    "subscription_sharing_invalid_user": "ChatGPT didn't accept the sign-in. Try again; if it keeps failing, sign in again in Settings › ChatGPT.",
    "subscription_sharing_user_unavailable": "ChatGPT is busy. Try again in a minute.",
    "chatpass_v2_scope_not_authorized": "The sign-in doesn't allow plan usage. Sign in again and allow Guinevere to use your plan.",
    "chatpass_v2_invalid_authorization_context": "The sign-in doesn't allow plan usage. Sign in again and allow Guinevere to use your plan.",
}


class GPTError(Exception):
    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.code = code


def image_part(path: str | Path, max_side: int = 2000) -> dict:
    """A picture as a Responses input item. Big photos are shrunk first so the request stays small."""
    p = Path(path)
    data = p.read_bytes()
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    try:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(data)) as im:
            if max(im.size) > max_side or mime not in ("image/png", "image/jpeg", "image/webp"):
                im = im.convert("RGB")
                im.thumbnail((max_side, max_side))
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=88)
                data, mime = buf.getvalue(), "image/jpeg"
    except Exception:  # noqa: BLE001 — no Pillow: send as it is
        pass
    return {"type": "input_image", "image_url": f"data:{mime};base64,{base64.b64encode(data).decode()}"}


class ChatGPT:
    def __init__(self, account: ChatGPTAccount, settings=None):
        self.account = account
        self.settings = settings
        self._model = ""

    # ------------------------------------------------------------------ models
    def model(self) -> str:
        if self._model:
            return self._model
        want = (self.settings.get("gpt_model") if self.settings else "") or ""
        try:
            data = self._get(MODELS)
            listed = [m for m in data.get("models") or data.get("data") or [] if m.get("visibility", "list") == "list"]
            slugs = [m.get("slug") or m.get("id") for m in listed if m.get("slug") or m.get("id")]
        except GPTError:
            slugs = []
        self._model = want if want in slugs else (slugs[0] if slugs else want or "gpt-6.2-sol")
        return self._model

    def _get(self, url: str) -> dict:
        for attempt in (0, 1):
            tok = self.account.access_token(force_refresh=bool(attempt))
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
                    return json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                if e.code == 401 and not attempt:
                    continue
                raise GPTError(self._error_text(e.code, e.read(100_000))) from None
            except urllib.error.URLError as e:
                raise GPTError(f"Couldn't reach ChatGPT ({e.reason}).") from None
        raise GPTError("ChatGPT didn't accept the sign-in.")

    @staticmethod
    def _error_text(status: int, body: bytes) -> str:
        code = detail = ""
        try:
            d = json.loads(body.decode() or "{}")
            err = d.get("error") or {}
            code = err.get("code", "") if isinstance(err, dict) else ""
            detail = (err.get("message") if isinstance(err, dict) else str(err)) or d.get("detail", "")
        except ValueError:
            pass
        if code in FRIENDLY:
            return FRIENDLY[code]
        if status == 403:
            return f"ChatGPT refused the request{': ' + detail if detail else ''}."
        if status == 503:
            return "ChatGPT is busy. Try again in a minute."
        if status == 401:
            return "ChatGPT didn't accept the sign-in. Sign in again in Settings › ChatGPT."
        return f"ChatGPT answered with error {status}{': ' + detail if detail else ''}."

    # ------------------------------------------------------------------ ask
    def ask(self, instructions: str, content: str | list, timeout: float = 180) -> str:
        """One question, one answer. `content` is text, or a list of input parts (text and pictures)."""
        parts = [{"type": "input_text", "text": content}] if isinstance(content, str) else content
        body = {"model": self.model(), "instructions": instructions, "store": False, "stream": True,
                "input": [{"role": "user", "content": parts}]}
        for attempt in (0, 1):
            try:
                tok = self.account.access_token(force_refresh=bool(attempt))
            except AuthError as e:
                raise GPTError(str(e), "signed_out") from None
            req = urllib.request.Request(RESPONSES, data=json.dumps(body).encode(), method="POST", headers={
                "Authorization": f"Bearer {tok}", "Content-Type": "application/json", "Accept": "text/event-stream"})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
                    return self._read_stream(r)
            except urllib.error.HTTPError as e:
                if e.code == 401 and not attempt:
                    continue
                raw = e.read(100_000)
                code = ""
                try:
                    code = (json.loads(raw.decode() or "{}").get("error") or {}).get("code", "")
                except (ValueError, AttributeError):
                    pass
                raise GPTError(self._error_text(e.code, raw), code) from None
            except urllib.error.URLError as e:
                raise GPTError(f"Couldn't reach ChatGPT ({e.reason}).") from None
        raise GPTError("ChatGPT didn't accept the sign-in.")

    @staticmethod
    def _read_stream(lines) -> str:
        text: list[str] = []
        event = ""
        completed = False
        for raw in lines:
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n") if isinstance(raw, bytes) else raw.rstrip("\r\n")
            if line.startswith("event:"):
                event = line[6:].strip()
                continue
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                d = json.loads(payload)
            except ValueError:
                continue
            kind = d.get("type") or event
            if kind == "response.output_text.delta":
                text.append(d.get("delta", ""))
            elif kind == "response.completed":
                completed = True
                if not text:   # some servers only send the whole text at the end
                    for item in (d.get("response") or {}).get("output") or []:
                        for c in item.get("content") or []:
                            if c.get("type") == "output_text":
                                text.append(c.get("text", ""))
                break
            elif kind in ("response.failed", "response.incomplete", "error"):
                err = (d.get("response") or {}).get("error") or d.get("error") or d
                code = err.get("code", "") if isinstance(err, dict) else ""
                msg = FRIENDLY.get(code) or (err.get("message") if isinstance(err, dict) else "") or \
                    ("ChatGPT stopped before finishing." if kind == "response.incomplete" else "ChatGPT couldn't answer.")
                raise GPTError(msg, code)
        if not completed:
            raise GPTError("The answer from ChatGPT was cut off. Try again.")
        return "".join(text).strip()

    def ask_json(self, instructions: str, content: str | list):
        """Like ask(), for answers that must be JSON. Tolerates a ```json fence around it."""
        out = self.ask(instructions + "\n\nReply with JSON only, no other text.", content)
        m = re.search(r"```(?:json)?\s*(.*?)```", out, re.S)
        raw = m.group(1) if m else out
        start = min([i for i in (raw.find("{"), raw.find("[")) if i >= 0] or [0])
        try:
            return json.loads(raw[start:])
        except ValueError:
            end = max(raw.rfind("}"), raw.rfind("]"))
            try:
                return json.loads(raw[start:end + 1])
            except ValueError as e:
                raise GPTError("ChatGPT's answer wasn't in the expected shape. Try again.") from e
