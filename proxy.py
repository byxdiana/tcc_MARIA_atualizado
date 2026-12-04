"""IP real e esquema HTTPS só quando o peer é o proxy (nginx na frente do Gunicorn)."""

import ipaddress
import re

from flask import current_app, request

_HOST_RE = re.compile(r"\A([a-z0-9.-]+|\[[a-f0-9:]+\])(:\d{1,5})?\Z", re.IGNORECASE)


def _normalize_ip(value: str) -> str | None:
    candidate = (value or "").strip().strip('"')
    if not candidate:
        return None
    if candidate.startswith("[") and "]" in candidate:
        candidate = candidate[1 : candidate.index("]")]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def trusted_proxy_set(config: dict) -> set[str]:
    raw = config.get("TRUSTED_PROXIES", ["127.0.0.1", "::1"])
    if isinstance(raw, str):
        raw = raw.split(",")
    found: set[str] = set()
    for item in raw:
        ip = _normalize_ip(str(item))
        if ip:
            found.add(ip)
    return found


def _header_ips(header: str) -> list[str]:
    found = []
    for piece in (header or "").split(","):
        ip = _normalize_ip(piece)
        if ip:
            found.append(ip)
    return found


def client_ip() -> str:
    """IP da pessoa, não o do nginx.

    CF-Connecting-IP e X-Forwarded-For só valem se o socket for de um proxy
    confiável. Fora isso, um cliente qualquer não consegue escolher a chave
    do limite de login.
    """
    peer = _normalize_ip(request.remote_addr or "") or ""
    trusted = trusted_proxy_set(current_app.config)
    if peer not in trusted:
        return peer or "unknown"
    forwarded = _header_ips(request.headers.get("CF-Connecting-IP", ""))
    if forwarded:
        return forwarded[0]
    for ip in reversed(_header_ips(request.headers.get("X-Forwarded-For", ""))):
        if ip not in trusted:
            return ip
    return peer or "unknown"


def _last_token(header: str) -> str:
    parts = [part.strip() for part in (header or "").split(",") if part.strip()]
    return parts[-1] if parts else ""


def _safe_host(host: str) -> bool:
    return bool(host) and bool(_HOST_RE.match(host)) and "\\" not in host


def apply_forwarded_headers(environ: dict, config: dict) -> None:
    """Ajusta esquema e host para o CSRF enxergar https atrás do proxy."""
    peer = _normalize_ip(environ.get("REMOTE_ADDR", "") or "") or ""
    if peer not in trusted_proxy_set(config):
        return
    proto = _last_token(environ.get("HTTP_X_FORWARDED_PROTO", "")).lower()
    if proto in {"http", "https"}:
        environ["wsgi.url_scheme"] = proto
    host = _last_token(environ.get("HTTP_X_FORWARDED_HOST", ""))
    if _safe_host(host):
        environ["HTTP_HOST"] = host


class TrustedProxyMiddleware:
    def __init__(self, wsgi_app, flask_app):
        self.wsgi_app = wsgi_app
        self.flask_app = flask_app

    def __call__(self, environ, start_response):
        apply_forwarded_headers(environ, self.flask_app.config)
        return self.wsgi_app(environ, start_response)
