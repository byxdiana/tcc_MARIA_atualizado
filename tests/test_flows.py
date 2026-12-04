import logging
import re
from datetime import datetime, timedelta, timezone

import pyotp

from app.extensions import db
from app.models import AuditLog, DailyLog, OutboxMail, Period, User
from app.seed import (
    DEMO_ADMIN_EMAIL,
    DEMO_ADMIN_TOTP,
    DEMO_APP_EMAIL,
    DEMO_EDITOR_EMAIL,
    DEMO_EDITOR_TOTP,
    DEMO_PASSWORD_ADMIN,
    DEMO_PASSWORD_APP,
    DEMO_PASSWORD_EDITOR,
)
from app.security import RedactingFilter
from app.timeutil import local_today


def _login(client, email=DEMO_APP_EMAIL, password=DEMO_PASSWORD_APP):
    return client.post("/entrar", data={"email": email, "password": password}, follow_redirects=True)


def _staff(client, email, password, secret):
    code = pyotp.TOTP(secret).now()
    return client.post(
        "/admin/entrar",
        data={"email": email, "password": password, "code": code},
        follow_redirects=True,
    )


def test_landing_and_public_copy(client):
    page = client.get("/")
    text = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "Seu ciclo, do seu jeito." in text
    assert "data-install-app" in text
    assert "/static/manifest.webmanifest" in text
    assert "Gratuito e sem anúncios" in text
    assert "Diana Chrisley" in text
    blog = client.get("/blog").get_data(as_text=True)
    assert "Entenda as fases do seu ciclo" in blog
    assert "Lei Maria da Penha" not in blog


def test_pwa_service_worker_is_available_at_root_scope(client):
    worker = client.get("/service-worker.js")
    assert worker.status_code == 200
    assert worker.mimetype == "application/javascript"
    assert worker.headers["Service-Worker-Allowed"] == "/"
    script = worker.get_data(as_text=True)
    assert 'requestUrl.pathname.startsWith("/static/")' in script
    assert "cache.addAll(STATIC_ASSETS)" in script


def test_signup_onboarding_and_home(client):
    created = client.post(
        "/criar-conta",
        data={
            "name": "Lia Souza",
            "email": "lia@email.com",
            "password": "senha-segura",
            "confirm": "senha-segura",
        },
        follow_redirects=True,
    )
    assert "Quando começou sua última menstruação?" in created.get_data(as_text=True)
    past = local_today() - timedelta(days=10)
    step = client.post(
        "/comecar",
        data={"ano": past.year, "mes": past.month, "dia": past.day},
        follow_redirects=True,
    )
    assert "Quando dura seu ciclo?" in step.get_data(as_text=True)
    done = client.post(
        "/comecar/ciclo",
        data={"salvar": "1", "cycle_length": "28", "period_length": "5"},
        follow_redirects=True,
    )
    assert "Olá, Lia" in done.get_data(as_text=True)


def test_login_lockout_and_home_cycle(client):
    response = None
    for _ in range(5):
        response = client.post("/entrar", data={"email": DEMO_APP_EMAIL, "password": "errada"})
    assert "Muitas tentativas" in response.get_data(as_text=True)
    user = User.query.filter_by(email=DEMO_APP_EMAIL).one()
    user.failed_logins = 0
    user.locked_until = None
    db.session.commit()
    home = _login(client)
    text = home.get_data(as_text=True)
    assert "Dia 8" in text
    assert "Fase folicular" in text
    assert 'data-longpress="/bem-estar"' in text
    assert "Autocuidado" in text
    assert "article-illustration.svg" in text
    assert "self-care-illustration.svg" in text
    assert "chip-icon" in text


def test_calendar_period_symptoms_and_reminders(client):
    _login(client)
    today = local_today()
    start = today - timedelta(days=7)
    calendar = client.get(f"/calendario?ano={start.year}&mes={start.month}")
    assert b"is-period" in calendar.data
    logged = client.post("/registrar", data={"acao": "inicio", "inicio_data": today.isoformat()}, follow_redirects=True)
    assert "em andamento" in logged.get_data(as_text=True).lower() or "Em andamento" in logged.get_data(as_text=True)
    saved = client.post(
        "/registrar",
        data={"acao": "salvar", "data": today.isoformat(), "flow": "leve", "mood": "Calma", "sintomas": "Cólica"},
        follow_redirects=True,
    )
    assert "Registro do dia salvo" in saved.get_data(as_text=True)
    client.post("/inicio/sintoma", data={"sintoma": "Cansaço"})
    home = client.get("/inicio")
    assert "is-on" in home.get_data(as_text=True)
    reminders = client.get("/lembretes")
    assert "Menstruação próxima" in reminders.get_data(as_text=True)
    client.post("/lembretes", data={"enabled": []})
    with client.application.app_context():
        from app.models import Reminder

        assert Reminder.query.filter_by(enabled=True).count() == 0


def test_password_reset_roundtrip(client, app):
    client.post("/recuperar-senha", data={"email": DEMO_APP_EMAIL}, follow_redirects=True)
    with app.app_context():
        mail = OutboxMail.query.order_by(OutboxMail.id.desc()).one()
        token = re.search(r"/recuperar-senha/([A-Za-z0-9_\-]+)", mail.body).group(1)
    reset = client.post(
        f"/recuperar-senha/{token}",
        data={"password": "nova-senha-123", "confirm": "nova-senha-123"},
        follow_redirects=True,
    )
    assert "Senha atualizada" in reset.get_data(as_text=True)
    again = client.post(
        "/entrar",
        data={"email": DEMO_APP_EMAIL, "password": "nova-senha-123"},
        follow_redirects=True,
    )
    assert "Olá, Maria" in again.get_data(as_text=True)


def test_seed_demo_accounts_are_shown_only_when_enabled(client):
    app_login = client.get("/entrar").get_data(as_text=True)
    assert DEMO_APP_EMAIL in app_login
    assert DEMO_PASSWORD_APP in app_login

    admin_login = client.get("/admin/entrar").get_data(as_text=True)
    assert DEMO_ADMIN_EMAIL in admin_login
    assert DEMO_EDITOR_EMAIL in admin_login
    assert "Código 2FA atual" in admin_login

    client.application.config["SHOW_RESET_LINK"] = False
    hidden_app_login = client.get("/entrar").get_data(as_text=True)
    hidden_admin_login = client.get("/admin/entrar").get_data(as_text=True)
    assert DEMO_PASSWORD_APP not in hidden_app_login
    assert DEMO_ADMIN_EMAIL not in hidden_admin_login


def test_support_area_quick_exit_and_resources(client):
    _login(client)
    home = client.get("/inicio").get_data(as_text=True)
    assert '<form method="dialog">' in home
    css = client.get("/static/css/iris.css").get_data(as_text=True)
    assert ".emergency-dialog[open] { display: grid;" in css
    home = client.get("/inicio").get_data(as_text=True)
    assert "data-emergency-trigger" in home
    assert "data-emergency-dialog" in home
    assert "Nenhum contato real está configurado" in home
    assert 'accept="image/*,audio/*,video/*"' in home
    pages = [
        "/bem-estar",
        "/bem-estar/conversar",
        "/bem-estar/locais",
        "/bem-estar/medidas",
        "/bem-estar/educacao",
        "/bem-estar/ligar",
        "/bem-estar/documentos",
        "/bem-estar/ajuda-rapida",
    ]
    for path in pages:
        body = client.get(path).get_data(as_text=True).lower()
        assert "sair rápido" in body
        assert "denúncia" not in body
        assert "denuncia" not in body
    chat = client.get("/bem-estar/conversar").get_data(as_text=True)
    assert "sem outras usuárias conectadas" in chat
    assert "Abuso psicológico" in chat
    assert "Violência sexual" in chat
    places = client.get("/bem-estar/locais").get_data(as_text=True)
    assert "Casa da Mulher Brasileira" in places
    assert "data-lat" in places
    assert "24 horas" in places
    assert "user_lat" not in places
    measures = client.get("/bem-estar/medidas").get_data(as_text=True)
    assert "Maria da Penha" in measures
    detail = client.get("/bem-estar/medidas/1").get_data(as_text=True)
    assert "planalto.gov.br" in detail
    education = client.get("/bem-estar/educacao").get_data(as_text=True)
    assert "violência" in education.lower()
    content = client.get("/conteudo").get_data(as_text=True)
    assert "Lei Maria da Penha" not in content
    left = client.post("/bem-estar/sair")
    assert left.status_code == 302
    assert left.headers["Location"].endswith("/inicio")
    assert "no-store" in left.headers["Cache-Control"]
    script = client.get("/static/js/iris.js").get_data(as_text=True)
    assert "Escape" in script
    assert "geolocation" in script


def test_pin_export_and_delete(client, app):
    _login(client)
    created = client.post("/configuracoes/pin", data={"pin": "1234", "confirm": "1234"}, follow_redirects=True)
    assert "Bloqueio com PIN ativado" in created.get_data(as_text=True)
    with client.session_transaction() as bag:
        bag.pop("pin_ok", None)
    blocked = client.get("/inicio")
    assert blocked.status_code == 302
    assert "/bloqueio" in blocked.headers["Location"]
    opened = client.post("/bloqueio", data={"pin": "1234"}, follow_redirects=True)
    assert "Olá, Maria" in opened.get_data(as_text=True)
    exported = client.get("/exportar")
    assert exported.mimetype == "application/json"
    payload = exported.get_data(as_text=True)
    assert DEMO_APP_EMAIL in payload
    assert "iris-admin" not in payload
    removed = client.post("/conta/excluir", data={"confirm": "EXCLUIR"}, follow_redirects=True)
    assert removed.status_code == 200
    with app.app_context():
        assert User.query.filter_by(email=DEMO_APP_EMAIL).first() is None
        assert DailyLog.query.count() == 0


def test_admin_totp_roles_crud_and_lgpd(client, app):
    denied = client.post(
        "/admin/entrar",
        data={"email": DEMO_ADMIN_EMAIL, "password": DEMO_PASSWORD_ADMIN, "code": "000000"},
    )
    assert "Não foi possível entrar" in denied.get_data(as_text=True)
    panel = _staff(client, DEMO_ADMIN_EMAIL, DEMO_PASSWORD_ADMIN, DEMO_ADMIN_TOTP)
    text = panel.get_data(as_text=True)
    assert "Usuárias ativas" in text
    assert "12.480" in text
    assert "Grupo pequeno" not in text
    assert "LGPD" in text
    users = client.get("/admin/usuarios").get_data(as_text=True)
    assert DEMO_ADMIN_EMAIL in users
    assert DEMO_APP_EMAIL not in users
    client.post("/sair")
    editor = _staff(client, DEMO_EDITOR_EMAIL, DEMO_PASSWORD_EDITOR, DEMO_EDITOR_TOTP)
    assert "Dashboard" in editor.get_data(as_text=True)
    forbidden = client.get("/admin/usuarios")
    assert forbidden.status_code == 403
    created = client.post(
        "/admin/artigos/novo",
        data={
            "title": "Ferro e menstruação",
            "category": "Ciclo",
            "tags": "ferro",
            "cover_alt": "Capa lilás do artigo sobre ferro",
            "cover_style": "lilac",
            "body_html": "<p>Inclua alimentos com ferro quando o fluxo é intenso.</p><script>alert(1)</script>",
            "acao": "publish",
        },
        follow_redirects=True,
    )
    assert "Artigo publicado" in created.get_data(as_text=True)
    assert "<script>" not in created.get_data(as_text=True)
    client.post("/admin/sair")
    _login(client)
    library = client.get("/conteudo").get_data(as_text=True)
    assert "Ferro e menstruação" in library
    _login_out = client.post("/sair")
    _staff(client, DEMO_ADMIN_EMAIL, DEMO_PASSWORD_ADMIN, DEMO_ADMIN_TOTP)
    with app.app_context():
        notes = " ".join(row.summary + row.action for row in AuditLog.query.all())
    assert "Cólica" not in notes
    assert "artigo.publicado" in notes


def test_admin_idle_timeout(client):
    _staff(client, DEMO_ADMIN_EMAIL, DEMO_PASSWORD_ADMIN, DEMO_ADMIN_TOTP)
    with client.session_transaction() as bag:
        bag["admin_last_seen"] = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()
    expired = client.get("/admin/", follow_redirects=True)
    assert "Entrar no painel" in expired.get_data(as_text=True)
    assert "expirou" in expired.get_data(as_text=True)


def test_security_config_and_log_redaction():
    from app.config import ProductionConfig, TestingConfig

    assert TestingConfig.WTF_CSRF_ENABLED is False
    assert ProductionConfig.WTF_CSRF_ENABLED is True
    record = logging.LogRecord("werkzeug", logging.INFO, "x", 1, "GET /bem-estar/locais", (), None)
    assert RedactingFilter().filter(record)
    assert "bem-estar" not in record.getMessage()


def test_open_period_closes(client, app):
    _login(client)
    today = local_today()
    client.post("/registrar", data={"acao": "inicio", "inicio_data": today.isoformat()})
    client.post("/registrar", data={"acao": "fim", "fim_data": today.isoformat()})
    with app.app_context():
        period = Period.query.order_by(Period.id.desc()).first()
        assert period.end_date == today
