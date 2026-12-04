"""Dados de demonstração do TCC. Credenciais só para o protótipo local."""

from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import (
    AggregateMetric,
    Article,
    CycleProfile,
    EducationContent,
    Period,
    ProtectiveMeasure,
    Reminder,
    Setting,
    SupportPlace,
    User,
    WeeklyUsage,
)
from app.security import clean_html
from app.timeutil import TZ, local_today

DEMO_PASSWORD_APP = "iris-demo-2026"
DEMO_PASSWORD_ADMIN = "iris-admin-2026"
DEMO_PASSWORD_EDITOR = "iris-editor-2026"
DEMO_ADMIN_EMAIL = "ana.duarte@instituicao.org.br"
DEMO_EDITOR_EMAIL = "bruna.lima@instituicao.org.br"
DEMO_EDITOR_2_EMAIL = "carla.mendes@instituicao.org.br"
DEMO_APP_EMAIL = "maria@email.com"
DEMO_ADMIN_TOTP = "JBSWY3DPEHPK3PXP"
DEMO_EDITOR_TOTP = "KRSXG5CTMVRXEZLU"
DEMO_EDITOR_2_TOTP = "MFZWIZLBNRSXK4TU"


def _p(paragraphs: list[str]) -> str:
    return clean_html("".join(f"<p>{item}</p>" for item in paragraphs))


def seed_all() -> None:
    if User.query.filter_by(email=DEMO_ADMIN_EMAIL).first():
        return

    ana = _staff("Ana Duarte", DEMO_ADMIN_EMAIL, DEMO_PASSWORD_ADMIN, "admin", DEMO_ADMIN_TOTP)
    bruna = _staff("Bruna Lima", DEMO_EDITOR_EMAIL, DEMO_PASSWORD_EDITOR, "editor", DEMO_EDITOR_TOTP)
    carla = _staff("Carla Mendes", DEMO_EDITOR_2_EMAIL, DEMO_PASSWORD_EDITOR, "editor", DEMO_EDITOR_2_TOTP)
    maria = User(name="Maria", email=DEMO_APP_EMAIL, role="app", discreet_notifications=True)
    maria.set_password(DEMO_PASSWORD_APP)
    db.session.add_all([ana, bruna, carla, maria])
    db.session.flush()

    today = local_today()
    start = today - timedelta(days=7)
    profile = CycleProfile(
        user_id=maria.id,
        last_period_start=start,
        cycle_length=28,
        period_length=5,
        irregular=False,
        onboarding_done=True,
    )
    db.session.add(profile)
    db.session.add(
        Period(
            user_id=maria.id,
            start_date=start,
            end_date=start + timedelta(days=4),
        )
    )
    for kind, enabled in (("menstruacao", True), ("fertil", False), ("registro", True)):
        db.session.add(Reminder(user_id=maria.id, kind=kind, enabled=enabled, hour=9, minute=0))

    articles = [
        (
            "Entenda as fases do seu ciclo",
            "Ciclo",
            "fases,hormônios",
            "lilac",
            ana,
            2310,
            datetime(2026, 11, 2, 13, 58, tzinfo=TZ),
            [
                "O ciclo menstrual tem quatro fases: menstrual, folicular, ovulatória e lútea. Cada uma mexe com os hormônios de um jeito, e isso pode mudar sua energia, seu humor e seu corpo.",
                "A fase folicular começa no primeiro dia da menstruação e vai até a ovulação. É comum sentir mais disposição nesses dias.",
                "A previsão do Iris é uma estimativa a partir dos seus registros. Ciclos fora do padrão, anticoncepcional e condições de saúde mudam as datas. Este texto não substitui orientação de uma profissional de saúde.",
            ],
        ),
        (
            "Cólicas: o que ajuda",
            "Sintomas",
            "cólica,dor",
            "rose",
            bruna,
            1150,
            datetime(2026, 10, 30, 11, 0, tzinfo=TZ),
            [
                "A cólica menstrual é comum. Calor na barriga, descanso e movimento leve ajudam muita gente.",
                "Procure um serviço de saúde se a dor impedir o dia a dia, piorar a cada ciclo ou vier com sangramento muito intenso.",
            ],
        ),
        (
            "Saúde íntima no dia a dia",
            "Saúde íntima",
            "higiene,cuidado",
            "lilac",
            ana,
            860,
            datetime(2026, 10, 29, 9, 0, tzinfo=TZ),
            [
                "A vulva se equilibra sozinha na maior parte do tempo. Sabonete neutro só por fora e algodão que deixa a pele respirar são cuidados simples.",
                "Corrimento com odor forte, coceira ou dor para urinar merecem avaliação. Evite ducha interna.",
            ],
        ),
        (
            "TPM ou TDPM?",
            "Sintomas",
            "tpm,humor",
            "rose",
            carla,
            740,
            datetime(2026, 10, 27, 16, 0, tzinfo=TZ),
            [
                "A TPM reúne mudanças de humor, sono e corpo na fase lútea. O TDPM é mais intenso e atrapalha estudo, trabalho ou relações.",
                "Registrar o humor ao longo dos ciclos ajuda a perceber um padrão para conversar com uma profissional.",
            ],
        ),
        (
            "Higiene menstrual sustentável",
            "Higiene",
            "coletor,absorvente",
            "green",
            bruna,
            510,
            datetime(2026, 10, 20, 10, 0, tzinfo=TZ),
            [
                "Coletor, calcinha absorvente e absorvente de pano são opções reutilizáveis. O melhor método é o que cabe na sua rotina e no seu bolso.",
                "Lave as mãos antes de trocar o produto e siga o tempo de uso indicado pelo fabricante.",
            ],
        ),
        (
            "Quando procurar o médico",
            "Consulta",
            "sinais,saúde",
            "lilac",
            ana,
            430,
            datetime(2026, 10, 12, 15, 0, tzinfo=TZ),
            [
                "Vale buscar atendimento diante de sangramento entre ciclos, atraso fora do seu padrão, dor forte ou sintomas que te preocupam.",
                "Você não precisa estar no limite para pedir ajuda. Levar o calendário do ciclo deixa a consulta mais concreta.",
            ],
        ),
    ]
    for title, category, tags, cover, author, reads, updated, paragraphs in articles:
        row = Article(
            title=title,
            slug=_slug(title),
            summary=paragraphs[0][:180],
            body_html=_p(paragraphs),
            category=category,
            status="published",
            tags=tags,
            cover_style=cover,
            cover_alt=f"Ilustração suave para o artigo {title}",
            read_minutes=4,
            read_count=reads,
            author_id=author.id,
            published_at=updated,
            updated_at=updated,
            created_at=updated,
        )
        db.session.add(row)

    db.session.add(
        Article(
            title="Alimentação e o ciclo",
            slug="alimentacao-e-o-ciclo",
            summary="Rascunho sobre fome, ferro e energia ao longo do mês.",
            body_html=_p(
                [
                    "Algumas pessoas sentem mais fome na fase lútea. Comer com regularidade e incluir ferro quando a menstruação é intensa faz diferença.",
                ]
            ),
            category="Ciclo",
            status="draft",
            tags="alimentação",
            cover_style="green",
            cover_alt="",
            author_id=bruna.id,
            updated_at=datetime(2026, 11, 1, 18, 0, tzinfo=TZ),
        )
    )

    lessons = [
        (
            "Tipos de violência e sinais de alerta",
            "Sinais",
            1204,
            [
                "Violência nem sempre deixa marca visível. Controle de dinheiro, isolamento da família, humilhação e medo constante também são formas de violência.",
                "Ciúme que vira vigilância, ameaça e destruição de objetos são sinais para levar a sério. A responsabilidade é de quem agride, nunca de quem sofre.",
                "Se for seguro, converse com alguém de confiança e conheça a Central de Atendimento à Mulher, no telefone 180, que funciona 24 horas.",
            ],
        ),
        (
            "Lei Maria da Penha",
            "Direitos",
            980,
            [
                "A Lei 11.340/2006, conhecida como Lei Maria da Penha, cria mecanismos para prevenir e enfrentar a violência doméstica e familiar contra a mulher.",
                "Ela prevê medidas protetivas de urgência, que podem determinar o afastamento da pessoa agressora e a proteção da casa.",
                "O texto oficial está no Planalto. Em situação urgente, ligue 180 ou 190.",
            ],
        ),
        (
            "Como pedir uma medida protetiva",
            "Direitos",
            640,
            [
                "A medida protetiva de urgência pode ser pedida na delegacia, no Ministério Público ou direto no juizado. Não é preciso advogada para começar.",
                "A Defensoria Pública atende quem não pode pagar um advogado. Leve um documento seu, se for seguro carregar.",
                "Este roteiro é informativo. Quem confirma o caminho na sua cidade é o serviço oficial ou o 180.",
            ],
        ),
        (
            "Cuidar de si enquanto busca ajuda",
            "Cuidado",
            410,
            [
                "Buscar ajuda no seu tempo é válido. Um plano simples: um número memorizado, uma pessoa de confiança e um lugar para onde ir se precisar sair de casa.",
                "O Iris não guarda esta leitura no seu histórico de apoio identificável. Use Sair rápido se alguém se aproximar.",
            ],
        ),
    ]
    for title, category, reads, paragraphs in lessons:
        db.session.add(
            EducationContent(
                title=title,
                slug=_slug(title),
                summary=paragraphs[0][:180],
                body_html=_p(paragraphs),
                category=category,
                status="published",
                read_count=reads,
                read_minutes=5,
                author_id=ana.id,
            )
        )

    hours_24 = [
        {"label": "Segunda a sexta", "hours": "24 horas"},
        {"label": "Sábado", "hours": "24 horas"},
        {"label": "Domingo e feriados", "hours": "24 horas"},
    ]
    hours_commercial = [
        {"label": "Segunda a sexta", "hours": "8h às 17h"},
        {"label": "Sábado", "hours": "fechado"},
        {"label": "Domingo e feriados", "hours": "fechado"},
    ]
    note = "Dado de demonstração do TCC. Confirme pelo 180 ou no gov.br antes de se deslocar."
    places = [
        ("Casa da Mulher Brasileira", "Acolhimento", "(85) 3108-2999", "60415-000", "Fortaleza", "CE", "R. Tabuleiro do Norte, s/n · Couto Fernandes", -3.7436, -38.5267, hours_24, True),
        ("Delegacia de Defesa da Mulher", "Delegacia", "180", "60110-000", "Fortaleza", "CE", "Atendimento especializado — confirme o endereço atual", -3.7319, -38.5267, hours_24, True),
        ("Defensoria Pública do Estado do Ceará", "Defensoria", "(85) 3101-3437", "60015-000", "Fortaleza", "CE", "Centro, Fortaleza", -3.7275, -38.5276, hours_commercial, True),
        ("CRAM Centro de Referência", "Acolhimento", "180", "60165-121", "Fortaleza", "CE", "Atendimento psicossocial de demonstração", -3.7550, -38.5040, hours_commercial, True),
        ("Núcleo de referência de Sobral", "Acolhimento", "180", "62010-000", "Sobral", "CE", "Exemplo em outra cidade para calcular distância", -3.6880, -40.3497, hours_commercial, False),
    ]
    for name, kind, phone, cep, city, state, address, lat, lng, hours, active in places:
        place = SupportPlace(
            name=name,
            kind=kind,
            phone=phone,
            cep=cep,
            city=city,
            state=state,
            address=address,
            lat=lat,
            lng=lng,
            active=active,
            notes=note,
            phone_checked_at=datetime(2026, 10, 28).date(),
            phone_checked_by_id=ana.id,
        )
        place.hours = hours
        db.session.add(place)

    measures = [
        (
            "Lei Maria da Penha",
            "Lei federal que protege mulheres contra violência doméstica e familiar.",
            "Lei 11.340/2006",
            "Planalto",
            "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2006/lei/l11340.htm",
            [
                "A lei define formas de violência física, psicológica, sexual, patrimonial e moral no âmbito doméstico e familiar.",
                "Ela permite medidas protetivas de urgência e integra a rede de atendimento.",
                "Leia o texto na fonte oficial. O Iris apenas aponta o caminho.",
            ],
        ),
        (
            "Ligue 180",
            "Central de Atendimento à Mulher, 24 horas, todos os dias.",
            "Serviço público federal",
            "Ministério dos Direitos Humanos e da Cidadania",
            "https://www.gov.br/mdh/pt-br",
            [
                "O 180 orienta, registra relatos e encaminha para a rede de atendimento. A ligação é gratuita.",
                "Se houver risco imediato, ligue também para 190.",
            ],
        ),
        (
            "Medida protetiva de urgência",
            "Pedido para afastar a pessoa agressora e proteger a casa e a família.",
            "Lei 11.340/2006, art. 18 e seguintes",
            "Planalto",
            "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2006/lei/l11340.htm",
            [
                "A autoridade judicial pode decidir em caráter de urgência. O pedido pode começar na delegacia.",
                "Guarde o número do procedimento em um lugar seguro, fora do alcance de quem agride.",
            ],
        ),
        (
            "Defensoria Pública",
            "Orientação jurídica gratuita para quem não pode pagar advogada.",
            "Constituição Federal, art. 134",
            "Defensoria Pública da União",
            "https://www.dpu.def.br/",
            [
                "A Defensoria atua na defesa de direitos humanos e pode orientar sobre violência doméstica.",
                "Procure a unidade do seu estado. Os horários variam e devem ser confirmados.",
            ],
        ),
    ]
    for title, summary, law, source, url, paragraphs in measures:
        db.session.add(
            ProtectiveMeasure(
                title=title,
                summary=summary,
                law_reference=law,
                source_name=source,
                source_url=url,
                body_html=_p(paragraphs),
                status="published",
                verified_at=datetime(2026, 10, 28).date(),
            )
        )

    for key, label, value, delta, sample, hint in (
        ("ativas", "Usuárias ativas", 12480, "+8% vs. mês anterior", 12480, ""),
        ("registros", "Registros de ciclo", 48210, "+5%", 48210, ""),
        ("apoio", "Acessos à área de apoio", 1932, "agregado, sem identificação", 1932, ""),
        ("lidos", "Artigos lidos", 9870, "+12%", 9870, ""),
        ("grupo_pequeno", "Grupo pequeno (teste)", 4, "amostra insuficiente", 4, ""),
    ):
        db.session.add(
            AggregateMetric(
                key=key,
                label=label,
                value=value,
                delta_label=delta,
                sample_size=sample,
                hint=hint,
            )
        )

    for index, height in enumerate([42, 55, 48, 63, 58, 70, 52, 74, 61, 80, 72, 96], start=1):
        db.session.add(WeeklyUsage(position=index, sessions=height, sample_size=8000))

    for key, value in (
        ("min_group", "20"),
        ("session_timeout_min", "15"),
        ("institution_name", "Iris"),
    ):
        db.session.add(Setting(key=key, value=value))

    db.session.commit()


def _staff(name, email, password, role, secret) -> User:
    user = User(name=name, email=email, role=role, totp_secret=secret, last_login_at=datetime.now(timezone.utc))
    user.set_password(password)
    return user


def _slug(title: str) -> str:
    from app.security import slugify

    return slugify(title)
