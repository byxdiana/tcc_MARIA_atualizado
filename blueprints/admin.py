import csv
from datetime import datetime, timedelta, timezone
from io import StringIO

import pyotp
from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_user, logout_user

from app.extensions import db, limiter
from app.forms import (
    AdminLoginForm,
    ArticleForm,
    EducationForm,
    ForgotForm,
    MeasureForm,
    PlaceForm,
    StaffForm,
)
from app.humanize import numero_pt
from app.models import (
    AggregateMetric,
    Article,
    AuditLog,
    EducationContent,
    ProtectiveMeasure,
    SupportPlace,
    User,
    WeeklyUsage,
)
from app.security import (
    audit,
    aware,
    clean_html,
    clear_failures,
    get_setting,
    is_locked,
    min_group,
    read_minutes,
    register_failure,
    session_timeout_minutes,
    set_setting,
    unique_slug,
)
from app.timeutil import TZ, local_now
from app.blueprints.auth import _queue_reset

bp = Blueprint("admin", __name__, url_prefix="/admin")

ARTICLE_CATEGORIES = ["Ciclo", "Sintomas", "Saúde íntima", "Higiene", "Consulta"]
LAST_KEY = "admin_last_seen"


def _render_login(form):
    demo_accounts = None
    if current_app.config.get("SHOW_RESET_LINK"):
        from app.seed import (
            DEMO_ADMIN_EMAIL,
            DEMO_ADMIN_TOTP,
            DEMO_EDITOR_EMAIL,
            DEMO_EDITOR_TOTP,
            DEMO_EDITOR_2_EMAIL,
            DEMO_EDITOR_2_TOTP,
            DEMO_PASSWORD_ADMIN,
            DEMO_PASSWORD_EDITOR,
        )

        demo_accounts = [
            {
                "name": "Ana Duarte (admin)",
                "email": DEMO_ADMIN_EMAIL,
                "password": DEMO_PASSWORD_ADMIN,
                "code": pyotp.TOTP(DEMO_ADMIN_TOTP).now(),
            },
            {
                "name": "Bruna Lima (editora)",
                "email": DEMO_EDITOR_EMAIL,
                "password": DEMO_PASSWORD_EDITOR,
                "code": pyotp.TOTP(DEMO_EDITOR_TOTP).now(),
            },
            {
                "name": "Carla Mendes (editora)",
                "email": DEMO_EDITOR_2_EMAIL,
                "password": DEMO_PASSWORD_EDITOR,
                "code": pyotp.TOTP(DEMO_EDITOR_2_TOTP).now(),
            },
        ]
    return render_template("admin/login.html", form=form, demo_accounts=demo_accounts)


def _visible_metrics():
    threshold = min_group()
    rows = AggregateMetric.query.order_by(AggregateMetric.id).all()
    return [row for row in rows if row.sample_size >= threshold], threshold


def _idle_expired() -> bool:
    raw = session.get(LAST_KEY)
    if not raw:
        return False
    try:
        seen = datetime.fromisoformat(raw)
    except ValueError:
        return False
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    limit = session_timeout_minutes()
    return datetime.now(timezone.utc) - seen > timedelta(minutes=limit)


@bp.before_request
def guard_staff():
    if request.endpoint in {"admin.login", "admin.forgot", "admin.forgot_sent", "admin.reset"}:
        return None
    if not current_user.is_authenticated or not current_user.is_staff:
        return redirect(url_for("admin.login"))
    if not current_user.is_active:
        logout_user()
        return redirect(url_for("admin.login"))
    if _idle_expired():
        label = current_user.short_name
        actor_id = current_user.id
        logout_user()
        session.clear()
        audit_user = db.session.get(User, actor_id)
        audit(audit_user, "staff.timeout", summary="Sessão encerrada por inatividade")
        db.session.commit()
        flash("Sua sessão expirou após 15 minutos sem uso.", "info")
        return redirect(url_for("admin.login"))
    session[LAST_KEY] = datetime.now(timezone.utc).isoformat()
    return None


def _editor_blocked():
    if current_user.role != "admin":
        abort(403)


def _normalize_code(raw: str) -> str:
    return "".join(ch for ch in (raw or "") if ch.isdigit())


@bp.route("/entrar", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated and current_user.is_staff:
        return redirect(url_for("admin.dashboard"))
    form = AdminLoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        code = _normalize_code(form.code.data)
        generic = "Não foi possível entrar. Confira e-mail, senha e código."
        if user is None or not user.is_staff or not user.is_active:
            flash(generic, "error")
            return _render_login(form)
        if is_locked(user):
            flash("Muitas tentativas. Tente novamente em alguns minutos.", "error")
            return _render_login(form)
        password_ok = user.check_password(form.password.data)
        totp_ok = bool(user.totp_secret) and pyotp.TOTP(user.totp_secret).verify(code, valid_window=1)
        if not password_ok or not totp_ok:
            register_failure(user)
            audit(user if user.is_staff else None, "staff.login_falhou", summary="Tentativa recusada")
            db.session.commit()
            flash(generic, "error")
            return _render_login(form)
        clear_failures(user)
        user.last_login_at = datetime.now(timezone.utc)
        login_user(user)
        session[LAST_KEY] = datetime.now(timezone.utc).isoformat()
        session["pin_ok"] = True
        audit(user, "staff.login", summary="Acesso ao painel")
        db.session.commit()
        return redirect(url_for("admin.dashboard"))
    return _render_login(form)


@bp.route("/recuperar-senha", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot():
    form = ForgotForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter(User.email == email, User.role.in_(("admin", "editor")), User.is_active.is_(True)).first()
        if user is not None:
            _queue_reset(user)
            db.session.commit()
        return redirect(url_for("admin.forgot_sent"))
    return render_template("auth/forgot.html", form=form, staff=True)


@bp.route("/recuperar-senha/enviado")
def forgot_sent():
    from flask import current_app

    return render_template(
        "auth/forgot_sent.html",
        dev_link=session.get("dev_reset_link") if current_app.config.get("SHOW_RESET_LINK") else None,
        staff=True,
    )


@bp.route("/sair", methods=["POST"])
def logout():
    if current_user.is_authenticated and current_user.is_staff:
        audit(current_user, "staff.logout", summary="Saída do painel")
        db.session.commit()
    logout_user()
    session.clear()
    return redirect(url_for("admin.login"))


@bp.route("/")
def dashboard():
    metrics, threshold = _visible_metrics()
    weeks = WeeklyUsage.query.order_by(WeeklyUsage.position).all()
    show_chart = bool(weeks) and min(item.sample_size for item in weeks) >= threshold
    top_articles = Article.query.filter_by(status="published").order_by(Article.read_count.desc()).limit(4).all()
    top_lessons = EducationContent.query.filter_by(status="published").order_by(EducationContent.read_count.desc()).limit(4).all()
    top = sorted(
        [{"title": item.title, "reads": item.read_count} for item in top_articles + top_lessons],
        key=lambda item: item["reads"],
        reverse=True,
    )[:4]
    places_on = SupportPlace.query.filter_by(active=True).count()
    places_off = SupportPlace.query.filter_by(active=False).count()
    sources = ProtectiveMeasure.query.filter(ProtectiveMeasure.source_url != "").count()
    published = Article.query.filter_by(status="published").count() + EducationContent.query.filter_by(status="published").count()
    drafts = Article.query.filter_by(status="draft").count() + EducationContent.query.filter_by(status="draft").count()
    max_bar = max((item.sessions for item in weeks), default=1) or 1
    return render_template(
        "admin/dashboard.html",
        metrics=metrics,
        threshold=threshold,
        weeks=weeks,
        show_chart=show_chart,
        max_bar=max_bar,
        top=top,
        places_on=places_on,
        places_off=places_off,
        sources=sources,
        published=published,
        drafts=drafts,
        numero_pt=numero_pt,
    )


@bp.route("/relatorio.csv")
def report():
    metrics, _threshold = _visible_metrics()
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["indicador", "valor", "amostra", "observacao"])
    for row in metrics:
        writer.writerow([row.label, row.value, row.sample_size, row.delta_label])
    audit(current_user, "relatorio.exportado", summary="CSV de métricas agregadas")
    db.session.commit()
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=iris-agregados.csv"},
    )


def _page_args():
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1
    return page


@bp.route("/artigos")
def articles():
    query = Article.query
    status = request.args.get("status", "todos")
    category = request.args.get("categoria", "")
    term = (request.args.get("q") or "").strip()
    if status in ("published", "draft", "scheduled"):
        query = query.filter_by(status=status)
    if category:
        query = query.filter_by(category=category)
    if term:
        query = query.filter(Article.title.ilike(f"%{term}%"))
    total = query.count()
    page = _page_args()
    per_page = 6
    items = query.order_by(Article.updated_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
    pages = max(1, (total + per_page - 1) // per_page)
    return render_template(
        "admin/articles.html",
        articles=items,
        status=status,
        category=category,
        term=term,
        categories=ARTICLE_CATEGORIES,
        page=page,
        pages=pages,
        total=total,
        showing=len(items),
    )


def _parse_when(raw: str):
    raw = (raw or "").strip()
    if not raw:
        return None
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(raw, fmt)
            return parsed.replace(tzinfo=TZ)
        except ValueError:
            continue
    return False


@bp.route("/artigos/novo", methods=["GET", "POST"])
@bp.route("/artigos/<int:article_id>", methods=["GET", "POST"])
def article_form(article_id=None):
    article = db.session.get(Article, article_id) if article_id else None
    if article_id and article is None:
        abort(404)
    form = ArticleForm(obj=article)
    form.category.choices = [(item, item) for item in ARTICLE_CATEGORIES]
    if request.method == "GET" and article and article.scheduled_at:
        form.scheduled_at.data = aware(article.scheduled_at).astimezone(TZ).strftime("%d/%m/%Y %H:%M")
    if form.validate_on_submit():
        action = request.form.get("acao", "draft")
        when = _parse_when(form.scheduled_at.data)
        if when is False:
            flash("Use a data no formato dd/mm/aaaa hh:mm.", "error")
            return render_template("admin/article_form.html", form=form, article=article)
        if action == "publish" and not (form.cover_alt.data or "").strip():
            flash("O texto alternativo da capa é obrigatório para publicar.", "error")
            return render_template("admin/article_form.html", form=form, article=article)
        if article is None:
            article = Article(author_id=current_user.id, slug="novo")
            db.session.add(article)
        previous = article.body_html
        article.title = form.title.data.strip()
        article.slug = unique_slug(Article, article.title, article.id)
        article.category = form.category.data
        article.tags = (form.tags.data or "").strip()
        article.cover_alt = (form.cover_alt.data or "").strip()
        article.cover_style = (form.cover_style.data or "lilac").strip() or "lilac"
        article.body_html = clean_html(form.body_html.data or "")
        article.summary = bleach_summary(article.body_html)
        article.read_minutes = read_minutes(article.body_html)
        article.scheduled_at = when
        if action == "publish":
            article.status = "published"
            article.published_at = article.published_at or local_now()
            verb = "artigo.publicado"
        elif action == "schedule" and when:
            article.status = "scheduled"
            verb = "artigo.agendado"
        else:
            article.status = "draft"
            verb = "artigo.rascunho"
        article.updated_at = local_now()
        db.session.flush()
        session["undo_article"] = {"id": article.id, "body": previous, "title": article.title}
        audit(current_user, verb, "article", article.id, article.title)
        db.session.commit()
        flash(f"Rascunho salvo às {local_now().strftime('%H:%M')}" if article.status != "published" else "Artigo publicado.", "success")
        return redirect(url_for("admin.article_form", article_id=article.id))
    return render_template("admin/article_form.html", form=form, article=article)


def bleach_summary(html: str) -> str:
    import bleach

    text = bleach.clean(html or "", tags=[], strip=True)
    text = " ".join(text.split())
    return text[:180]


@bp.route("/artigos/<int:article_id>/desfazer", methods=["POST"])
def article_undo(article_id):
    article = db.session.get(Article, article_id)
    payload = session.get("undo_article") or {}
    if article is None or payload.get("id") != article.id:
        abort(404)
    article.body_html = payload.get("body") or ""
    session.pop("undo_article", None)
    db.session.commit()
    flash("Alteração desfeita.", "info")
    return redirect(url_for("admin.article_form", article_id=article.id))


@bp.route("/artigos/<int:article_id>/excluir", methods=["POST"])
def article_delete(article_id):
    article = db.session.get(Article, article_id)
    if article is None:
        abort(404)
    title = article.title
    audit(current_user, "artigo.excluido", "article", article.id, title)
    db.session.delete(article)
    db.session.commit()
    flash("Artigo excluído.", "info")
    return redirect(url_for("admin.articles"))


@bp.route("/educacao")
def education_list():
    items = EducationContent.query.order_by(EducationContent.updated_at.desc()).all()
    return render_template("admin/education_list.html", items=items)


@bp.route("/educacao/novo", methods=["GET", "POST"])
@bp.route("/educacao/<int:item_id>", methods=["GET", "POST"])
def education_form(item_id=None):
    item = db.session.get(EducationContent, item_id) if item_id else None
    if item_id and item is None:
        abort(404)
    form = EducationForm(obj=item)
    if form.validate_on_submit():
        if item is None:
            item = EducationContent(author_id=current_user.id, slug="novo")
            db.session.add(item)
        item.title = form.title.data.strip()
        item.slug = unique_slug(EducationContent, item.title, item.id)
        item.category = form.category.data.strip()
        item.summary = (form.summary.data or "").strip()
        item.body_html = clean_html(form.body_html.data or "")
        item.read_minutes = read_minutes(item.body_html)
        item.status = "published" if request.form.get("acao") == "publish" else "draft"
        item.updated_at = local_now()
        audit(current_user, "educacao.salva", "education", item.id, item.title)
        db.session.commit()
        flash("Conteúdo salvo.", "success")
        return redirect(url_for("admin.education_form", item_id=item.id))
    return render_template("admin/education_form.html", form=form, item=item)


@bp.route("/educacao/<int:item_id>/excluir", methods=["POST"])
def education_delete(item_id):
    item = db.session.get(EducationContent, item_id)
    if item is None:
        abort(404)
    audit(current_user, "educacao.excluida", "education", item.id, item.title)
    db.session.delete(item)
    db.session.commit()
    return redirect(url_for("admin.education_list"))


def _hours_from_form(form):
    return [
        {"label": "Segunda a sexta", "hours": (form.hours_week.data or "").strip()},
        {"label": "Sábado", "hours": (form.hours_sat.data or "").strip()},
        {"label": "Domingo e feriados", "hours": (form.hours_sun.data or "").strip()},
    ]


def _fill_place_form(form, place):
    if place is None:
        form.active.data = True
        form.hours_week.data = "24 horas"
        form.hours_sat.data = "24 horas"
        form.hours_sun.data = "24 horas"
        return
    hours = {row.get("label"): row.get("hours") for row in place.hours}
    form.hours_week.data = hours.get("Segunda a sexta", "")
    form.hours_sat.data = hours.get("Sábado", "")
    form.hours_sun.data = hours.get("Domingo e feriados", "")
    if place.lat is not None:
        form.lat.data = f"{place.lat:.4f}"
    if place.lng is not None:
        form.lng.data = f"{place.lng:.4f}"


@bp.route("/servicos")
def services():
    items = SupportPlace.query.order_by(SupportPlace.name).all()
    return render_template("admin/services.html", items=items)


@bp.route("/servicos/novo", methods=["GET", "POST"])
@bp.route("/servicos/<int:place_id>", methods=["GET", "POST"])
def service_form(place_id=None):
    place = db.session.get(SupportPlace, place_id) if place_id else None
    if place_id and place is None:
        abort(404)
    form = PlaceForm(obj=place)
    if request.method == "GET":
        _fill_place_form(form, place)
    if form.validate_on_submit():
        if place is None:
            place = SupportPlace()
            db.session.add(place)
        place.name = form.name.data.strip()
        place.kind = form.kind.data.strip()
        place.phone = (form.phone.data or "").strip()
        place.cep = (form.cep.data or "").strip()
        place.city = form.city.data.strip()
        place.state = form.state.data.strip().upper()
        place.address = (form.address.data or "").strip()
        place.notes = (form.notes.data or "").strip()
        place.active = bool(form.active.data)
        place.hours = _hours_from_form(form)
        place.phone_checked_at = local_now().date()
        place.phone_checked_by_id = current_user.id
        try:
            place.lat = float((form.lat.data or "").replace(",", ".")) if (form.lat.data or "").strip() else None
            place.lng = float((form.lng.data or "").replace(",", ".")) if (form.lng.data or "").strip() else None
        except ValueError:
            flash("Latitude e longitude precisam ser números.", "error")
            return render_template("admin/service_form.html", form=form, place=place)
        audit(current_user, "servico.salvo", "place", place.id, place.name)
        db.session.commit()
        flash("Serviço salvo.", "success")
        return redirect(url_for("admin.service_form", place_id=place.id))
    return render_template("admin/service_form.html", form=form, place=place)


@bp.route("/servicos/<int:place_id>/excluir", methods=["POST"])
def service_delete(place_id):
    place = db.session.get(SupportPlace, place_id)
    if place is None:
        abort(404)
    audit(current_user, "servico.excluido", "place", place.id, place.name)
    db.session.delete(place)
    db.session.commit()
    return redirect(url_for("admin.services"))


@bp.route("/medidas")
def measures():
    items = ProtectiveMeasure.query.order_by(ProtectiveMeasure.title).all()
    return render_template("admin/measures.html", items=items)


@bp.route("/medidas/novo", methods=["GET", "POST"])
@bp.route("/medidas/<int:measure_id>", methods=["GET", "POST"])
def measure_form(measure_id=None):
    item = db.session.get(ProtectiveMeasure, measure_id) if measure_id else None
    if measure_id and item is None:
        abort(404)
    form = MeasureForm(obj=item)
    if form.validate_on_submit():
        if item is None:
            item = ProtectiveMeasure()
            db.session.add(item)
        item.title = form.title.data.strip()
        item.summary = (form.summary.data or "").strip()
        item.law_reference = (form.law_reference.data or "").strip()
        item.source_name = form.source_name.data.strip()
        item.source_url = form.source_url.data.strip()
        item.body_html = clean_html(form.body_html.data or "")
        item.status = form.status.data
        item.verified_at = local_now().date()
        audit(current_user, "medida.salva", "measure", item.id, item.title)
        db.session.commit()
        flash("Medida salva.", "success")
        return redirect(url_for("admin.measure_form", measure_id=item.id))
    return render_template("admin/measure_form.html", form=form, item=item)


@bp.route("/medidas/<int:measure_id>/excluir", methods=["POST"])
def measure_delete(measure_id):
    item = db.session.get(ProtectiveMeasure, measure_id)
    if item is None:
        abort(404)
    audit(current_user, "medida.excluida", "measure", item.id, item.title)
    db.session.delete(item)
    db.session.commit()
    return redirect(url_for("admin.measures"))


@bp.route("/usuarios", methods=["GET", "POST"])
def users():
    _editor_blocked()
    form = StaffForm()
    created_secret = None
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            flash("Já existe uma conta com este e-mail.", "error")
        else:
            secret = pyotp.random_base32()
            user = User(
                name=form.name.data.strip(),
                email=email,
                role=form.role.data,
                totp_secret=secret,
            )
            user.set_password(form.password.data)
            db.session.add(user)
            audit(current_user, "equipe.criada", "user", None, user.short_name)
            db.session.commit()
            created_secret = secret
            form = StaffForm()
    staff = User.query.filter(User.role.in_(("admin", "editor"))).order_by(User.name).all()
    app_count = User.query.filter_by(role="app").count()
    threshold = min_group()
    return render_template(
        "admin/users.html",
        staff=staff,
        form=form,
        created_secret=created_secret,
        app_count=app_count if app_count >= threshold else None,
        app_hidden=app_count < threshold,
        threshold=threshold,
    )


@bp.route("/usuarios/<int:user_id>/papel", methods=["POST"])
def user_role(user_id):
    _editor_blocked()
    user = db.session.get(User, user_id)
    if user is None or not user.is_staff:
        abort(404)
    role = request.form.get("role")
    if role not in ("admin", "editor"):
        abort(400)
    if user.id == current_user.id and role != "admin":
        flash("Você não pode remover o seu próprio papel de administração.", "error")
        return redirect(url_for("admin.users"))
    user.role = role
    audit(current_user, "equipe.papel", "user", user.id, f"{user.short_name} agora é {role}")
    db.session.commit()
    return redirect(url_for("admin.users"))


@bp.route("/usuarios/<int:user_id>/totp", methods=["POST"])
def user_totp(user_id):
    _editor_blocked()
    user = db.session.get(User, user_id)
    if user is None or not user.is_staff:
        abort(404)
    user.totp_secret = pyotp.random_base32()
    audit(current_user, "equipe.totp_redefinido", "user", user.id, user.short_name)
    db.session.commit()
    flash("Novo segredo de verificação gerado. Mostre-o uma única vez para a pessoa.", "info")
    session["fresh_totp"] = {"user_id": user.id, "secret": user.totp_secret}
    return redirect(url_for("admin.users"))


@bp.route("/usuarios/<int:user_id>/ativo", methods=["POST"])
def user_active(user_id):
    _editor_blocked()
    user = db.session.get(User, user_id)
    if user is None or not user.is_staff or user.id == current_user.id:
        abort(400)
    user.is_active = not user.is_active
    audit(current_user, "equipe.ativo", "user", user.id, user.short_name)
    db.session.commit()
    return redirect(url_for("admin.users"))


@bp.route("/auditoria")
def audit_log():
    rows = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(150).all()
    return render_template("admin/audit.html", rows=rows)


@bp.route("/configuracoes", methods=["GET", "POST"])
def settings():
    _editor_blocked()
    if request.method == "POST":
        name = (request.form.get("institution_name") or "Iris").strip()[:80]
        try:
            group = int(request.form.get("min_group") or 20)
            timeout = int(request.form.get("session_timeout_min") or 15)
        except ValueError:
            flash("Use números inteiros.", "error")
            return redirect(url_for("admin.settings"))
        set_setting("institution_name", name or "Iris")
        set_setting("min_group", str(max(2, group)))
        set_setting("session_timeout_min", str(max(5, min(timeout, 120))))
        audit(current_user, "config.salva", summary="Parâmetros do painel")
        db.session.commit()
        flash("Configurações salvas.", "success")
        return redirect(url_for("admin.settings"))
    return render_template(
        "admin/settings.html",
        institution_name=get_setting("institution_name", "Iris"),
        min_group=get_setting("min_group", "20"),
        session_timeout_min=get_setting("session_timeout_min", "15"),
    )
