"""One-off clean-up of Reels that were published more than once (Dec 3: s_2026w49_13 went out 25 times).
For every copy whose caption starts with the given text it reads views and engagement, keeps the strongest copy
and deletes the rest. Dry run by default; only ids and numbers are logged."""
import requests

from .config import env
from .log import safe
from .publish.meta import GRAPH, page_token


def _get(url: str, **params) -> dict:
    r = requests.get(url, params={**params, "access_token": page_token()}, timeout=60)
    d = r.json()
    if r.status_code >= 400 or "error" in d:
        raise RuntimeError(f"code_{(d.get('error') or {}).get('code')}")
    return d


def _pages(url: str, **params):
    d = _get(url, **params)
    while True:
        yield from d.get("data", [])
        nxt = (d.get("paging") or {}).get("next")
        if not nxt:
            return
        r = requests.get(nxt, timeout=60); d = r.json()


def _first_value(d: dict) -> int:
    for m in d.get("data", []):
        v = (m.get("values") or [{}])[0].get("value", m.get("total_value", {}).get("value", 0))
        if isinstance(v, int):
            return v
    return 0


def facebook_copies(prefix: str) -> list[dict]:
    out = []
    for v in _pages(f"{GRAPH}/{env('FB_PAGE_ID')}/video_reels", fields="id,description,created_time", limit=100):
        if not (v.get("description") or "").startswith(prefix):
            continue
        try:
            views = _first_value(_get(f"{GRAPH}/{v['id']}/video_insights", metric="blue_reels_play_count"))
        except RuntimeError:
            views = 0
        e = _get(f"{GRAPH}/{v['id']}", fields="likes.summary(true).limit(0),comments.summary(true).limit(0)")
        eng = sum(((e.get(k) or {}).get("summary") or {}).get("total_count", 0) for k in ("likes", "comments"))
        out.append({"id": v["id"], "views": views, "engagement": eng, "created": v.get("created_time")})
    return out


def instagram_copies(prefix: str) -> list[dict]:
    out = []
    for m in _pages(f"{GRAPH}/{env('IG_USER_ID')}/media", fields="id,caption,timestamp,like_count,comments_count,"
                    "media_product_type", limit=100):
        if m.get("media_product_type") != "REELS" or not (m.get("caption") or "").startswith(prefix):
            continue
        try:
            views = _first_value(_get(f"{GRAPH}/{m['id']}/insights", metric="views"))
        except RuntimeError:
            views = 0
        out.append({"id": m["id"], "views": views, "engagement": m.get("like_count", 0) + m.get("comments_count", 0),
                    "created": m.get("timestamp")})
    return out


def pick(copies: list[dict]) -> tuple[dict | None, list[dict]]:
    """Strongest copy first: views, then engagement, then the oldest (the original publish)."""
    if not copies:
        return None, []
    ranked = sorted(copies, key=lambda c: (-c["views"], -c["engagement"], c["created"] or ""))
    return ranked[0], ranked[1:]


def run(prefix: str, apply: bool) -> dict:
    result = {}
    for platform, lister in (("facebook", facebook_copies), ("instagram", instagram_copies)):
        keep, drop = pick(lister(prefix))
        safe("dedupe_keep", platform=platform, id=keep and keep["id"], count=keep and keep["views"],
             status=f"copies={1 + len(drop) if keep else 0} drop={len(drop)}")
        deleted = 0
        for c in drop:
            if not apply:
                continue
            r = requests.delete(f"{GRAPH}/{c['id']}", params={"access_token": page_token()}, timeout=60)
            ok = r.status_code < 400 and r.json().get("success", False)
            deleted += ok
            if not ok:
                safe("dedupe_delete_failed", platform=platform, id=c["id"], http=r.status_code,
                     reason=f"code_{(r.json().get('error') or {}).get('code')}")
        safe("dedupe_done", platform=platform, count=deleted, status="applied" if apply else "dry_run")
        result[platform] = {"keep": keep and keep["id"], "drop": [c["id"] for c in drop], "deleted": deleted}
    return result
