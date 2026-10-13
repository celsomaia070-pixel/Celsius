import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from unicodedata import category, normalize

from core.business_records import BusinessRecord, BusinessRecordService, get_business_record_service
from core.module_tool_access import protect_service, protect_source
from core.modules import MODULE_AGENDA
from core.operation_control import check_control

ACTIVE_AGENDA_STATUSES = {"", "Agendado", "Confirmado", "Remarcar"}
DONE_AGENDA_STATUSES = {"Concluido", "Cancelado"}
DEFAULT_REMINDER_MINUTES = 15

_CLOCK_SUFFIX = r"(?: ([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?)?"
_STANDARD_DMY = re.compile(r"([0-9]{2})/([0-9]{2})/([0-9]{4})" + _CLOCK_SUFFIX)
_STANDARD_ISO = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})" + _CLOCK_SUFFIX)
_STANDARD_TIME = re.compile(r"([0-9]{2}):([0-9]{2})")


@dataclass(frozen=True)
class AgendaEvent:
    id: str
    title: str
    starts_at: datetime
    status: str
    reminder_minutes: int
    event_type: str = "Outro"
    customer: str = ""
    responsible: str = ""
    location: str = ""
    notes: str = ""
    reminder_sent_at: str = ""

    @property
    def reminder_at(self) -> datetime:
        return self.starts_at - timedelta(minutes=self.reminder_minutes)


@protect_service("agenda")
class AgendaService:
    """Visão de agenda sobre os registros empresariais modulares."""

    def __init__(self, record_service: BusinessRecordService | None = None):
        self.record_service = record_service or get_business_record_service()

    def list_events(self, *, include_done: bool = False) -> list[AgendaEvent]:
        events = []
        for record in self.record_service.list_by_module(MODULE_AGENDA):
            check_control()
            event = self._event_from_record(record)
            if event is None:
                continue
            if not include_done and event.status in DONE_AGENDA_STATUSES:
                continue
            events.append(event)
        return sorted(events, key=lambda event: event.starts_at)

    def list_events_between(
        self,
        start: date,
        end: date,
        *,
        include_done: bool = False,
    ) -> list[AgendaEvent]:
        if end < start:
            raise ValueError("A data final deve ser igual ou posterior à inicial.")
        records = self.record_service.list_agenda_in_range(start, end, include_done=include_done)
        events = []
        for record in records:
            check_control()
            event = self._event_from_record(record)
            if event is None:
                continue
            if not include_done and event.status in DONE_AGENDA_STATUSES:
                continue
            if start <= event.starts_at.date() <= end:
                events.append(event)
        return sorted(events, key=lambda event: event.starts_at)

    def list_events_page(
        self,
        *,
        search: str = "",
        status: str = "",
        start: date | None = None,
        end: date | None = None,
        include_done: bool = True,
        limit: int = 50,
        offset: int = 0,
        count_matches: bool = False,
    ) -> dict:
        from core.query_page import page_bounds

        if (start is None) != (end is None):
            raise ValueError("Informe as duas datas do intervalo.")
        if start is not None and end is not None and end < start:
            raise ValueError("A data final deve ser igual ou posterior à inicial.")
        limit, offset = page_bounds(limit, offset)
        view = self.record_service.read_agenda_page(
            search=search,
            status=status,
            start=start,
            end=end,
            include_done=include_done,
            limit=limit,
            offset=offset,
            count_matches=count_matches,
        )
        events = []
        for record in view.page.items:
            check_control()
            event = self._event_from_record(record)
            if event is not None:
                events.append(event)
        return {
            "items": events,
            "offset": view.page.offset,
            "limit": view.page.limit,
            "has_more": view.page.has_more,
            "next_offset": (view.page.offset + len(events) if view.page.has_more else None),
            "metrics": {"total": view.total, "active": view.active},
            "filtered_count": view.filtered_count,
        }

    def upcoming(self, *, now: datetime | None = None, days: int = 14) -> list[AgendaEvent]:
        now = now or datetime.now()
        until = now + timedelta(days=days)
        return [
            event
            for event in self.list_events()
            if now <= event.starts_at <= until and event.status in ACTIVE_AGENDA_STATUSES
        ]

    def due_reminders(self, *, now: datetime | None = None) -> list[AgendaEvent]:
        now = now or datetime.now()
        events = []
        for record in self.record_service.list_due_agenda_records(now):
            check_control()
            event = self._event_from_record(record)
            if (
                event is not None
                and event.status in ACTIVE_AGENDA_STATUSES
                and not event.reminder_sent_at
                and event.reminder_at <= now <= event.starts_at + timedelta(hours=12)
            ):
                events.append(event)
        return sorted(events, key=lambda event: event.starts_at)

    def mark_reminded(self, event_id: str, *, when: datetime | None = None) -> bool:
        record = self.record_service.get(event_id)
        if record is None or record.module_id != MODULE_AGENDA:
            return False
        fields = dict(record.fields)
        fields["lembrete_enviado_em"] = (when or datetime.now()).strftime("%d/%m/%Y %H:%M")
        self.record_service.save_record(MODULE_AGENDA, record.title, fields, record_id=record.id)
        return True

    def prompt_context(self, *, now: datetime | None = None, limit: int = 8) -> str:
        events = self.upcoming(now=now, days=30)[:limit]
        if not events:
            return (
                "## Agenda Local\n"
                "O Celsius tem acesso local a agenda, mas nao ha compromissos futuros cadastrados."
            )

        lines = [
            "## Agenda Local",
            "O Celsius tem acesso local aos compromissos cadastrados abaixo.",
            "Use estes dados quando o usuario perguntar sobre agenda, prazos, consultas, visitas ou lembretes.",
        ]
        for event in events:
            details = [
                event.starts_at.strftime("%d/%m/%Y %H:%M"),
                event.status or "Agendado",
            ]
            if event.customer:
                details.append(f"cliente: {event.customer}")
            if event.responsible:
                details.append(f"responsavel: {event.responsible}")
            if event.location:
                details.append(f"local: {event.location}")
            lines.append(f"- {event.title}: {' | '.join(details)}")
        return "\n".join(lines)

    def _event_from_record(self, record: BusinessRecord) -> AgendaEvent | None:
        fields = record.fields
        starts_at = parse_agenda_datetime(fields.get("data_hora", ""))
        if starts_at is None:
            return None
        return AgendaEvent(
            id=record.id,
            title=record.title,
            starts_at=starts_at,
            status=fields.get("status", "Agendado").strip() or "Agendado",
            reminder_minutes=_parse_int(
                fields.get("lembrete_minutos", ""), DEFAULT_REMINDER_MINUTES
            ),
            event_type=fields.get("tipo", "Outro").strip() or "Outro",
            customer=fields.get("cliente", "").strip(),
            responsible=fields.get("responsavel", "").strip(),
            location=fields.get("local", "").strip(),
            notes=fields.get("observacoes", "").strip(),
            reminder_sent_at=fields.get("lembrete_enviado_em", "").strip(),
        )


def parse_agenda_datetime(value: str, *, today: date | None = None) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None

    normalized = _strip_accents(raw).replace("T", " ").replace(" as ", " ")
    base_day = today or date.today()
    # Evita tentativas/exceções para datas comuns; strptime mantém os formatos legados.
    if len(normalized) in {10, 16, 19}:
        for expression, order in ((_STANDARD_DMY, (2, 1, 0)), (_STANDARD_ISO, (0, 1, 2))):
            match = expression.fullmatch(normalized)
            if match:
                parts = match.groups()
                year, month, day = (int(parts[index]) for index in order)
                hour, minute, second = (int(part or 0) for part in parts[3:])
                try:
                    return datetime(year, month, day, hour, minute, second)
                except ValueError:
                    return None
    if len(normalized) == 5:
        match = _STANDARD_TIME.fullmatch(normalized)
        if match:
            try:
                return datetime(
                    base_day.year, base_day.month, base_day.day, int(match[1]), int(match[2])
                )
            except ValueError:
                return None
    formats = (
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%y %H:%M",
        "%d/%m/%Y",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%H:%M",
    )
    for fmt in formats:
        try:
            parsed = datetime.strptime(normalized, fmt)
        except ValueError:
            continue
        if fmt == "%H:%M":
            return datetime.combine(base_day, parsed.time())
        return parsed
    return None


def agenda_date_range(
    period: str = "",
    start: str = "",
    end: str = "",
    *,
    today: date | None = None,
) -> tuple[date, date] | None:
    """Datas civis inclusivas; não confundir amanhã com as próximas 24 horas."""
    today = today or date.today()
    period = _strip_accents(period).lower().replace("_", " ").strip()
    if period and (start or end):
        raise ValueError("Use um período relativo ou duas datas, sem combiná-los.")
    if period == "hoje":
        return today, today
    if period == "amanha":
        tomorrow = today + timedelta(days=1)
        return tomorrow, tomorrow
    if period == "esta semana":
        monday = today - timedelta(days=today.weekday())
        return monday, monday + timedelta(days=6)
    if period == "este mes":
        return today.replace(day=1), today.replace(day=monthrange(today.year, today.month)[1])
    if period:
        raise ValueError("Período não reconhecido: use hoje, amanhã, esta semana ou este mês.")
    if not start and not end:
        return None

    def civil_date(value):
        for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(value.strip(), fmt).date()
            except ValueError:
                continue
        raise ValueError("Informe as duas datas no formato DD/MM/AAAA ou AAAA-MM-DD.")

    first, last = civil_date(start), civil_date(end)
    if last < first:
        raise ValueError("A data final deve ser igual ou posterior à inicial.")
    return first, last


def _parse_int(value: str, default: int) -> int:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return max(0, parsed)


def _strip_accents(value: str) -> str:
    decomposed = normalize("NFD", value)
    return "".join(char for char in decomposed if category(char) != "Mn")


_agenda_service: AgendaService | None = None


@protect_source("agenda")
def get_agenda_service() -> AgendaService:
    global _agenda_service
    if _agenda_service is None:
        _agenda_service = AgendaService()
    return _agenda_service


def reset_agenda_service():
    global _agenda_service
    _agenda_service = None
