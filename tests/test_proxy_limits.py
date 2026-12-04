import re

import pytest

from app import create_app
from app.extensions import db, limiter
from app.proxy import client_ip


@pytest.fixture()
def limited_app():
    application = create_app(
        "testing",
        {
            "RATELIMIT_ENABLED": True,
            "RATELIMIT_STORAGE_URI": "memory://",
        },
    )
    with application.app_context():
        db.create_all()
        limiter.reset()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def limited(limited_app):
    return limited_app.test_client()


def _login(client, ip, **extra):
    headers = {"CF-Connecting-IP": ip}
    headers.update(extra.pop("headers", {}))
    return client.post(
        "/entrar",
        data={"email": "maria@email.com", "password": "errada"},
        headers=headers,
        **extra,
    )


def test_login_limit_ignores_get_and_splits_clients(limited):
    for _ in range(8):
        page = limited.get("/entrar", headers={"CF-Connecting-IP": "203.0.113.10"})
        assert page.status_code == 200
    for _ in range(5):
        attempt = _login(limited, "203.0.113.10")
        assert attempt.status_code == 200
    blocked = _login(limited, "203.0.113.10")
    assert blocked.status_code == 429
    other = _login(limited, "203.0.113.11")
    assert other.status_code == 200


def test_spoofed_forwarded_ip_does_not_share_or_bypass_bucket(limited):
    for _ in range(5):
        assert _login(limited, "203.0.113.20").status_code == 200
    assert _login(limited, "203.0.113.20").status_code == 429
    spoofed = limited.post(
        "/entrar",
        data={"email": "maria@email.com", "password": "errada"},
        headers={"CF-Connecting-IP": "203.0.113.20", "X-Forwarded-For": "203.0.113.20"},
        environ_base={"REMOTE_ADDR": "198.51.100.8"},
    )
    assert spoofed.status_code == 200


def test_admin_login_post_is_limited_separately(limited):
    for _ in range(8):
        assert limited.get("/admin/entrar", headers={"CF-Connecting-IP": "203.0.113.30"}).status_code == 200
    for _ in range(5):
        response = limited.post(
            "/admin/entrar",
            data={"email": "ana.duarte@instituicao.org.br", "password": "errada", "code": "000000"},
            headers={"CF-Connecting-IP": "203.0.113.30"},
        )
        assert response.status_code == 200
    blocked = limited.post(
        "/admin/entrar",
        data={"email": "ana.duarte@instituicao.org.br", "password": "errada", "code": "000000"},
        headers={"CF-Connecting-IP": "203.0.113.30"},
    )
    assert blocked.status_code == 429
    user_login = _login(limited, "203.0.113.30")
    assert user_login.status_code == 200


def test_forwarded_for_walks_from_the_proxy(app):
    with app.test_request_context(
        "/entrar",
        environ_base={"REMOTE_ADDR": "127.0.0.1"},
        headers=[("X-Forwarded-For", "1.1.1.1, 203.0.113.50")],
    ):
        assert client_ip() == "203.0.113.50"
    with app.test_request_context(
        "/entrar",
        environ_base={"REMOTE_ADDR": "198.51.100.9"},
        headers=[("CF-Connecting-IP", "203.0.113.50"), ("X-Forwarded-For", "203.0.113.50")],
    ):
        assert client_ip() == "198.51.100.9"


def test_storage_uri_defaults_to_memory_and_can_be_overridden():
    application = create_app("testing", {"RATELIMIT_ENABLED": True})
    assert application.config["RATELIMIT_STORAGE_URI"] == "memory://"
    assert "memory" in type(limiter.storage).__name__.lower()
    custom = create_app(
        "testing",
        {"RATELIMIT_ENABLED": True, "RATELIMIT_STORAGE_URI": "memory://"},
    )
    assert custom.config["RATELIMIT_STORAGE_URI"] == "memory://"


def test_csrf_accepts_same_origin_https_behind_proxy(app):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    headers = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "iris.example"}
    page = client.get("/entrar", headers=headers)
    assert page.status_code == 200
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.get_data(as_text=True)).group(1)
    ok = client.post(
        "/entrar",
        data={"email": "maria@email.com", "password": "errada", "csrf_token": token},
        headers={**headers, "Referer": "https://iris.example/entrar"},
    )
    assert ok.status_code == 200
    assert "E-mail ou senha incorretos" in ok.get_data(as_text=True)
    missing = client.post(
        "/entrar",
        data={"email": "maria@email.com", "password": "errada", "csrf_token": token},
        headers=headers,
    )
    assert missing.status_code == 302
    foreign = client.post(
        "/entrar",
        data={"email": "maria@email.com", "password": "errada", "csrf_token": token},
        headers={**headers, "Referer": "https://evil.example/entrar"},
    )
    assert foreign.status_code == 302


def test_forwarded_proto_from_stranger_does_not_mark_https(app):
    @app.route("/_probe-scheme")
    def probe():
        from flask import request

        return request.scheme

    client = app.test_client()
    trusted = client.get(
        "/_probe-scheme",
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "iris.example"},
    )
    assert trusted.data == b"https"
    stranger = client.get(
        "/_probe-scheme",
        headers={"X-Forwarded-Proto": "https"},
        environ_base={"REMOTE_ADDR": "198.51.100.9"},
    )
    assert stranger.data == b"http"


def test_login_page_sends_same_origin_referrer(client):
    page = client.get("/entrar")
    assert page.headers["Referrer-Policy"] == "same-origin"
