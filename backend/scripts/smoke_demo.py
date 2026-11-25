"""Quick API smoke after seed_demo."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BASE = "http://127.0.0.1:8001/api/v1"


def req(method: str, path: str, token: str | None = None, body: dict | None = None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode(errors="replace")
        try:
            payload = json.loads(raw)
        except Exception:  # noqa: BLE001
            payload = {"error": raw[:500]}
        return exc.code, payload


def main() -> int:
    st, login = req(
        "POST",
        "/auth/login",
        body={"email": "zhang.yuhang@qq.com", "password": "careerpilot"},
    )
    assert st == 200 and login.get("data"), login
    token = login["data"]["access_token"]
    print("login OK")

    st, qq_login = req(
        "POST",
        "/auth/login/qq-email",
        body={"email": "zhang.yuhang@qq.com", "password": "careerpilot"},
    )
    assert st == 200 and qq_login.get("data"), qq_login
    print("qq-email login OK")

    st, prov = req("GET", "/auth/oauth/providers")
    print("oauth demo:", (prov.get("data") or {}).get("wechat", {}).get("demo"), (prov.get("data") or {}).get("qq", {}).get("demo"))

    st, matches = req("GET", "/matching", token=token)
    mid = matches["data"]["items"][0]["id"]
    st, detail = req("GET", f"/matching/{mid}", token=token)
    print("match detail", st, "score=", (detail.get("data") or {}).get("total_score"))
    assert st == 200, detail

    st, gaps = req("GET", f"/matching/{mid}/skill-gaps", token=token)
    print("skill-gaps", st)
    assert st == 200, gaps

    st, paths = req("GET", "/learning/paths", token=token)
    pid = paths["data"][0]["id"]
    st, path = req("GET", f"/learning/paths/{pid}", token=token)
    gap_id = (path.get("data") or {}).get("gap_analysis_id")
    print("gap_analysis_id", gap_id)
    if gap_id:
        st, gap = req("GET", f"/skills/gap-analysis/{gap_id}", token=token)
        print("gap detail", st)
        assert st == 200, gap

    st, resumes = req("GET", "/resumes", token=token)
    rid = resumes["data"][0]["id"]
    st, opts = req("GET", f"/resumes/{rid}/optimizations", token=token)
    print("opts", st, "n=", len(opts.get("data") or []))
    if opts.get("data"):
        oid = opts["data"][0]["id"]
        st, od = req("GET", f"/resumes/{rid}/optimizations/{oid}", token=token)
        print("opt detail", st)
        assert st == 200, od

    # OAuth demo redirect chain
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return None

    opener = urllib.request.build_opener(NoRedirect)

    def peek(url: str) -> tuple[int, str]:
        try:
            opener.open(url, timeout=15)
            return 200, ""
        except urllib.error.HTTPError as exc:
            return exc.code, (exc.headers.get("Location") or "")

    code, loc = peek(BASE + "/auth/oauth/wechat/start?remember=1&redirect=true")
    print("oauth start", code, loc[:100])
    assert code in (302, 303) and "code=demo" in loc
    code2, loc2 = peek(loc)
    print("oauth callback", code2, "token=" + str("token=" in loc2), loc2[:120])
    assert code2 in (302, 303) and "token=" in loc2

    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
