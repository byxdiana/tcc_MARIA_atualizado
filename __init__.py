from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf.csrf import CSRFError

from app.config import INSTANCE_DIR, config_by_name
from app.extensions import csrf, db, limiter, login_manager, migrate
from app.humanize import DIAS_CURTOS_CAL, data_amigavel, data_breve, data_curta, hora_curta, mes_titulo, numero_pt
from app.proxy import TrustedProxyMiddleware
from app.security import configure_logging, security_headers
from app.timeutil import local_today


def create_app(config_name: str | None = None, config_overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_by_name(config_name))
    if config_overrides:
        app.config.update(config_overrides)
    INSTANCE_DIR.mkdir(exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    configure_logging(app)

    from app import models  # noqa: F401
    from app.blueprints.admin import bp as admin_bp
    from app.blueprints.auth import bp as auth_bp
    from app.blueprints.main import bp as main_bp
    from app.blueprints.onboarding import bp as onboarding_bp
    from app.blueprints.support import bp as support_bp
    from app.blueprints.tracker import bp as tracker_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(onboarding_bp)
    app.register_blueprint(tracker_bp)
    app.register_blueprint(support_bp)
    app.register_blueprint(admin_bp)

    @app.after_request
    def _headers(response):
        return security_headers(response)

    @app.context_processor
    def inject():
        discreet = False
        cycle_label = ""
        if current_user.is_authenticated and getattr(current_user, "role", None) == "app":
            discreet = bool(current_user.discreet_icon)
            from app.cycle import snapshot
            from app.models import Period

            periods = Period.query.filter_by(user_id=current_user.id).all()
            snap = snapshot(current_user.cycle, periods, local_today())
            if snap:
                cycle_label = f"Ciclo dia {snap['day']}"
        return {
            "hoje": local_today(),
            "data_amigavel": data_amigavel,
            "data_breve": data_breve,
            "data_curta": data_curta,
            "hora_curta": hora_curta,
            "mes_titulo": mes_titulo,
            "numero_pt": numero_pt,
            "dias_cal": DIAS_CURTOS_CAL,
            "discreet_icon": discreet,
            "autores": "Diana Chrisley Silva do Nascimento e Ingrid Paula Tavares da Silva",
            "cycle_label": cycle_label,
        }

    @app.errorhandler(CSRFError)
    def handle_csrf(_error):
        flash("Não foi possível validar o formulário. Atualize a página e tente de novo.", "error")
        target = request.referrer or url_for("main.landing")
        return redirect(target)

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(500)
    def crashed(_error):
        return render_template("errors/500.html"), 500

    @app.route("/robots.txt")
    def robots():
        body = "User-agent: *\nDisallow: /bem-estar\nDisallow: /admin\nDisallow: /inicio\n"
        return body, 200, {"Content-Type": "text/plain; charset=utf-8"}

    @app.cli.command("seed")
    def seed_command():
        from app.seed import seed_all

        seed_all()
        print("Dados de demonstração prontos.")

    app.wsgi_app = TrustedProxyMiddleware(app.wsgi_app, app)
    return app
