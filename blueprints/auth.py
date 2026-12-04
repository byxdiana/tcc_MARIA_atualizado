import secrets
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db, limiter
from app.forms import ForgotForm, LoginForm, ResetForm, SignupForm
from app.models import OutboxMail, PasswordReset, User
from app.security import (
    audit,
    clear_failures,
    is_locked,
    register_failure,
    token_hash,
)

bp = Blueprint("auth", __name__)


def _render_login(form):
    demo_account = None
    if current_app.config.get("SHOW_RESET_LINK"):
        from app.seed import DEMO_APP_EMAIL, DEMO_PASSWORD_APP

        demo_account = {"email": DEMO_APP_EMAIL, "password": DEMO_PASSWORD_APP}
    return render_template("auth/login.html", form=form, demo_account=demo_account)


def _queue_reset(user: User) -> None:
    token = secrets.token_urlsafe(32)
    db.session.add(
        PasswordReset(
            user_id=user.id,
            token_hash=token_hash(token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
    )
    link = url_for("auth.reset", token=token)
    db.session.add(
        OutboxMail(
            recipient=user.email,
            subject="Redefinir senha — Iris",
            body=f"Crie uma nova senha em {link}. O link expira em 1 hora.",
        )
    )
    if current_app.config.get("SHOW_RESET_LINK"):
        session["dev_reset_link"] = link
    else:
        session.pop("dev_reset_link", None)


def _can_resend() -> bool:
    raw = session.get("reset_next_at")
    if not raw:
        return True
    try:
        return datetime.fromisoformat(raw) <= datetime.now(timezone.utc)
    except ValueError:
        return True


@bp.route("/criar-conta", methods=["GET", "POST"])
@limiter.limit("8 per minute", methods=["POST"])
def signup():
    if current_user.is_authenticated and not current_user.is_staff:
        return redirect(url_for("tracker.home"))
    form = SignupForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            flash("Não foi possível criar a conta com estes dados.", "error")
            return render_template("auth/signup.html", form=form)
        user = User(name=form.name.data.strip(), email=email, role="app", discreet_notifications=True)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        session["pin_ok"] = True
        return redirect(url_for("onboarding.step1"))
    return render_template("auth/signup.html", form=form)


@bp.route("/entrar", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated and not current_user.is_staff:
        return redirect(url_for("tracker.home"))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user is None or user.is_staff or not user.is_active:
            flash("E-mail ou senha incorretos.", "error")
            return _render_login(form)
        if is_locked(user):
            flash("Muitas tentativas. Tente novamente em alguns minutos.", "error")
            return _render_login(form)
        if not user.check_password(form.password.data):
            register_failure(user)
            db.session.commit()
            if is_locked(user):
                flash("Muitas tentativas. Tente novamente em alguns minutos.", "error")
            else:
                flash("E-mail ou senha incorretos.", "error")
            return _render_login(form)
        clear_failures(user)
        user.last_login_at = datetime.now(timezone.utc)
        db.session.commit()
        login_user(user)
        session.pop("pin_ok", None)
        if user.pin_enabled:
            return redirect(url_for("tracker.pin_unlock"))
        if not user.cycle or not user.cycle.onboarding_done:
            return redirect(url_for("onboarding.step1"))
        return redirect(url_for("tracker.home"))
    return _render_login(form)


@bp.route("/recuperar-senha", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot():
    form = ForgotForm()
    if form.validate_on_submit():
        if not _can_resend():
            flash("Espere um instante para reenviar.", "info")
            return redirect(url_for("auth.forgot_sent"))
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email, role="app", is_active=True).first()
        if user is not None:
            _queue_reset(user)
            db.session.commit()
        session["reset_next_at"] = (datetime.now(timezone.utc) + timedelta(seconds=45)).isoformat()
        session["reset_email_hint"] = "Enviamos as instruções se a conta existir."
        return redirect(url_for("auth.forgot_sent"))
    return render_template("auth/forgot.html", form=form, staff=False)


@bp.route("/recuperar-senha/enviado")
def forgot_sent():
    return render_template(
        "auth/forgot_sent.html",
        dev_link=session.get("dev_reset_link") if current_app.config.get("SHOW_RESET_LINK") else None,
        staff=False,
    )


@bp.route("/recuperar-senha/<token>", methods=["GET", "POST"])
def reset(token):
    digest = token_hash(token)
    row = PasswordReset.query.filter_by(token_hash=digest, used=False).first()
    valid = row is not None and row.expires_at.replace(tzinfo=row.expires_at.tzinfo or timezone.utc) > datetime.now(timezone.utc)
    if row is not None and row.expires_at.tzinfo is None:
        valid = row.expires_at.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc)
    form = ResetForm()
    if not valid:
        flash("Este link expirou. Peça outro.", "error")
        return redirect(url_for("auth.forgot"))
    if form.validate_on_submit():
        user = db.session.get(User, row.user_id)
        if user is None or not user.is_active:
            flash("Não foi possível redefinir a senha.", "error")
            return redirect(url_for("auth.forgot"))
        user.set_password(form.password.data)
        clear_failures(user)
        row.used = True
        db.session.commit()
        session.pop("dev_reset_link", None)
        flash("Senha atualizada. Entre com a nova senha.", "success")
        if user.is_staff:
            return redirect(url_for("admin.login"))
        return redirect(url_for("auth.login"))
    return render_template("auth/reset.html", form=form)


@bp.route("/sair", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()
    flash("Você saiu da conta.", "info")
    return redirect(url_for("main.landing"))
