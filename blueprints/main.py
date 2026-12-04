from flask import Blueprint, abort, current_app, render_template, send_from_directory

from app.models import Article
from app.security import aware
from app.timeutil import local_now

bp = Blueprint("main", __name__)


@bp.route("/service-worker.js")
def service_worker():
    response = send_from_directory(
        current_app.static_folder,
        "service-worker.js",
        mimetype="application/javascript",
    )
    response.headers["Service-Worker-Allowed"] = "/"
    response.headers["Cache-Control"] = "no-cache"
    return response


def _public_query():
    return Article.query.filter_by(status="published").order_by(Article.published_at.desc())


def _visible(article: Article) -> bool:
    if article.status == "published":
        return True
    if article.status == "scheduled" and article.scheduled_at:
        return aware(article.scheduled_at) <= local_now()
    return False


@bp.route("/")
def landing():
    return render_template("public/landing.html")


@bp.route("/como-funciona")
def how():
    return render_template(
        "public/simple.html",
        title="Como funciona",
        kicker="O aplicativo",
        lead="Um acompanhante de ciclo no celular ou no computador, com os dados sob o seu controle.",
        paragraphs=[
            "Você informa a data da última menstruação e a duração média do ciclo. O Iris estima a próxima menstruação, a janela fértil e a ovulação.",
            "No calendário, dá para registrar início e fim do período, fluxo, humor e sintomas. Os artigos explicam as fases do ciclo em linguagem direta.",
            "Há também lembretes, bloqueio com PIN e a opção de exportar ou apagar tudo.",
        ],
    )


@bp.route("/privacidade")
def privacy():
    return render_template("public/privacy.html")


@bp.route("/termos")
def terms():
    return render_template(
        "public/simple.html",
        title="Termos de uso",
        kicker="Protótipo acadêmico",
        lead="O Iris é um trabalho de conclusão de curso, não um serviço médico nem um canal oficial do governo.",
        paragraphs=[
            "As previsões do ciclo são estimativas educativas. Decisões de saúde pedem uma profissional.",
            "Os telefones e endereços de serviços de apoio são exemplos para o protótipo e precisam ser confirmados em fontes oficiais, como o gov.br e o telefone 180.",
            "Autoras: Diana Chrisley Silva do Nascimento e Ingrid Paula Tavares da Silva.",
        ],
    )


@bp.route("/ajuda")
def help_page():
    return render_template(
        "public/simple.html",
        title="Ajuda",
        kicker="Uso do ciclo",
        lead="Respostas curtas sobre a conta, o calendário e os seus dados.",
        paragraphs=[
            "Esqueceu a senha? Na entrada, escolha recuperar senha. O protótipo gera o link localmente, sem enviar e-mail para um serviço externo.",
            "Para corrigir um ciclo, registre o início e o fim de cada menstruação. A estimativa passa a usar o registro mais recente.",
            "Em Configurações você exporta um arquivo com os seus dados ou apaga a conta.",
        ],
    )


@bp.route("/baixar")
def install():
    return render_template(
        "public/simple.html",
        title="Usar no celular",
        kicker="Web e telefone",
        lead="O Iris é um site que funciona no navegador e pode ser adicionado à tela de início.",
        paragraphs=[
            "No Android, abra o Chrome, o menu do navegador e escolha instalar o app ou adicionar à tela inicial.",
            "No iPhone, abra no Safari, toque em Compartilhar e depois em Adicionar à Tela de Início.",
            "No computador, use o mesmo endereço. A sua conta acompanha os registros nos dois lugares.",
        ],
    )


@bp.route("/blog")
def blog():
    articles = [item for item in _public_query().all() if _visible(item)]
    return render_template("public/blog.html", articles=articles)


@bp.route("/blog/<slug>")
def blog_detail(slug):
    article = Article.query.filter_by(slug=slug).first()
    if article is None or not _visible(article):
        abort(404)
    return render_template("public/article.html", article=article)
