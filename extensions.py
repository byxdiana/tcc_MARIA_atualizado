from flask_limiter import Limiter
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect

from app.proxy import client_ip

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(key_func=client_ip, default_limits=[])
login_manager.login_view = "auth.login"
login_manager.login_message = "Entre para continuar."
login_manager.login_message_category = "info"
login_manager.session_protection = "basic"
