from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional, Regexp

from app.cycle import FLOWS, MOODS


class SignupForm(FlaskForm):
    name = StringField("Nome", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("E-mail", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Senha", validators=[DataRequired(), Length(min=8, max=128)])
    confirm = PasswordField(
        "Confirmar senha", validators=[DataRequired(), EqualTo("password", message="As senhas não conferem.")]
    )


class LoginForm(FlaskForm):
    email = StringField("E-mail", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Senha", validators=[DataRequired(), Length(max=128)])


class ForgotForm(FlaskForm):
    email = StringField("E-mail", validators=[DataRequired(), Email(), Length(max=255)])


class ResetForm(FlaskForm):
    password = PasswordField("Nova senha", validators=[DataRequired(), Length(min=8, max=128)])
    confirm = PasswordField(
        "Confirmar senha", validators=[DataRequired(), EqualTo("password", message="As senhas não conferem.")]
    )


class AdminLoginForm(FlaskForm):
    email = StringField("E-mail", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Senha", validators=[DataRequired(), Length(max=128)])
    code = StringField(
        "Código de verificação (2FA)",
        validators=[DataRequired(), Length(min=6, max=8)],
    )


class ProfileForm(FlaskForm):
    name = StringField("Nome", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("E-mail", validators=[DataRequired(), Email(), Length(max=255)])
    birth_date = StringField("Data de nascimento (opcional)", validators=[Optional(), Length(max=10)])


class ArticleForm(FlaskForm):
    title = StringField("Título", validators=[DataRequired(), Length(max=180)])
    category = SelectField("Categoria", choices=[], validators=[DataRequired()])
    tags = StringField("Tags", validators=[Optional(), Length(max=180)])
    cover_alt = StringField("Texto alternativo", validators=[Optional(), Length(max=180)])
    cover_style = StringField(validators=[Optional(), Length(max=20)])
    scheduled_at = StringField("Agendar publicação", validators=[Optional(), Length(max=20)])
    body_html = TextAreaField("Texto", validators=[Optional()])


class EducationForm(FlaskForm):
    title = StringField("Título", validators=[DataRequired(), Length(max=180)])
    category = StringField("Categoria", validators=[DataRequired(), Length(max=60)])
    summary = StringField("Resumo", validators=[Optional(), Length(max=280)])
    body_html = TextAreaField("Texto", validators=[Optional()])


class PlaceForm(FlaskForm):
    name = StringField("Nome", validators=[DataRequired(), Length(max=160)])
    kind = StringField("Tipo", validators=[DataRequired(), Length(max=60)])
    phone = StringField("Telefone", validators=[Optional(), Length(max=40)])
    cep = StringField("CEP", validators=[Optional(), Length(max=12)])
    city = StringField("Cidade", validators=[DataRequired(), Length(max=80)])
    state = StringField("UF", validators=[DataRequired(), Length(min=2, max=2)])
    address = StringField("Endereço", validators=[Optional(), Length(max=200)])
    lat = StringField("Latitude", validators=[Optional(), Length(max=20)])
    lng = StringField("Longitude", validators=[Optional(), Length(max=20)])
    hours_week = StringField(validators=[Optional(), Length(max=40)])
    hours_sat = StringField(validators=[Optional(), Length(max=40)])
    hours_sun = StringField(validators=[Optional(), Length(max=40)])
    active = BooleanField("Ativo no app")
    notes = StringField("Observação", validators=[Optional(), Length(max=280)])


class MeasureForm(FlaskForm):
    title = StringField("Título", validators=[DataRequired(), Length(max=180)])
    summary = StringField("Resumo", validators=[Optional(), Length(max=280)])
    law_reference = StringField("Referência", validators=[Optional(), Length(max=120)])
    source_name = StringField("Fonte oficial", validators=[DataRequired(), Length(max=160)])
    source_url = StringField(
        "Link da fonte",
        validators=[
            DataRequired(),
            Length(max=300),
            Regexp(r"^https://", message="Use um link https de fonte oficial."),
        ],
    )
    body_html = TextAreaField("Texto", validators=[Optional()])
    status = SelectField("Status", choices=[("published", "Publicado"), ("draft", "Rascunho")])


class StaffForm(FlaskForm):
    name = StringField("Nome", validators=[DataRequired(), Length(max=120)])
    email = StringField("E-mail", validators=[DataRequired(), Email(), Length(max=255)])
    role = SelectField("Papel", choices=[("editor", "Editora"), ("admin", "Administradora")])
    password = PasswordField("Senha temporária", validators=[DataRequired(), Length(min=8, max=128)])


class DeleteAccountForm(FlaskForm):
    confirm = StringField("Confirmação", validators=[DataRequired()])


class LogForm(FlaskForm):
    flow = SelectField("Fluxo", choices=FLOWS)
    mood = SelectField("Humor", choices=[("", "Não informar")] + [(item, item) for item in MOODS])
    note_unused = StringField(validators=[Optional()])
