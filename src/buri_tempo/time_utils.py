"""Utilitários de tempo em UTC e conversão para America/Sao_Paulo."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from buri_tempo.config import OPERATIONAL_WINDOW_HOURS, TIMEZONE_LOCAL

UTC = timezone.utc


def _load_local_tz() -> tzinfo:
    try:
        return ZoneInfo(TIMEZONE_LOCAL)
    except ZoneInfoNotFoundError:
        # Fallback seguro para Windows sem pacote tzdata instalado.
        # Desde 2019 o Brasil não adota horário de verão (America/Sao_Paulo = UTC-3).
        return timezone(timedelta(hours=-3), name="BRT")


LOCAL_TZ = _load_local_tz()


def utc_now() -> datetime:
    return datetime.now(tz=UTC).replace(microsecond=0)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def format_utc(dt: datetime) -> str:
    return ensure_utc(dt).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: str) -> datetime:
    """Aceita ISO 8601 com 'Z' ou offset explícito e converte para UTC."""
    text = value.strip()
    if not text:
        raise ValueError("Data/hora UTC vazia.")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        raise ValueError("Data/hora deve incluir fuso explícito (ex.: Z ou +00:00).")
    return dt.astimezone(UTC)


def floor_hour_utc(dt: datetime) -> datetime:
    u = ensure_utc(dt)
    return u.replace(minute=0, second=0, microsecond=0)


def next_full_hour_utc(dt: datetime) -> datetime:
    u = ensure_utc(dt)
    floored = floor_hour_utc(u)
    if u == floored:
        return floored
    return floored + timedelta(hours=1)


def compute_due_slot_utc(now_utc: datetime, schedule_minute_utc: int = 10) -> datetime:
    """Retorna o último slot horário devido em UTC para o minuto configurado."""
    u = ensure_utc(now_utc).replace(second=0, microsecond=0)
    candidate = u.replace(minute=schedule_minute_utc)
    if u < candidate:
        candidate -= timedelta(hours=1)
    return candidate


def compute_next_due_slot_utc(now_utc: datetime, schedule_minute_utc: int = 10) -> datetime:
    due = compute_due_slot_utc(now_utc, schedule_minute_utc)
    return due + timedelta(hours=1)


def compute_operational_window(
    reference_utc: datetime, hours: int = OPERATIONAL_WINDOW_HOURS
) -> list[datetime]:
    """Janela operacional de até 168 h a partir da próxima hora cheia."""
    start = next_full_hour_utc(reference_utc)
    return [start + timedelta(hours=offset) for offset in range(hours)]


def interval_bounds(valid_at_utc: datetime, temporal_meaning: str) -> tuple[datetime, datetime]:
    """Para instantâneos início==fim; para métricas da hora anterior, [valid-1h, valid]."""
    end = ensure_utc(valid_at_utc)
    if temporal_meaning == "instant":
        return end, end
    return end - timedelta(hours=1), end


def latest_causal_availability(
    valid_at_utc: str, temporal_meaning: str, min_lead_hours: int = 0
) -> str:
    """Último instante em que uma previsão podia estar disponível sem conhecer o resultado.

    Para métricas da hora anterior, o limite é o início do intervalo, não o fim.
    """
    start, _ = interval_bounds(parse_utc(valid_at_utc), temporal_meaning)
    return format_utc(start - timedelta(hours=min_lead_hours))


def classify_temporal_relation(
    valid_at_utc: datetime, reference_utc: datetime, is_interval_variable: bool = False
) -> str:
    """Classifica relação temporal entre instante previsto e referência (coleta/publicação)."""
    v = ensure_utc(valid_at_utc)
    ref = ensure_utc(reference_utc)
    if is_interval_variable:
        interval_start = v - timedelta(hours=1)
        if v <= ref:
            return "past"
        if interval_start < ref < v:
            return "ongoing"
        return "ahead"
    if v < ref:
        return "past"
    if v == ref:
        return "ongoing"
    return "ahead"


def local_date_key(valid_at_utc: datetime, is_precipitation_end: bool = False) -> str:
    """Data local (YYYY-MM-DD) em America/Sao_Paulo.

    Para chuva encerrada às 00h local, o intervalo pertence ao dia local anterior.
    """
    local_dt = ensure_utc(valid_at_utc).astimezone(LOCAL_TZ)
    if is_precipitation_end and local_dt.hour == 0 and local_dt.minute == 0:
        local_dt = local_dt - timedelta(seconds=1)
    return local_dt.strftime("%Y-%m-%d")


def local_time_label(valid_at_utc: datetime) -> str:
    return ensure_utc(valid_at_utc).astimezone(LOCAL_TZ).strftime("%H:%M")


def local_interval_label(valid_at_utc: datetime) -> str:
    end = ensure_utc(valid_at_utc).astimezone(LOCAL_TZ)
    start = end - timedelta(hours=1)
    return f"{start.strftime('%H:%M')}–{end.strftime('%H:%M')}"


def is_lead_ahead_for_precipitation(valid_at_utc: datetime, available_at_utc: datetime) -> bool:
    """Verdadeiro apenas se disponível antes ou no início do intervalo [valid-1h, valid]."""
    interval_start = ensure_utc(valid_at_utc) - timedelta(hours=1)
    return ensure_utc(available_at_utc) <= interval_start
