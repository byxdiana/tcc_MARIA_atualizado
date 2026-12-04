from datetime import date, datetime

MESES = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]
DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
DIAS_CURTOS_CAL = ["D", "S", "T", "Q", "Q", "S", "S"]


def data_amigavel(d: date) -> str:
    return f"{DIAS[d.weekday()].capitalize()}, {d.day} de {MESES[d.month - 1]}"


def data_breve(d: date) -> str:
    return f"{d.day} {MESES[d.month - 1][:3]}"


def data_curta(d: date | datetime) -> str:
    if isinstance(d, datetime):
        d = d.date()
    return d.strftime("%d/%m/%Y")


def hora_curta(d: datetime) -> str:
    return d.strftime("%H:%M")


def mes_titulo(year: int, month: int) -> str:
    return f"{MESES[month - 1].capitalize()} {year}"


def numero_pt(n: int | float) -> str:
    if isinstance(n, float) and not n.is_integer():
        texto = f"{n:,.1f}"
    else:
        texto = f"{int(n):,}"
    return texto.replace(",", ".")
