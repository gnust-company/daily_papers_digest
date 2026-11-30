from datetime import date

from fastapi.testclient import TestClient

from app.domain.models import RunTrigger, Tag
from app.main import create_app

from .conftest import GOOD_HTML, paper


def test_end_to_end_over_http(env):
    c, src, _ = env
    with c.jobs._uow() as uow:
        uow.tags.add(Tag("Agents"))
        uow.tags.add(Tag("Benchmark"))
        uow.commit()
    app = create_app(c, start_scheduler=False)
    with TestClient(app) as http:
        # admin: auth + CSRF header required
        assert http.get("/api/admin/me").status_code == 401
        assert http.post("/api/admin/login", json={"password": "nope"}).status_code == 401
        r = http.post("/api/admin/login", json={"password": "correct horse"})
        A = {"Authorization": f"Bearer {r.json()['token']}"}
        assert http.get("/api/admin/me", headers={"Authorization": "Bearer dpa_forged"}).status_code == 401
        assert http.get("/api/admin/me", headers=A).status_code == 200
        assert http.post("/api/admin/workers", json={"name": "box"}, headers=A).status_code == 403
        A = {**A, "X-DP-Admin": "1"}
        r = http.post("/api/admin/workers", json={"name": "box"}, headers=A)
        wtoken = r.json()["token"]
        W = {"Authorization": f"Bearer {wtoken}"}

        src.days[date(2026, 11, 28)] = [paper("2611.00001", 50)]
        c.digest.run_day(date(2026, 11, 28), RunTrigger.MANUAL)

        assert http.post("/api/worker/claim", headers=W).status_code == 204  # no runner reported yet
        hb = http.post("/api/worker/heartbeat", headers=W, json={"runners": {"kimi": {"installed": True, "auth_ok": True}}})
        assert hb.json()["config"]["order"][0] == "kimi"
        claim = http.post("/api/worker/claim", headers=W).json()
        assert claim["runner"] == "kimi" and "AGENTS.md" in claim["prompt"]
        J = {"Authorization": f"Bearer {claim['token']}"}
        assert http.get("/api/job/tags/search", params={"q": "agent"}, headers=J).json()[0]["name"] == "Agents"
        body = {
            "main_problem": "P" * 130,
            "main_idea": "I" * 170,
            "animation_html": GOOD_HTML,
            "animation_caption": "C" * 70,
            "main_results": "R" * 90,
            "conclusion": "K" * 70,
            "tags": ["Agents", "Benchmark"],
        }
        bad = http.post("/api/job/check", headers=J, json={**body, "tags": ["Agents"]}).json()
        assert not bad["ok"] and bad["problems"]
        assert http.post("/api/job/submit", headers=J, json=body).status_code == 200
        assert http.post("/api/job/submit", headers=J, json=body).status_code == 403  # token dies with the job

        index = http.get("/api/papers/index").json()
        assert [p["id"] for p in index] == ["2611.00001"] and index[0]["has_animation"]
        anim = http.get("/api/papers/2611.00001/animation")
        assert anim.headers["content-type"].startswith("text/plain") and anim.headers["content-security-policy"] == "sandbox"
        ov = http.get("/api/admin/overview", headers=A).json()
        assert ov["board"]["entries"][0]["status"] == "accepted"
        r = http.post("/api/admin/runs", json={"start": "2026-11-01", "end": "2026-11-03"}, headers=A)
        assert r.json()["queued"] == ["2026-11-01", "2026-11-02", "2026-11-03"]


def test_search_endpoint_and_cors_for_pages_origin(env):
    c, _, _ = env
    c.config.cors_origins = "https://gnust-company.github.io"
    app = create_app(c, start_scheduler=False)
    with TestClient(app) as http:
        r = http.get("/api/search", params={"q": "anything"}, headers={"Origin": "https://gnust-company.github.io"})
        assert r.status_code == 200 and r.json()["total"] == 0
        assert r.headers["access-control-allow-origin"] == "https://gnust-company.github.io"
        assert "access-control-allow-credentials" not in r.headers
        for origin, method, hdr in [
            ("https://evil.example", "GET", ""),
            ("https://gnust-company.github.io", "POST", ""),  # the public site may only read
            ("https://gnust-company.github.io", "GET", "authorization"),  # …and cannot send tokens
        ]:
            h = {"Origin": origin, "Access-Control-Request-Method": method}
            if hdr:
                h["Access-Control-Request-Headers"] = hdr
            pre = http.options("/api/admin/me", headers=h)
            # Browsers abort the real request unless the preflight answers 2xx.
            assert pre.status_code == 400, (origin, method, hdr)
            if origin != "https://gnust-company.github.io":
                assert "access-control-allow-origin" not in pre.headers


def test_admin_token_revoked_by_password_change(env):
    c, _, _ = env
    token = c.auth.login("admin", "correct horse")
    assert c.auth.verify(token) == "admin"
    c.auth.set_password("a brand new password")
    assert c.auth.verify(token) is None
    assert c.auth.login("admin", "correct horse") is None


def test_admin_api_can_be_switched_off(env):
    c, _, _ = env
    c.config.admin_enabled = False
    app = create_app(c, start_scheduler=False)
    with TestClient(app) as http:
        assert http.post("/api/admin/login", json={"password": "correct horse"}).status_code == 404
        assert http.get("/api/admin/me").status_code == 404
        assert http.get("/api/health").status_code == 200
        assert http.get("/api/search").status_code == 200
