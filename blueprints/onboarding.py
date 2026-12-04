from datetime import date, timedelta

from flask import Blueprint, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.cycle import clamp_cycle, clamp_period, month_matrix, shift_month
from app.extensions import db
from app.models import CycleProfile, Period, Reminder
from app.timeutil import local_today

bp = Blueprint("onboarding", __name__)


def _guard():
    if current_user.is_staff:
        return redirect(url_for("admin.dashboard"))
    if current_user.pin_enabled and not session.get("pin_ok"):
        return redirect(url_for("tracker.pin_unlock", next=request.path))
    return None


@bp.route("/comecar", methods=["GET", "POST"])
@login_required
def step1():
    blocked = _guard()
    if blocked:
        return blocked
    today = local_today()
    year = int(request.values.get("ano", today.year))
    month = int(request.values.get("mes", today.month))
    def present(error=None, status=200):
        prev_y, prev_m = shift_month(year, month, -1)
        next_y, next_m = shift_month(year, month, 1)
        return render_template(
            "onboarding/step1.html",
            year=year,
            month=month,
            today=today,
            weeks=month_matrix(year, month, {}, today),
            prev_year=prev_y,
            prev_month=prev_m,
            next_year=next_y,
            next_month=next_m,
            error=error,
        ), status

    if request.method == "POST":
        if request.form.get("pular"):
            session["onboard_start"] = ""
            return redirect(url_for("onboarding.step2"))
        try:
            chosen = date(int(request.form["ano"]), int(request.form["mes"]), int(request.form["dia"]))
        except (KeyError, ValueError):
            chosen = None
        if chosen is None or chosen > today:
            return present("Escolha uma data que já aconteceu.", 400)
        session["onboard_start"] = chosen.isoformat()
        return redirect(url_for("onboarding.step2"))
    return present()


@bp.route("/comecar/ciclo", methods=["GET", "POST"])
@login_required
def step2():
    blocked = _guard()
    if blocked:
        return blocked
    cycle_length = int(request.form.get("cycle_length", request.args.get("ciclo", 28)) or 28)
    period_length = int(request.form.get("period_length", request.args.get("periodo", 5)) or 5)
    if request.method == "POST" and request.form.get("salvar"):
        cycle_length = clamp_cycle(request.form.get("cycle_length", 28))
        period_length = clamp_period(request.form.get("period_length", 5))
        irregular = request.form.get("irregular") == "1" or session.get("onboard_start", None) == ""
        raw = session.get("onboard_start", None)
        start = date.fromisoformat(raw) if raw else None
        profile = current_user.cycle or CycleProfile(user_id=current_user.id)
        profile.last_period_start = start
        profile.cycle_length = cycle_length
        profile.period_length = period_length
        profile.irregular = irregular or start is None
        profile.onboarding_done = True
        db.session.add(profile)
        if start is not None:
            end = start + timedelta(days=period_length - 1)
            period = Period(user_id=current_user.id, start_date=start)
            if end < local_today():
                period.end_date = end
            db.session.add(period)
        existing = {item.kind for item in Reminder.query.filter_by(user_id=current_user.id).all()}
        for kind, enabled in (("menstruacao", True), ("fertil", False), ("registro", True)):
            if kind not in existing:
                db.session.add(Reminder(user_id=current_user.id, kind=kind, enabled=enabled, hour=9, minute=0))
        db.session.commit()
        session.pop("onboard_start", None)
        session["pin_ok"] = True
        return redirect(url_for("tracker.home"))
    return render_template(
        "onboarding/step2.html",
        cycle_length=clamp_cycle(cycle_length) if request.method == "POST" else cycle_length,
        period_length=period_length,
    )

