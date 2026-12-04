import hashlib
import logging
import re
import unicodedata
from datetime import datetime, timedelta, timezone

import bleach
from flask import request

from app.extensions import db
from app.models import AuditLog, Setting

SENSITIVE_FRAGMENTS = (
    "/bem-estar",
    "/bloqueio",
    "/exportar",
    "/conta/excluir",
    "password",
    "senha",
    "pin",
    "sintoma",
    "totp",
    "codigo",
)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage().lower()
        except Exception:
            return True
        if any(fragment in message for fragment in SENSITIVE_FRAGMENTS):
            record.msg = "evento redigido"
            record.args = ()
        return True


def configure_logging(app) -> None:
    redactor = RedactingFilter()
    app.logger.addFilter(redactor)
    logging.getLogger("werkzeug").addFilter(redactor)


def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    # same-origin: o POST do formulário envia Referer (o CSRF em https exige isso)
    # e um link para fora, como o gov.br, não leva o caminho desta página.
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "img-src 'self' data:; "
        "style-src 'self'; "
        "font-src 'self'; "
        "script-src 'self'; "
        "base-uri 'self'; "
        "form-action 'self' tel:; "
        "frame-ancestors 'none'",
    )
    path = request.path or ""
    if path.startswith("/bem-estar") or path.startswith("/admin") or path.startswith("/bloqueio"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    if path.startswith("/bem-estar") or path.startswith("/admin") or path.startswith("/inicio"):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


_ALLOWED_TAGS = ["p", "br", "strong", "em", "h2", "h3", "ul", "ol", "li", "a", "blockquote"]
_ALLOWED_ATTRS = {"a": ["href", "title", "rel", "target"]}


def clean_html(raw: str) -> str:
    cleaned = bleach.clean(
        raw or "",
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRS,
        strip=True,
    )

    def fix_href(match: re.Match) -> str:
        href = match.group(1)
        if href.startswith(("https://", "http://", "tel:", "mailto:")):
            return match.group(0)
        return 'href="#"'

    return re.sub(r'href="([^"]*)"', fix_href, cleaned)


def slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    ascii_text = normalized.encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return slug or "item"


def unique_slug(model, text: str, current_id: int | None = None) -> str:
    base = slugify(text)[:180]
    candidate = base
    suffix = 2
    while True:
        found = model.query.filter_by(slug=candidate).first()
        if found is None or found.id == current_id:
            return candidate
        candidate = f"{base}-{suffix}"
        suffix += 1


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def client_ip_hash() -> str:
    from app.proxy import client_ip

    return hashlib.sha256(client_ip().encode("utf-8")).hexdigest()[:12]


def audit(actor, action: str, entity_type: str = "", entity_id: int | None = None, summary: str = "") -> None:
    label = "equipe"
    actor_id = None
    if actor is not None and getattr(actor, "is_authenticated", False):
        actor_id = actor.id
        label = actor.short_name
    elif actor is not None and getattr(actor, "short_name", None):
        actor_id = actor.id
        label = actor.short_name
    db.session.add(
        AuditLog(
            actor_id=actor_id,
            actor_label=label,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            summary=summary[:240],
        )
    )


def get_setting(key: str, default: str) -> str:
    row = db.session.get(Setting, key)
    if row is None or row.value == "":
        return default
    return row.value


def set_setting(key: str, value: str) -> None:
    row = db.session.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=value)
        db.session.add(row)
    else:
        row.value = value


def min_group() -> int:
    try:
        return max(2, int(get_setting("min_group", "20")))
    except ValueError:
        return 20


def session_timeout_minutes() -> int:
    try:
        return max(5, int(get_setting("session_timeout_min", "15")))
    except ValueError:
        return 15


def aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def is_locked(user) -> bool:
    if not user.locked_until:
        return False
    return aware(user.locked_until) > datetime.now(timezone.utc)


def register_failure(user) -> None:
    user.failed_logins = (user.failed_logins or 0) + 1
    if user.failed_logins >= 5:
        user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=10)


def clear_failures(user) -> None:
    user.failed_logins = 0
    user.locked_until = None


def safe_next(target: str | None, fallback: str) -> str:
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return fallback


def read_minutes(html: str) -> int:
    text = bleach.clean(html or "", tags=[], strip=True)
    words = len(text.split())
    return max(1, round(words / 180) or 1)
