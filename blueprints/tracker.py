import json
from datetime import date, datetime, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user, login_required, logout_user
from io import BytesIO

from app.cycle import (
    FLOWS,
    HOME_CHIPS,
    MOODS,
    REMINDER_KINDS,
    SYMPTOMS,
    default_reminders,
    log_for,
    mark_month,
    month_matrix,
    open_period,
    progress_dots,
    reminder_preview,
    shift_month,
    snapshot,
)
from app.extensions import db
from app.forms import DeleteAccountForm, ProfileForm
from app.humanize import data_amigavel
from app.models import Article, DailyLog, PasswordReset, Period, Reminder, User
from app.security import clean_html, safe_next
from app.timeutil import local_today

bp = Blueprint("tracker", __name__)


def _profile():
    return current_user.cycle


def _periods():
    return Period.query.filter_by(user_id=current_user.id).all()


def _snap():
    return snapshot(_profile(), _periods(), local_today())


@bp.before_request
def guard_app():
    if request.endpoint in (None, "static"):
        return None
    if not current_user.is_authenticated:
        return None
    if current_user.is_staff:
        return redirect(url_for("admin.dashboard"))
    if current_user.pin_enabled and not session.get("pin_ok"):
        if request.endpoint not in ("tracker.pin_unlock", "auth.logout"):
            return redirect(url_for("tracker.pin_unlock", next=request.path))
    needs = current_user.cycle is None or not current_user.cycle.onboarding_done
    allowed = {"tracker.pin_unlock", "auth.logout"}
    if needs and request.endpoint not in allowed and not (request.endpoint or "").startswith("onboarding."):
        return redirect(url_for("onboarding.step1"))
    return None


@bp.route("/inicio", methods=["GET"])
@login_required
def home():
    snap = _snap()
    today = local_today()
    row = DailyLog.query.filter_by(user_id=current_user.id, log_date=today).first()
    selected = row.symptoms if row else []
    article = (
        Article.query.filter_by(status="published")
        .order_by(Article.read_count.desc())
        .first()
    )
    marks = mark_month(_profile(), _periods(), today.year, today.month, today)
    return render_template(
        "tracker/home.html",
        snap=snap,
        dots=progress_dots(snap) if snap else [],
        today_label=data_amigavel(today),
        chips=HOME_CHIPS,
        selected=selected,
        article=article,
        weeks=month_matrix(today.year, today.month, marks, today),
    )


@bp.route("/inicio/sintoma", methods=["POST"])
@login_required
def toggle_symptom():
    name = (request.form.get("sintoma") or "").strip()
    if name not in HOME_CHIPS:
        abort(400)
    row = log_for(current_user.id, local_today())
    current = row.symptoms
    if name in current:
        current = [item for item in current if item != name]
    else:
        current.append(name)
    row.symptoms = current
    if name in ("Calma", "Irritada") and name in row.symptoms:
        row.mood = name
    db.session.add(row)
    db.session.commit()
    return redirect(url_for("tracker.home"))


@bp.route("/calendario")
@login_required
def calendar():
    today = local_today()
    year = int(request.args.get("ano", today.year))
    month = int(request.args.get("mes", today.month))
    if month < 1 or month > 12:
        abort(404)
    marks = mark_month(_profile(), _periods(), year, month, today)
    prev_y, prev_m = shift_month(year, month, -1)
    next_y, next_m = shift_month(year, month, 1)
    return render_template(
        "tracker/calendar.html",
        weeks=month_matrix(year, month, marks, today),
        year=year,
        month=month,
        prev_year=prev_y,
        prev_month=prev_m,
        next_year=next_y,
        next_month=next_m,
        snap=_snap(),
    )


@bp.route("/registrar", methods=["GET", "POST"])
@login_required
def log():
    today = local_today()
    raw = request.values.get("data") or today.isoformat()
    try:
        chosen = date.fromisoformat(raw)
    except ValueError:
        chosen = today
    if chosen > today:
        chosen = today
    current = open_period(current_user.id)
    row = log_for(current_user.id, chosen)
    if request.method == "POST":
        action = request.form.get("acao")
        if action == "inicio":
            if current is not None:
                flash("Já existe uma menstruação em andamento.", "error")
            else:
                try:
                    start = date.fromisoformat(request.form.get("inicio_data") or chosen.isoformat())
                except ValueError:
                    start = chosen
                if start > today:
                    flash("A data de início precisa ser hoje ou um dia anterior.", "error")
                else:
                    db.session.add(Period(user_id=current_user.id, start_date=start))
                    if current_user.cycle:
                        current_user.cycle.last_period_start = start
                    db.session.commit()
                    flash("Início da menstruação registrado.", "success")
            return redirect(url_for("tracker.log", data=chosen.isoformat()))
        if action == "fim":
            if current is None:
                flash("Não há menstruação em andamento.", "error")
            else:
                try:
                    end = date.fromisoformat(request.form.get("fim_data") or today.isoformat())
                except ValueError:
                    end = today
                if end < current.start_date or end > today:
                    flash("Confira a data de término.", "error")
                else:
                    current.end_date = end
                    db.session.commit()
                    flash("Término registrado.", "success")
            return redirect(url_for("tracker.log", data=chosen.isoformat()))
        flow = request.form.get("flow") or ""
        mood = request.form.get("mood") or ""
        picked = [item for item in request.form.getlist("sintomas") if item in SYMPTOMS or item in HOME_CHIPS]
        if flow and flow not in {key for key, _label in FLOWS}:
            abort(400)
        if mood and mood not in MOODS:
            abort(400)
        row.flow = flow or None
        row.mood = mood or None
        row.symptoms = picked
        db.session.add(row)
        db.session.commit()
        flash("Registro do dia salvo.", "success")
        return redirect(url_for("tracker.log", data=chosen.isoformat()))
    return render_template(
        "tracker/log.html",
        chosen=chosen,
        row=row,
        period=current,
        flows=FLOWS,
        moods=MOODS,
        symptoms=SYMPTOMS,
        today=today,
    )


@bp.route("/conteudo")
@login_required
def articles():
    items = Article.query.filter_by(status="published").order_by(Article.published_at.desc()).all()
    return render_template("tracker/articles.html", articles=items)


@bp.route("/conteudo/<slug>")
@login_required
def article(slug):
    item = Article.query.filter_by(slug=slug, status="published").first()
    if item is None:
        abort(404)
    item.read_count = (item.read_count or 0) + 1
    db.session.commit()
    item.body_html = clean_html(item.body_html)
    return render_template("tracker/article.html", article=item)


@bp.route("/perfil")
@login_required
def profile():
    return render_template("tracker/profile.html", snap=_snap())


@bp.route("/perfil/editar", methods=["GET", "POST"])
@login_required
def profile_edit():
    form = ProfileForm(
        data={
            "name": current_user.name,
            "email": current_user.email,
            "birth_date": current_user.birth_date.strftime("%d/%m/%Y") if current_user.birth_date else "",
        }
    )
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        taken = User.query.filter(User.email == email, User.id != current_user.id).first()
        if taken:
            flash("Não foi possível usar este e-mail.", "error")
        else:
            current_user.name = form.name.data.strip()
            current_user.email = email
            raw = (form.birth_date.data or "").strip()
            if raw:
                try:
                    current_user.birth_date = datetime.strptime(raw, "%d/%m/%Y").date()
                except ValueError:
                    flash("Use a data no formato dd/mm/aaaa.", "error")
                    return render_template("tracker/profile_edit.html", form=form)
            else:
                current_user.birth_date = None
            db.session.commit()
            flash("Perfil atualizado.", "success")
            return redirect(url_for("tracker.profile"))
    return render_template("tracker/profile_edit.html", form=form)


@bp.route("/configuracoes", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        action = request.form.get("acao")
        if action == "icone":
            current_user.discreet_icon = request.form.get("discreet_icon") == "1"
        elif action == "avisos":
            current_user.discreet_notifications = request.form.get("discreet_notifications") == "1"
        elif action == "pin-off":
            current_user.pin_enabled = False
            current_user.pin_hash = None
            session["pin_ok"] = True
        db.session.commit()
        return redirect(url_for("tracker.settings"))
    return render_template("tracker/settings.html")


@bp.route("/configuracoes/pin", methods=["GET", "POST"])
@login_required
def pin_create():
    error = None
    if request.method == "POST":
        first = (request.form.get("pin") or "").strip()
        second = (request.form.get("confirm") or "").strip()
        if len(first) != 4 or not first.isdigit() or first != second:
            error = "Use o mesmo PIN de 4 dígitos nos dois campos."
        else:
            current_user.set_pin(first)
            db.session.commit()
            session["pin_ok"] = True
            flash("Bloqueio com PIN ativado.", "success")
            return redirect(url_for("tracker.settings"))
    return render_template("tracker/pin_create.html", error=error)


@bp.route("/bloqueio", methods=["GET", "POST"])
@login_required
def pin_unlock():
    if not current_user.pin_enabled:
        return redirect(url_for("tracker.home"))
    error = None
    if request.method == "POST":
        pin = (request.form.get("pin") or "").strip()
        attempts = session.get("pin_attempts", 0)
        if attempts >= 5:
            error = "Muitas tentativas. Saia da conta e entre de novo."
        elif current_user.check_pin(pin):
            session["pin_ok"] = True
            session["pin_attempts"] = 0
            return redirect(safe_next(request.args.get("next"), url_for("tracker.home")))
        else:
            session["pin_attempts"] = attempts + 1
            error = "PIN incorreto."
    return render_template("tracker/pin_unlock.html", error=error)


@bp.route("/lembretes", methods=["GET", "POST"])
@login_required
def reminders():
    pending = default_reminders(current_user.id)
    for row in pending:
        db.session.add(row)
    if pending:
        db.session.commit()
    rows = Reminder.query.filter_by(user_id=current_user.id).order_by(Reminder.id).all()
    if request.method == "POST":
        enabled_ids = set(request.form.getlist("enabled"))
        for row in rows:
            row.enabled = str(row.id) in enabled_ids
            clock = request.form.get(f"hora_{row.id}", "09:00")
            try:
                hour, minute = clock.split(":")
                row.hour = max(0, min(23, int(hour)))
                row.minute = max(0, min(59, int(minute)))
            except ValueError:
                pass
        db.session.commit()
        flash("Lembretes atualizados.", "success")
        return redirect(url_for("tracker.reminders"))
    labels = {kind: (label, help_text) for kind, label, help_text in REMINDER_KINDS}
    snap = _snap()
    return render_template(
        "tracker/reminders.html",
        rows=rows,
        labels=labels,
        snap=snap,
        preview=lambda kind: reminder_preview(kind, snap, current_user.discreet_notifications),
    )


@bp.route("/exportar")
@login_required
def export_data():
    payload = {
        "perfil": {
            "nome": current_user.name,
            "email": current_user.email,
            "nascimento": current_user.birth_date.isoformat() if current_user.birth_date else None,
        },
        "ciclo": None
        if current_user.cycle is None
        else {
            "inicio_referencia": current_user.cycle.last_period_start.isoformat()
            if current_user.cycle.last_period_start
            else None,
            "duracao_ciclo": current_user.cycle.cycle_length,
            "duracao_menstruacao": current_user.cycle.period_length,
            "irregular": current_user.cycle.irregular,
        },
        "periodos": [
            {
                "inicio": item.start_date.isoformat(),
                "fim": item.end_date.isoformat() if item.end_date else None,
            }
            for item in _periods()
        ],
        "registros": [
            {
                "data": item.log_date.isoformat(),
                "fluxo": item.flow,
                "humor": item.mood,
                "sintomas": item.symptoms,
            }
            for item in DailyLog.query.filter_by(user_id=current_user.id).all()
        ],
        "lembretes": [
            {"tipo": item.kind, "ativo": item.enabled, "hora": f"{item.hour:02d}:{item.minute:02d}"}
            for item in Reminder.query.filter_by(user_id=current_user.id).all()
        ],
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    buffer = BytesIO(raw)
    buffer.seek(0)
    return send_file(
        buffer,
        mimetype="application/json",
        as_attachment=True,
        download_name="iris-meus-dados.json",
    )


@bp.route("/conta/excluir", methods=["GET", "POST"])
@login_required
def delete_account():
    form = DeleteAccountForm()
    if form.validate_on_submit():
        if form.confirm.data.strip().upper() != "EXCLUIR":
            flash("Digite EXCLUIR para confirmar.", "error")
            return render_template("tracker/delete_account.html", form=form)
        user_id = current_user.id
        logout_user()
        session.clear()
        user = db.session.get(User, user_id)
        if user is not None and user.role == "app":
            PasswordReset.query.filter_by(user_id=user.id).delete()
            db.session.delete(user)
            db.session.commit()
        flash("Conta e dados apagados deste protótipo.", "info")
        return redirect(url_for("main.landing"))
    return render_template("tracker/delete_account.html", form=form)
