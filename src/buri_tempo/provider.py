"""Provedor Open-Meteo: construção de URL, HTTP sanitizado, Retry-After e validação estrita."""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Protocol

from buri_tempo.config import (
    OPEN_METEO_ENDPOINT_DEFAULT,
    POINTS,
    PRODUCTS,
    VARIABLES,
)
from buri_tempo.time_utils import classify_temporal_relation, format_utc


def build_open_meteo_url(
    point_id: str,
    product: str,
    endpoint: str = OPEN_METEO_ENDPOINT_DEFAULT,
    forecast_days: int = 8,
) -> str:
    """Monta URL Open-Meteo com um único parâmetro `hourly` e `timezone=GMT`."""
    if point_id not in POINTS:
        raise ValueError(f"Ponto inválido: {point_id}")
    if product not in PRODUCTS:
        raise ValueError(f"Produto inválido: {product}")

    pt = POINTS[point_id]
    prod = PRODUCTS[product]
    params: list[tuple[str, str]] = [
        ("latitude", f"{pt.latitude:.5f}"),
        ("longitude", f"{pt.longitude:.5f}"),
        ("timezone", "GMT"),
        ("timeformat", "unixtime"),
        ("forecast_days", str(forecast_days)),
        ("temperature_unit", "celsius"),
        ("wind_speed_unit", "kmh"),
        ("precipitation_unit", "mm"),
        ("hourly", ",".join(prod.variables)),
    ]
    if prod.api_model_param is not None:
        params.append(("models", prod.api_model_param))
    return f"{endpoint}?{urllib.parse.urlencode(params)}"


def sanitize_url(url: str) -> str:
    """Remove eventuais credenciais/tokens de query strings antes de gravar em log/DB."""
    parsed = urllib.parse.urlsplit(url)
    query_items = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    safe = [
        (k, "***" if k.lower() in {"apikey", "api_key", "token", "key", "secret"} else v)
        for k, v in query_items
    ]
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(safe), "")
    )


def parse_retry_after_seconds(value: str | None, now_utc: datetime | None = None) -> int | None:
    """Interpreta Retry-After em segundos ou data HTTP (RFC 9110)."""
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    if text.isdigit():
        return max(1, int(text))
    try:
        target = parsedate_to_datetime(text)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        ref = now_utc or datetime.now(tz=timezone.utc)
        delta = int(math.ceil((target.astimezone(timezone.utc) - ref).total_seconds()))
        return max(1, delta)
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class HttpResponse:
    status_code: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)
    media_type: str = "application/json"


class HttpTransport(Protocol):
    def get(self, url: str, timeout_seconds: float) -> HttpResponse: ...


class UrllibTransport:
    """Cliente HTTP padrão (stdlib) sem dependências externas."""

    def __init__(self, user_agent: str = "BuriTempo/0.2 (+uso-pessoal-nao-comercial)") -> None:
        self.user_agent = user_agent

    def get(self, url: str, timeout_seconds: float) -> HttpResponse:
        req = urllib.request.Request(
            url,
            method="GET",
            headers={
                "Accept": "application/json",
                "User-Agent": self.user_agent,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                body = resp.read()
                headers = {k.lower(): v for k, v in resp.headers.items()}
                media_type = resp.headers.get_content_type() or "application/json"
                return HttpResponse(
                    status_code=int(resp.status),
                    body=body,
                    headers=headers,
                    media_type=media_type,
                )
        except urllib.error.HTTPError as exc:
            body = exc.read() if exc.fp is not None else b""
            headers = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
            media_type = (
                exc.headers.get_content_type()
                if exc.headers is not None
                else "application/json"
            )
            return HttpResponse(
                status_code=int(exc.code),
                body=body,
                headers=headers,
                media_type=media_type or "application/json",
            )


@dataclass
class ValidatedHour:
    valid_at_utc: str
    temporal_relation: str
    values: dict[str, float | None]
    field_quality: dict[str, str]


@dataclass
class ValidationResult:
    ok: bool
    status: str  # "ok" | "partial" | "failed"
    returned_lat: float | None
    returned_lon: float | None
    elevation_m: float | None
    units: dict[str, str]
    hours: list[ValidatedHour]
    issues: list[str]
    issued_at_utc: str | None = None  # Sempre None sem comprovação explícita


def _is_finite_number(val: Any) -> bool:
    if isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        return math.isfinite(float(val))
    return False


def validate_open_meteo_payload(
    raw_body: bytes,
    product: str,
    fetched_at_utc: datetime,
) -> ValidationResult:
    """Valida JSON Open-Meteo isolando campos inválidos sem descartar séries utilizáveis.

    Regras:
    - Não converte null em zero.
    - Rejeita valores não finitos (NaN, Inf), fora dos limites físicos ou unidade errada.
    - Detecta horários repetidos e vetores desalinhados.
    - Nunca fabrica issued_at_utc a partir de generationtime_ms.
    """
    issues: list[str] = []
    prod = PRODUCTS[product]

    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return ValidationResult(
            ok=False,
            status="failed",
            returned_lat=None,
            returned_lon=None,
            elevation_m=None,
            units={},
            hours=[],
            issues=[f"JSON inválido: {exc}"],
        )

    if not isinstance(data, dict):
        return ValidationResult(
            ok=False,
            status="failed",
            returned_lat=None,
            returned_lon=None,
            elevation_m=None,
            units={},
            hours=[],
            issues=["Resposta JSON não é um objeto."],
        )

    if data.get("error") is True:
        reason = str(data.get("reason") or "erro reportado pela fonte")
        return ValidationResult(
            ok=False,
            status="failed",
            returned_lat=None,
            returned_lon=None,
            elevation_m=None,
            units={},
            hours=[],
            issues=[f"Fonte retornou erro: {reason}"],
        )

    hourly = data.get("hourly")
    hourly_units = data.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(hourly_units, dict):
        return ValidationResult(
            ok=False,
            status="failed",
            returned_lat=None,
            returned_lon=None,
            elevation_m=None,
            units={},
            hours=[],
            issues=["Campos obrigatórios 'hourly' ou 'hourly_units' ausentes."],
        )

    time_list = hourly.get("time")
    if not isinstance(time_list, list) or len(time_list) == 0:
        return ValidationResult(
            ok=False,
            status="failed",
            returned_lat=None,
            returned_lon=None,
            elevation_m=None,
            units={},
            hours=[],
            issues=["Vetor 'hourly.time' ausente ou vazio."],
        )

    returned_lat = float(data["latitude"]) if _is_finite_number(data.get("latitude")) else None
    returned_lon = float(data["longitude"]) if _is_finite_number(data.get("longitude")) else None
    elevation_m = float(data["elevation"]) if _is_finite_number(data.get("elevation")) else None

    # Verifica unidades e desalinhamento por variável
    usable_vars: dict[str, bool] = {}
    units: dict[str, str] = {}
    for var in prod.variables:
        spec = VARIABLES[var]
        raw_unit = hourly_units.get(var)
        if raw_unit is not None:
            units[var] = str(raw_unit)
        series = hourly.get(var)
        if series is None:
            usable_vars[var] = False
            issues.append(f"Variável '{var}' ausente na resposta.")
            continue
        if not isinstance(series, list):
            usable_vars[var] = False
            issues.append(f"Variável '{var}' não é uma lista.")
            continue
        if len(series) != len(time_list):
            usable_vars[var] = False
            issues.append(
                f"Vetor desalinhado em '{var}': {len(series)} itens vs {len(time_list)} horários."
            )
            continue
        if raw_unit is None or str(raw_unit) not in spec.accepted_units:
            usable_vars[var] = False
            issues.append(
                f"Unidade incompatível em '{var}': '{raw_unit}' (esperado: {spec.accepted_units})."
            )
            continue
        usable_vars[var] = True

    # Processa horários detectando duplicatas
    seen_timestamps: set[str] = set()
    hours: list[ValidatedHour] = []
    any_valid_value = False

    for idx, ts_raw in enumerate(time_list):
        if not _is_finite_number(ts_raw):
            issues.append(f"Timestamp inválido no índice {idx}.")
            continue
        try:
            dt = datetime.fromtimestamp(float(ts_raw), tz=timezone.utc).replace(microsecond=0)
        except (OSError, OverflowError, ValueError):
            issues.append(f"Timestamp fora do intervalo no índice {idx}.")
            continue
        valid_str = format_utc(dt)
        if valid_str in seen_timestamps:
            issues.append(f"Horário duplicado ignorado: {valid_str}.")
            continue
        seen_timestamps.add(valid_str)

        values: dict[str, float | None] = {}
        quality: dict[str, str] = {}
        for var in prod.variables:
            spec = VARIABLES[var]
            if not usable_vars.get(var, False):
                values[var] = None
                quality[var] = "invalid_series"
                continue
            raw_val = hourly[var][idx]
            if raw_val is None:
                values[var] = None
                quality[var] = "null"
                continue
            if not _is_finite_number(raw_val):
                values[var] = None
                quality[var] = "non_finite"
                issues.append(f"Valor não finito em '{var}' @ {valid_str}.")
                continue
            num = float(raw_val)
            if (spec.min_value is not None and num < spec.min_value) or (
                spec.max_value is not None and num > spec.max_value
            ):
                values[var] = None
                quality[var] = "out_of_range"
                issues.append(f"Valor fora do intervalo em '{var}' @ {valid_str}: {num}.")
                continue
            values[var] = num
            quality[var] = "ok"
            any_valid_value = True

        is_interval = product == "auto"
        temporal_rel = classify_temporal_relation(dt, fetched_at_utc, is_interval)
        hours.append(
            ValidatedHour(
                valid_at_utc=valid_str,
                temporal_relation=temporal_rel,
                values=values,
                field_quality=quality,
            )
        )

    if not hours or not any_valid_value:
        issues.append("Nenhum horário com valor numérico válido disponível.")
        return ValidationResult(
            ok=False,
            status="failed",
            returned_lat=returned_lat,
            returned_lon=returned_lon,
            elevation_m=elevation_m,
            units=units,
            hours=hours,
            issues=issues,
            issued_at_utc=None,
        )

    has_partial_issue = any(not usable_vars.get(v, False) for v in prod.variables) or any(
        "duplicado" in i or "não finito" in i or "fora do intervalo" in i for i in issues
    )
    status = "partial" if has_partial_issue else "ok"
    return ValidationResult(
        ok=True,
        status=status,
        returned_lat=returned_lat,
        returned_lon=returned_lon,
        elevation_m=elevation_m,
        units=units,
        hours=hours,
        issues=issues,
        issued_at_utc=None,
    )
