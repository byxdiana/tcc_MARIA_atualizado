from flask import Blueprint, abort, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import EducationContent, ProtectiveMeasure, SupportPlace
from app.security import clean_html

bp = Blueprint("support", __name__)


@bp.before_request
def only_app_user():
    if request.endpoint == "support.leave":
        return None
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=request.path))
    if current_user.is_staff:
        return redirect(url_for("admin.dashboard"))
    if current_user.pin_enabled and not session.get("pin_ok"):
        return redirect(url_for("tracker.pin_unlock", next=request.path))
    return None


@bp.route("/bem-estar")
@login_required
def hub():
    return render_template("support/hub.html")


@bp.route("/bem-estar/conversar")
@login_required
def chat():
    return render_template("support/chat.html")


@bp.route("/bem-estar/locais")
@login_required
def places():
    rows = SupportPlace.query.filter_by(active=True).order_by(SupportPlace.city, SupportPlace.name).all()
    return render_template("support/places.html", places=rows)


@bp.route("/bem-estar/medidas")
@login_required
def measures():
    rows = ProtectiveMeasure.query.filter_by(status="published").order_by(ProtectiveMeasure.title).all()
    return render_template("support/measures.html", measures=rows)


@bp.route("/bem-estar/medidas/<int:measure_id>")
@login_required
def measure(measure_id):
    row = db.session.get(ProtectiveMeasure, measure_id)
    if row is None or row.status != "published":
        abort(404)
    row.body_html = clean_html(row.body_html)
    return render_template("support/measure.html", measure=row)


@bp.route("/bem-estar/educacao")
@login_required
def education():
    rows = EducationContent.query.filter_by(status="published").order_by(EducationContent.title).all()
    return render_template("support/education.html", lessons=rows)


@bp.route("/bem-estar/educacao/<slug>")
@login_required
def education_detail(slug):
    row = EducationContent.query.filter_by(slug=slug, status="published").first()
    if row is None:
        abort(404)
    row.read_count = (row.read_count or 0) + 1
    db.session.commit()
    row.body_html = clean_html(row.body_html)
    return render_template("support/education_detail.html", lesson=row)


@bp.route("/bem-estar/ligar")
@login_required
def call():
    return render_template("support/call.html")


@bp.route("/bem-estar/documentos")
@login_required
def documents():
    return render_template("support/documents.html")


@bp.route("/bem-estar/ajuda-rapida")
@login_required
def quick_help():
    return render_template("support/help.html")


@bp.route("/bem-estar/sair", methods=["GET", "POST"])
def leave():
    response = redirect(url_for("tracker.home"))
    response.headers["Cache-Control"] = "no-store"
    return response
