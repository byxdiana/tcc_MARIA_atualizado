import json
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    # app | editor | admin
    role = db.Column(db.String(20), nullable=False, default="app", index=True)
    totp_secret = db.Column(db.String(64))
    pin_hash = db.Column(db.String(255))
    pin_enabled = db.Column(db.Boolean, nullable=False, default=False)
    discreet_icon = db.Column(db.Boolean, nullable=False, default=False)
    discreet_notifications = db.Column(db.Boolean, nullable=False, default=True)
    birth_date = db.Column(db.Date)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True))

    cycle = db.relationship(
        "CycleProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    periods = db.relationship(
        "Period", back_populates="user", cascade="all, delete-orphan"
    )
    logs = db.relationship(
        "DailyLog", back_populates="user", cascade="all, delete-orphan"
    )
    reminders = db.relationship(
        "Reminder", back_populates="user", cascade="all, delete-orphan"
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def set_pin(self, pin: str) -> None:
        self.pin_hash = generate_password_hash(pin)
        self.pin_enabled = True

    def check_pin(self, pin: str) -> bool:
        return bool(self.pin_hash) and check_password_hash(self.pin_hash, pin)

    @property
    def is_staff(self) -> bool:
        return self.role in ("admin", "editor")

    @property
    def initial(self) -> str:
        parts = (self.name or "?").split()
        return parts[0][:1].upper()

    @property
    def short_name(self) -> str:
        parts = (self.name or "").split()
        if len(parts) == 1:
            return parts[0]
        return f"{parts[0]} {parts[-1][:1]}."

    @property
    def role_label(self) -> str:
        return {"admin": "Administradora", "editor": "Editora", "app": "Usuária"}.get(
            self.role, self.role
        )


class CycleProfile(db.Model):
    __tablename__ = "cycle_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    last_period_start = db.Column(db.Date)
    cycle_length = db.Column(db.Integer, nullable=False, default=28)
    period_length = db.Column(db.Integer, nullable=False, default=5)
    irregular = db.Column(db.Boolean, nullable=False, default=False)
    onboarding_done = db.Column(db.Boolean, nullable=False, default=False)
    user = db.relationship("User", back_populates="cycle")


class Period(db.Model):
    __tablename__ = "periods"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    user = db.relationship("User", back_populates="periods")


class DailyLog(db.Model):
    __tablename__ = "daily_logs"
    __table_args__ = (db.UniqueConstraint("user_id", "log_date", name="uq_log_user_date"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    log_date = db.Column(db.Date, nullable=False)
    flow = db.Column(db.String(20))
    mood = db.Column(db.String(40))
    symptoms_json = db.Column(db.Text, nullable=False, default="[]")
    user = db.relationship("User", back_populates="logs")

    @property
    def symptoms(self) -> list[str]:
        try:
            data = json.loads(self.symptoms_json or "[]")
        except json.JSONDecodeError:
            return []
        return data if isinstance(data, list) else []

    @symptoms.setter
    def symptoms(self, values: list[str]) -> None:
        clean = []
        for item in values:
            text = str(item).strip()
            if text and text not in clean:
                clean.append(text[:40])
        self.symptoms_json = json.dumps(clean, ensure_ascii=False)


class Reminder(db.Model):
    __tablename__ = "reminders"
    __table_args__ = (db.UniqueConstraint("user_id", "kind", name="uq_reminder_kind"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    kind = db.Column(db.String(40), nullable=False)
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    hour = db.Column(db.Integer, nullable=False, default=9)
    minute = db.Column(db.Integer, nullable=False, default=0)
    user = db.relationship("User", back_populates="reminders")


class Article(db.Model):
    __tablename__ = "articles"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    slug = db.Column(db.String(200), unique=True, nullable=False, index=True)
    summary = db.Column(db.String(280), nullable=False, default="")
    body_html = db.Column(db.Text, nullable=False, default="")
    category = db.Column(db.String(60), nullable=False, default="Ciclo")
    status = db.Column(db.String(20), nullable=False, default="draft", index=True)
    tags = db.Column(db.String(180), nullable=False, default="")
    cover_style = db.Column(db.String(20), nullable=False, default="lilac")
    cover_alt = db.Column(db.String(180), nullable=False, default="")
    read_minutes = db.Column(db.Integer, nullable=False, default=4)
    read_count = db.Column(db.Integer, nullable=False, default=0)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    published_at = db.Column(db.DateTime(timezone=True))
    scheduled_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    author = db.relationship("User")


class EducationContent(db.Model):
    __tablename__ = "education_contents"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    slug = db.Column(db.String(200), unique=True, nullable=False, index=True)
    summary = db.Column(db.String(280), nullable=False, default="")
    body_html = db.Column(db.Text, nullable=False, default="")
    category = db.Column(db.String(60), nullable=False, default="Direitos")
    status = db.Column(db.String(20), nullable=False, default="draft", index=True)
    read_minutes = db.Column(db.Integer, nullable=False, default=5)
    read_count = db.Column(db.Integer, nullable=False, default=0)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    author = db.relationship("User")


class SupportPlace(db.Model):
    __tablename__ = "support_places"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    kind = db.Column(db.String(60), nullable=False, default="Acolhimento")
    phone = db.Column(db.String(40), nullable=False, default="")
    cep = db.Column(db.String(12), nullable=False, default="")
    city = db.Column(db.String(80), nullable=False, default="")
    state = db.Column(db.String(2), nullable=False, default="")
    address = db.Column(db.String(200), nullable=False, default="")
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    hours_json = db.Column(db.Text, nullable=False, default="[]")
    active = db.Column(db.Boolean, nullable=False, default=True)
    notes = db.Column(db.String(280), nullable=False, default="")
    phone_checked_at = db.Column(db.Date)
    phone_checked_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    checker = db.relationship("User")

    @property
    def hours(self) -> list[dict]:
        try:
            data = json.loads(self.hours_json or "[]")
        except json.JSONDecodeError:
            return []
        return data if isinstance(data, list) else []

    @hours.setter
    def hours(self, rows: list[dict]) -> None:
        self.hours_json = json.dumps(rows, ensure_ascii=False)

    @property
    def city_label(self) -> str:
        if self.city and self.state:
            return f"{self.city} / {self.state}"
        return self.city or ""


class ProtectiveMeasure(db.Model):
    __tablename__ = "protective_measures"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    summary = db.Column(db.String(280), nullable=False, default="")
    body_html = db.Column(db.Text, nullable=False, default="")
    law_reference = db.Column(db.String(120), nullable=False, default="")
    source_name = db.Column(db.String(160), nullable=False, default="")
    source_url = db.Column(db.String(300), nullable=False, default="")
    status = db.Column(db.String(20), nullable=False, default="published")
    verified_at = db.Column(db.Date)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AggregateMetric(db.Model):
    """Métrica já agregada. Sem identificador de pessoa."""

    __tablename__ = "aggregate_metrics"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(60), unique=True, nullable=False)
    label = db.Column(db.String(80), nullable=False)
    value = db.Column(db.Integer, nullable=False, default=0)
    delta_label = db.Column(db.String(80), nullable=False, default="")
    sample_size = db.Column(db.Integer, nullable=False, default=0)
    hint = db.Column(db.String(160), nullable=False, default="")


class WeeklyUsage(db.Model):
    __tablename__ = "weekly_usage"

    id = db.Column(db.Integer, primary_key=True)
    position = db.Column(db.Integer, nullable=False)
    sessions = db.Column(db.Integer, nullable=False, default=0)
    sample_size = db.Column(db.Integer, nullable=False, default=0)


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    actor_id = db.Column(db.Integer)
    actor_label = db.Column(db.String(80), nullable=False, default="equipe")
    action = db.Column(db.String(80), nullable=False)
    entity_type = db.Column(db.String(40), nullable=False, default="")
    entity_id = db.Column(db.Integer)
    summary = db.Column(db.String(240), nullable=False, default="")


class Setting(db.Model):
    __tablename__ = "settings"

    key = db.Column(db.String(60), primary_key=True)
    value = db.Column(db.String(255), nullable=False, default="")


class PasswordReset(db.Model):
    __tablename__ = "password_resets"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    token_hash = db.Column(db.String(64), nullable=False, index=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    used = db.Column(db.Boolean, nullable=False, default=False)


class OutboxMail(db.Model):
    """Caixa local do protótipo. Não envia e-mail de verdade e não guarda senha."""

    __tablename__ = "outbox_mails"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    recipient = db.Column(db.String(255), nullable=False)
    subject = db.Column(db.String(180), nullable=False)
    body = db.Column(db.Text, nullable=False)


@login_manager.user_loader
def load_user(user_id: str):
    if not str(user_id).isdigit():
        return None
    return db.session.get(User, int(user_id))
