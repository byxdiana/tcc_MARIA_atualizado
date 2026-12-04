import calendar as calmod
from datetime import date, timedelta

from app.models import CycleProfile, DailyLog, Period

MOODS = ["Calma", "Irritada", "Sensível", "Animada", "Triste", "Cansada"]
HOME_CHIPS = ["Cólica", "Dor de cabeça", "Cansaço", "Calma", "Irritada"]
SYMPTOMS = ["Cólica", "Dor de cabeça", "Cansaço", "Inchaço", "Acne", "Dor nas costas", "Náusea"]
FLOWS = [
    ("nenhum", "Sem fluxo"),
    ("leve", "Leve"),
    ("moderado", "Moderado"),
    ("intenso", "Intenso"),
]
REMINDER_KINDS = [
    ("menstruacao", "Menstruação próxima", "Aviso alguns dias antes da data estimada."),
    ("fertil", "Janela fértil", "Aviso no início da janela estimada."),
    ("registro", "Registrar o dia", "Lembrete para anotar sintomas e fluxo."),
]


def clamp_cycle(length: int) -> int:
    return max(21, min(int(length), 45))


def clamp_period(length: int) -> int:
    return max(2, min(int(length), 10))


def anchor_date(profile: CycleProfile | None, periods: list[Period]) -> date | None:
    if periods:
        return max(periods, key=lambda item: item.start_date).start_date
    if profile and profile.last_period_start:
        return profile.last_period_start
    return None


def cycle_day_on(anchor: date, today: date, cycle_length: int) -> int:
    delta = (today - anchor).days
    if delta < 0:
        return 1
    return (delta % cycle_length) + 1


def next_period_date(anchor: date, today: date, cycle_length: int) -> date:
    delta = (today - anchor).days
    if delta < 0:
        return anchor
    cycles_passed = delta // cycle_length
    nxt = anchor + timedelta(days=(cycles_passed + 1) * cycle_length)
    return nxt


def phase_for(day: int, period_length: int, cycle_length: int) -> tuple[str, str]:
    ovulation_day = max(period_length + 1, cycle_length - 14)
    if day <= period_length:
        return "menstrual", "Fase menstrual"
    if day < ovulation_day:
        return "folicular", "Fase folicular"
    if day == ovulation_day:
        return "ovulacao", "Ovulação"
    return "lutea", "Fase lútea"


def snapshot(profile: CycleProfile | None, periods: list[Period], today: date) -> dict | None:
    anchor = anchor_date(profile, periods)
    if not profile or not anchor:
        return None
    length = profile.cycle_length or 28
    period_length = profile.period_length or 5
    day = cycle_day_on(anchor, today, length)
    key, label = phase_for(day, period_length, length)
    nxt = next_period_date(anchor, today, length)
    ovulation_day = max(period_length + 1, length - 14)
    return {
        "day": day,
        "phase_key": key,
        "phase": label,
        "next_date": nxt,
        "days_until": (nxt - today).days,
        "cycle_length": length,
        "period_length": period_length,
        "ovulation_day": ovulation_day,
        "irregular": profile.irregular,
        "anchor": anchor,
    }


def _daterange(start: date, end: date):
    cursor = start
    while cursor <= end:
        yield cursor
        cursor += timedelta(days=1)


def mark_month(profile: CycleProfile | None, periods: list[Period], year: int, month: int, today: date) -> dict[date, set[str]]:
    marks: dict[date, set[str]] = {}

    def add(day: date, label: str) -> None:
        marks.setdefault(day, set()).add(label)

    for period in periods:
        end = period.end_date or min(today, period.start_date + timedelta(days=(profile.period_length if profile else 5) - 1))
        if period.end_date is None and period.start_date <= today:
            end = today
        for day in _daterange(period.start_date, end):
            if day.year == year and day.month == month:
                add(day, "period")

    if not profile:
        return marks

    anchor = anchor_date(profile, periods)
    if not anchor:
        return marks

    length = profile.cycle_length or 28
    period_length = profile.period_length or 5
    ovulation_offset = max(period_length, length - 14)

    month_start = date(year, month, 1)
    if month == 12:
        month_end = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(year, month + 1, 1) - timedelta(days=1)

    first = anchor
    while first > month_start - timedelta(days=length):
        first -= timedelta(days=length)
    while first + timedelta(days=length) < month_start - timedelta(days=length):
        first += timedelta(days=length)

    cursor = first
    while cursor <= month_end + timedelta(days=length):
        ovulation = cursor + timedelta(days=ovulation_offset)
        fertile_start = ovulation - timedelta(days=5)
        fertile_end = ovulation + timedelta(days=1)
        for offset in range(period_length):
            day = cursor + timedelta(days=offset)
            if month_start <= day <= month_end and "period" not in marks.get(day, set()):
                if day >= today:
                    add(day, "predicted")
        day = fertile_start
        while day <= fertile_end:
            if month_start <= day <= month_end and "period" not in marks.get(day, set()) and "predicted" not in marks.get(day, set()):
                add(day, "ovulation" if day == ovulation else "fertile")
            day += timedelta(days=1)
        cursor += timedelta(days=length)
    return marks


def month_matrix(year: int, month: int, marks: dict[date, set[str]], today: date) -> list[list[dict]]:
    calendar = calmod.Calendar(firstweekday=6)
    weeks = []
    for week in calendar.monthdayscalendar(year, month):
        row = []
        for day_num in week:
            if day_num == 0:
                row.append({"day": 0})
                continue
            current = date(year, month, day_num)
            kinds = marks.get(current, set())
            row.append(
                {
                    "day": day_num,
                    "date": current,
                    "classes": sorted(kinds),
                    "today": current == today,
                }
            )
        weeks.append(row)
    return weeks


def open_period(user_id: int) -> Period | None:
    return (
        Period.query.filter_by(user_id=user_id, end_date=None)
        .order_by(Period.start_date.desc())
        .first()
    )


def log_for(user_id: int, day: date) -> DailyLog:
    row = DailyLog.query.filter_by(user_id=user_id, log_date=day).first()
    if row is None:
        row = DailyLog(user_id=user_id, log_date=day, symptoms_json="[]")
    return row


def default_reminders(user_id: int) -> list:
    from app.models import Reminder

    existing = {item.kind: item for item in Reminder.query.filter_by(user_id=user_id).all()}
    created = []
    for kind, _label, _help in REMINDER_KINDS:
        if kind not in existing:
            row = Reminder(user_id=user_id, kind=kind, enabled=kind != "fertil", hour=9, minute=0)
            created.append(row)
    return created


def progress_dots(snap: dict) -> list[dict]:
    dots = []
    ovulation = snap["ovulation_day"]
    for number in range(1, snap["cycle_length"] + 1):
        if number <= snap["period_length"]:
            kind = "period"
        elif number == ovulation:
            kind = "ovulation"
        elif ovulation - 5 <= number <= ovulation + 1:
            kind = "fertile"
        else:
            kind = "plain"
        dots.append({"n": number, "kind": kind, "today": number == snap["day"]})
    return dots


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    month += delta
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return year, month


def reminder_preview(kind: str, snap: dict | None, discreet: bool) -> str:
    if discreet:
        return "Você tem um lembrete hoje."
    if not snap:
        return "Ative o lembrete para receber o aviso neste aparelho."
    if kind == "menstruacao":
        return f"Próxima estimativa em {snap['days_until']} dias."
    if kind == "fertil":
        return "A janela fértil é calculada a partir do seu ciclo."
    return "Um toque para registrar como você está."
