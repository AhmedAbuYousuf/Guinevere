"""Sign in with ChatGPT, the streamed answers, each module's ChatGPT task, and Faceclaims' adult check."""
import base64
import json
import sys
import threading
import time
import types
import urllib.request
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from val import net
from val.modules.chatgpt import auth, faceclaims, tasks
from val.modules.chatgpt.client import ChatGPT, GPTError


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("VAL_HOME", str(tmp_path / "home"))
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace())
    return tmp_path


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
NUM = KEY.public_key().public_numbers()
JWKS = {"keys": [{"kid": "k1", "kty": "RSA", "n": b64(NUM.n.to_bytes(256, "big")), "e": b64(NUM.e.to_bytes(3, "big"))}]}


def make_jwt(claims, kid="k1"):
    head = b64(json.dumps({"alg": "RS256", "kid": kid}).encode())
    body = b64(json.dumps(claims).encode())
    sig = KEY.sign(f"{head}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{head}.{body}.{b64(sig)}"


def claims(nonce, aud="oaiapp_123", **kw):
    return {"iss": auth.ISSUER, "aud": aud, "exp": time.time() + 3600, "nonce": nonce, "sub": "user-1",
            "email": "nafee@example.com", "https://api.openai.com/auth": {"chatgpt_plan_type": "plus"}, **kw}


def test_verify_id_token_checks_everything():
    good = make_jwt(claims("n1"))
    assert auth.verify_id_token(good, "oaiapp_123", "n1", JWKS)["email"] == "nafee@example.com"
    for bad, cid, nonce in [(make_jwt(claims("n1")), "oaiapp_other", "n1"),
                            (make_jwt(claims("n2")), "oaiapp_123", "n1"),
                            (make_jwt(claims("n1", exp=time.time() - 999)), "oaiapp_123", "n1"),
                            (good[:-6] + "AAAAAA", "oaiapp_123", "n1"),
                            (make_jwt(claims("n1"), kid="zz"), "oaiapp_123", "n1")]:
        with pytest.raises(auth.AuthError):
            auth.verify_id_token(bad, cid, nonce, JWKS)


def test_host_id_is_made_once():
    a = auth.host_id()
    assert a.startswith("urn:uuid:") and auth.host_id() == a


def fake_browser(answer):
    """Plays the person's browser: reads the authorize URL and calls the loopback with `answer`."""
    seen = {}

    def open_browser(url):
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        seen.update(q)

        def hit():
            time.sleep(0.2)
            extra = answer(q)
            urllib.request.urlopen(f"{q['redirect_uri']}?{extra}", timeout=5).read()
        threading.Thread(target=hit, daemon=True).start()
    return open_browser, seen


def test_sign_in_first_time_registers_and_saves(monkeypatch):
    posted = {}

    def post_form(url, fields, **kw):
        posted.update(fields)
        return net.Reply(json.dumps({"id_token": make_jwt(claims(nonce_box["n"])), "access_token": "AT", "refresh_token": "RT",
                                     "expires_in": 3600, "scope": auth.SCOPES, "token_type": "Bearer"}).encode(), url, "application/json")
    monkeypatch.setattr(net, "post_form", post_form)
    monkeypatch.setattr(auth, "verify_id_token", lambda tok, cid, nonce, **kw: auth.verify_id_token.__wrapped__(tok, cid, nonce, JWKS)
                        if hasattr(auth.verify_id_token, "__wrapped__") else real_verify(tok, cid, nonce, JWKS))
    nonce_box = {}

    def answer(q):
        nonce_box["n"] = q["nonce"]
        return f"code=C1&state={q['state']}&scope={q['scope'].replace(' ', '+')}&client_id=oaiapp_123"
    browser, seen = fake_browser(answer)
    st = auth.ChatGPTAccount().sign_in(open_browser=browser, timeout=10)
    assert seen["client_id"] == "dynamic_agent_client" and seen["agent_name_hint"] == "Guinevere"
    assert seen["redirect_uri"].startswith("http://127.0.0.1:") and seen["redirect_uri"].endswith("/auth/callback")
    assert seen["code_challenge_method"] == "S256" and "chatgpt.tokens.use.direct" in seen["scope"]
    assert seen["ext_agent_host_id"].startswith("urn:uuid:") and seen["resource"] == "https://api.openai.com/v1"
    assert posted["grant_type"] == "authorization_code" and posted["client_id"] == "oaiapp_123" and "client_secret" not in posted
    assert st["signed_in"] and st["plan_usage"] and st["email"] == "nafee@example.com" and st["plan"] == "Plus"
    creds = auth.ChatGPTAccount().creds()
    assert creds["client_id"] == "oaiapp_123" and creds["refresh_token"] == "RT"
    # the next sign-in reuses the issued client id and doesn't send the name hint
    browser2, seen2 = fake_browser(lambda q: f"code=C2&state={q['state']}&scope={q['scope'].replace(' ', '+')}"
                                   + ("" if nonce_box.update(n=q["nonce"]) else ""))
    auth.ChatGPTAccount().sign_in(open_browser=browser2, timeout=10)
    assert seen2["client_id"] == "oaiapp_123" and "agent_name_hint" not in seen2


real_verify = auth.verify_id_token


def test_declined_and_wrong_state():
    browser, _ = fake_browser(lambda q: f"error=access_denied&state={q['state']}")
    with pytest.raises(auth.AuthError, match="declined"):
        auth.ChatGPTAccount().sign_in(open_browser=browser, timeout=10)
    browser, _ = fake_browser(lambda q: "code=x&state=forged")
    with pytest.raises(auth.AuthError, match="didn't match"):
        auth.ChatGPTAccount().sign_in(open_browser=browser, timeout=10)


def save_creds(**kw):
    rec = {"client_id": "oaiapp_123", "access_token": "OLD", "refresh_token": "RT1", "expires_in": 3600,
           "saved_at": time.time() - 7200, "scopes": auth.SCOPES.split(), "email": "a@b.c"}
    rec.update(kw)
    auth._write(auth.folder() / "credentials.json", rec)


def test_refresh_rotates_tokens(monkeypatch):
    save_creds()
    sent = {}

    def post_form(url, fields, **kw):
        sent.update(fields)
        return net.Reply(b'{"access_token":"NEW","refresh_token":"RT2","expires_in":3600}', url, "application/json")
    monkeypatch.setattr(net, "post_form", post_form)
    acc = auth.ChatGPTAccount()
    assert acc.access_token() == "NEW"
    assert sent == {"grant_type": "refresh_token", "client_id": "oaiapp_123", "refresh_token": "RT1", "resource": auth.RESOURCE}
    assert acc.creds()["refresh_token"] == "RT2" and acc.access_token() == "NEW"     # fresh now: no second refresh


def test_terminal_refresh_error_signs_out(monkeypatch):
    save_creds()

    def post_form(url, fields, **kw):
        raise net.NetError("bad", 400, b'{"error":"refresh_token_reused"}')
    monkeypatch.setattr(net, "post_form", post_form)
    acc = auth.ChatGPTAccount()
    with pytest.raises(auth.AuthError, match="Sign in again"):
        acc.access_token()
    assert not acc.status()["signed_in"]


def test_sign_out_revokes(monkeypatch):
    save_creds(saved_at=time.time())
    calls = []
    monkeypatch.setattr(net, "get_json", lambda url, **kw: {"revocation_endpoint": "https://auth.openai.com/revoke"})
    monkeypatch.setattr(net, "post_form", lambda url, f, **kw: calls.append((url, f)) or net.Reply(b"", url, ""))
    r = auth.ChatGPTAccount().sign_out()
    assert r["confirmed"] and calls[0][1] == {"token": "RT1", "token_type_hint": "refresh_token", "client_id": "oaiapp_123"}
    assert not (auth.folder() / "credentials.json").exists()


# ------------------------------------------------------------------ the streamed answer
def sse(*events):
    return [f"data: {json.dumps(e)}\n".encode() for e in events]


def test_read_stream():
    out = ChatGPT._read_stream(sse({"type": "response.output_text.delta", "delta": "Hel"},
                                   {"type": "response.output_text.delta", "delta": "lo"}, {"type": "response.completed"}))
    assert out == "Hello"
    with pytest.raises(GPTError, match="cut off"):
        ChatGPT._read_stream(sse({"type": "response.output_text.delta", "delta": "Hel"}))
    with pytest.raises(GPTError, match="limit") as e:
        ChatGPT._read_stream(sse({"type": "response.failed", "response": {"error": {"code": "subscription_sharing_usage_limit_exceeded"}}}))
    assert e.value.code == "subscription_sharing_usage_limit_exceeded"


class FakeGPT:
    def __init__(self, answer):
        self.answer = answer
        self.asked = []

    def ask(self, instructions, content):
        self.asked.append((instructions, content))
        return self.answer if isinstance(self.answer, str) else json.dumps(self.answer)

    ask_json = ChatGPT.ask_json


def test_ask_json_handles_fences():
    g = FakeGPT('Here you go:\n```json\n[{"a": 1}]\n```')
    assert g.ask_json("x", "y") == [{"a": 1}]


def test_request_body_follows_the_preview_rules(monkeypatch):
    sent = {}

    class Resp:
        def __enter__(self):
            return iter(sse({"type": "response.output_text.delta", "delta": "ok"}, {"type": "response.completed"}))

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=0):
        sent["body"] = json.loads(req.data.decode())
        sent["auth"] = req.headers.get("Authorization")
        return Resp()
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    acc = types.SimpleNamespace(access_token=lambda force_refresh=False: "TOKEN")
    g = ChatGPT(acc)
    g._model = "gpt-test"
    assert g.ask("Be brief.", "Hi") == "ok"
    b = sent["body"]
    assert b["store"] is False and b["stream"] is True and b["instructions"] == "Be brief." and b["model"] == "gpt-test"
    assert not ({"temperature", "max_output_tokens", "previous_response_id"} & b.keys())
    assert b["input"][0]["role"] == "user" and sent["auth"] == "Bearer TOKEN"


# ------------------------------------------------------------------ module tasks
def test_subtitles_and_transcript_lookup(tmp_path):
    v = tmp_path / "Talk [x].mp4"
    v.write_bytes(b"")
    (tmp_path / "Talk [x].en.vtt").write_text("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n<c>Hello</c> there\n\n"
                                               "00:01:05.500 --> 00:01:07.000\nNext part\n", encoding="utf-8")
    sub = tasks.find_transcript(v)
    assert sub.name == "Talk [x].en.vtt"
    assert tasks.read_subtitles(sub) == [(1.0, "Hello there"), (65.5, "Next part")]
    assert tasks.stamp(3725) == "1:02:05" and tasks.stamp(65) == "1:05"


def test_cut_points_are_cleaned():
    g = FakeGPT([{"time": 0, "title": "start"}, {"time": 300, "title": "B"}, {"time": 310, "title": "too close"},
                 {"time": "120", "title": "A"}, {"time": 9999, "title": "past the end"}, {"bad": 1}])
    pts = tasks.cut_points(g, [(0, "x")], 600)
    assert pts == [{"time": 120.0, "title": "A"}, {"time": 300.0, "title": "B"}]


def test_tasks_from_text_validates():
    g = FakeGPT([{"title": "Pay rent", "due": "2026-12-25", "priority": "HIGH"}, {"title": " "},
                 {"title": "Call mum", "due": "next friday", "priority": "urgent", "description": "about Eid"}])
    out = tasks.tasks_from_text(g, "pay rent by xmas, call mum", date(2026, 12, 19))
    assert out == [{"title": "Pay rent", "description": "", "due": "2026-12-25", "priority": "high"},
                   {"title": "Call mum", "description": "about Eid", "due": None, "priority": "medium"}]
    assert "Saturday 19 December 2026" in g.asked[0][0]


def test_search_words_dedupes():
    assert tasks.search_words(FakeGPT(["Sleep", "memory consolidation", "Memory consolidation", "REM sleep"]), "sleep") == \
        ["memory consolidation", "REM sleep"]


# ------------------------------------------------------------------ Faceclaims: adults only, checked on Wikidata
def wd_entity(qid, born="+1993-05-04T00:00:00Z", prec=11, died=False, job="Q33999", desc="American actress", human=True):
    claims = {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5" if human else "Q1"}}}}],
              "P106": [{"mainsnak": {"datavalue": {"value": {"id": job}}}}],
              "P18": [{"mainsnak": {"datavalue": {"value": "Some Face.jpg"}}}]}
    if born:
        claims["P569"] = [{"mainsnak": {"datavalue": {"value": {"time": born, "precision": prec}}}}]
    if died:
        claims["P570"] = [{}]
    return {"claims": claims, "descriptions": {"en": {"value": desc}}, "labels": {"en": {"value": qid + " Name"}}}


@pytest.fixture
def wikidata(monkeypatch):
    people = {"Adult": wd_entity("Q1"), "Teen": wd_entity("Q2", born="+2010-01-01T00:00:00Z"),
              "Nobirth": wd_entity("Q3", born=None), "Gone": wd_entity("Q4", died=True),
              "YearOnly": wd_entity("Q5", born="+2008-00-00T00:00:00Z", prec=9),
              "Chef": wd_entity("Q6", job="Q3499072", desc="TV chef"), "Older": wd_entity("Q7", born="+1975-02-02T00:00:00Z")}
    ids = {name: f"Q{i + 1}" for i, name in enumerate(people)}

    def get_json(url, **kw):
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        if q["action"] == "wbsearchentities":
            return {"search": [{"id": ids[q["search"]]}] if q["search"] in ids else []}
        return {"entities": {ids[n]: e for n, e in people.items() if ids[n] in q["ids"].split("|")}}
    monkeypatch.setattr(net, "get_json", get_json)


def test_check_person_only_living_adult_actors(wikidata):
    today = date(2026, 12, 19)
    a = faceclaims.check_person("Adult", today)
    assert a["age"] == 33 and a["photo"].startswith("https://commons.wikimedia.org/wiki/Special:FilePath/Some_Face.jpg")
    for name in ("Teen", "Nobirth", "Gone", "Chef", "Unknown person"):
        assert faceclaims.check_person(name, today) is None
    # born "2008", day unknown: counted as late 2008, so still 17 on 19 Dec 2026, and dropped
    assert faceclaims.check_person("YearOnly", today) is None


def test_find_drops_minors_and_wrong_ages(wikidata):
    g = FakeGPT([{"name": n, "known_for": "Show", "traits": [{"trait": "Red hair", "sure": False}]}
                 for n in ("Teen", "Adult", "Older", "Adult", "Nobirth")])
    out = faceclaims.find(g, {"gender": "Woman", "age": "26–35", "hair": ["Red"], "eyes": ["Green"]}, 10, date(2026, 12, 19))
    assert [p["wikidata"] for p in out] == ["Q1"]                    # minor, 51-year-old, duplicate and unverifiable dropped
    assert out[0]["traits"] == [{"trait": "Red hair", "sure": False}]
    prompt = g.asked[0]
    assert "Never suggest anyone under 18" in prompt[0] and "current age: 26–35" in prompt[1]


def test_find_reports_progress_and_stops(wikidata):
    g = FakeGPT([{"name": n} for n in ("Adult", "Teen", "Older")])
    seen = []
    faceclaims.find(g, {"age": "Any"}, 10, date(2026, 12, 19), progress=lambda st, d, t: seen.append((st, d, t)))
    assert seen[0] == ("names", 0, 3) and seen[-1] == ("check", 3, 3) and len(seen) == 4
    with pytest.raises(InterruptedError):
        faceclaims.find(g, {"age": "Any"}, 10, date(2026, 12, 19), stop=lambda: True)
