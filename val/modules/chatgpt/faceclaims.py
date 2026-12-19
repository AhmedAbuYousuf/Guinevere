"""Faceclaims: actors and actresses who match a described look, for roleplay.

ChatGPT suggests names. Every name is then checked on Wikidata (the free database behind
Wikipedia): the person must exist, be an actor/actress, be alive, have a known date of birth,
and be 18 or older by that real date. Anyone who can't be confirmed as an adult is dropped,
whatever ChatGPT said. Wikidata also gives the photo (from Wikimedia Commons).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from urllib.parse import quote, urlencode

from val import net
from val.modules.chatgpt.client import ChatGPT

WD = "https://www.wikidata.org/w/api.php"
# actor, film actor, television actor, stage actor, voice actor, model, character actor
ACTOR_JOBS = {"Q33999", "Q10800557", "Q10798782", "Q2259451", "Q2405480", "Q4610556", "Q948329"}
AGE_RANGES = {"18–25": (18, 25), "26–35": (26, 35), "36–45": (36, 45), "46 and over": (46, 120), "Any": (18, 120)}
ADULT = 18


def age_on(birth: date, today: date | None = None) -> int:
    t = today or date.today()
    return t.year - birth.year - ((t.month, t.day) < (birth.month, birth.day))


def _birth(claims: dict) -> date | None:
    for c in claims.get("P569", []):
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        t, prec = v.get("time", ""), v.get("precision", 0)
        if not t or prec < 9:                      # need at least the year
            continue
        y, m, d = t.lstrip("+").split("T")[0].split("-")[:3]
        try:
            # if only the year is known, assume the latest possible birthday: never makes someone look older
            return date(int(y), int(m) or 12, int(d) or 28)
        except ValueError:
            continue
    return None


def _ids(claims: dict, prop: str) -> set[str]:
    out = set()
    for c in claims.get(prop, []):
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(v, dict) and v.get("id"):
            out.add(v["id"])
    return out


def _image(claims: dict) -> str:
    for c in claims.get("P18", []):
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(v, str) and v:
            return f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(v.replace(' ', '_'))}?width=400"
    return ""


def check_person(name: str, today: date | None = None) -> dict | None:
    """Wikidata facts for an actor/actress by this name, or None if they can't be confirmed as a living adult actor."""
    try:
        found = net.get_json(f"{WD}?{urlencode({'action': 'wbsearchentities', 'search': name, 'language': 'en', 'type': 'item', 'limit': 5, 'format': 'json'})}",
                             timeout=20).get("search", [])
        ids = [f["id"] for f in found if f.get("id")]
        if not ids:
            return None
        ents = net.get_json(f"{WD}?{urlencode({'action': 'wbgetentities', 'ids': '|'.join(ids), 'props': 'claims|descriptions|labels', 'languages': 'en', 'format': 'json'})}",
                            timeout=20).get("entities", {})
    except (net.NetError, ValueError):
        return None
    for qid in ids:
        e = ents.get(qid) or {}
        claims = e.get("claims") or {}
        if "Q5" not in _ids(claims, "P31"):                     # a human
            continue
        desc = ((e.get("descriptions") or {}).get("en") or {}).get("value", "")
        if not (_ids(claims, "P106") & ACTOR_JOBS or any(w in desc.lower() for w in ("actor", "actress", "model"))):
            continue
        if claims.get("P570"):                                   # died: not a current faceclaim
            return None
        born = _birth(claims)
        if born is None:
            return None
        age = age_on(born, today)
        if age < ADULT:
            return None
        label = ((e.get("labels") or {}).get("en") or {}).get("value", name)
        return {"name": label, "age": age, "born": born.isoformat(), "photo": _image(claims), "wikidata": qid,
                "description": desc}
    return None


def find(gpt: ChatGPT, crit: dict, count: int = 10, today: date | None = None, progress=None, stop=None) -> list[dict]:
    """crit: gender, age (one of AGE_RANGES), hair (list), eyes (list), heritage, extra."""
    lo, hi = AGE_RANGES.get(crit.get("age") or "Any", (ADULT, 120))
    lo = max(lo, ADULT)
    want = []
    if crit.get("gender") and crit["gender"] != "Any":
        want.append(f"gender: {crit['gender']}")
    want.append(f"current age: {lo}–{hi}" if hi < 120 else f"current age: {lo} or older")
    if crit.get("hair"):
        want.append("natural or usual hair colour: " + " or ".join(crit["hair"]))
    if crit.get("eyes"):
        want.append("eye colour: " + " or ".join(crit["eyes"]))
    if (crit.get("heritage") or "").strip():
        want.append("heritage: " + crit["heritage"].strip())
    if (crit.get("extra") or "").strip():
        want.append("other details: " + crit["extra"].strip())
    data = gpt.ask_json(
        "You help writers find faceclaims: real, well-known professional actors and actresses whose public look matches "
        "a description. Only suggest adults (18 or older today). Never suggest anyone under 18, and avoid anyone who was "
        "mostly famous as a child. Suggest people with many public photos. "
        'Return a JSON array of {"name": full stage name, "known_for": one or two titles, '
        '"traits": [{"trait": e.g. "Red hair", "sure": true or false}]}. Mark a trait sure=false when it is often '
        f"dyed, changes between roles, or is uncertain. Suggest {min(40, count * 2)} people.",
        "; ".join(want))
    picks = data if isinstance(data, list) else data.get("people", [])
    picks = [p for p in picks if isinstance(p, dict) and str(p.get("name") or "").strip()][: count * 2]
    if progress:
        progress("names", 0, len(picks))
    if stop and stop():
        raise InterruptedError
    checks: list = [None] * len(picks)
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(check_person, str(p["name"]).strip(), today): i for i, p in enumerate(picks)}
        for n, fut in enumerate(as_completed(futs), start=1):
            checks[futs[fut]] = fut.result()
            if progress:
                progress("check", n, len(picks))
            if stop and stop():
                for f in futs:
                    f.cancel()
                raise InterruptedError
    out, seen = [], set()
    for p, wd in zip(picks, checks):
        if not wd or wd["wikidata"] in seen:
            continue
        if not (lo - 1 <= wd["age"] <= hi + 1):
            continue
        seen.add(wd["wikidata"])
        traits = [{"trait": str(t.get("trait", "")).strip()[:40], "sure": bool(t.get("sure", True))}
                  for t in (p.get("traits") or []) if isinstance(t, dict) and str(t.get("trait", "")).strip()][:4]
        out.append({**wd, "known_for": str(p.get("known_for") or "").strip()[:80], "traits": traits,
                    "search": f"https://www.google.com/search?tbm=isch&q={quote(wd['name'] + ' actor')}"})
        if len(out) >= count:
            break
    return out
