"""Motor do arquivo meteorológico histórico (Etapa 03).

Reutiliza `payloads` (gzip + SHA-256), `budget_events`, `scheduler_state` e
`HttpTransport` da Etapa 02 sem jamais alterar ou misturar `prospective_live`.
"""

from __future__ import annotations

import calendar
import csv
import gzip
import hashlib
import io
import json
import math
import random
import sqlite3
import time
import urllib.error
import urllib.parse
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from buri_tempo import APP_VERSION, SCHEMA_VERSION
from buri_tempo.config import (
    ATTRIBUTIONS,
    CONFIG_VERSION,
    OPEN_METEO_VERIFIED_DATE,
    POINTS,
    POINT_IDS,
    Settings,
    VARIABLES,
)
from buri_tempo.provider import (
    HttpResponse,
    HttpTransport,
    UrllibTransport,
    parse_retry_after_seconds,
    sanitize_url,
)
from buri_tempo.storage import Repository, StorageError, sha256_bytes
from buri_tempo.time_utils import (
    LOCAL_TZ,
    format_utc,
    local_date_key,
    parse_utc,
    utc_now,
)

UTC = timezone.utc
ARCHIVE_ADAPTER_VERSION = "open-meteo-archive-v1"
COLLECTOR_RESERVED_DAILY_MARGIN = 40  # Reserva de margem para coletas horárias da Etapa 02


class ArchiveConflictError(RuntimeError):
    """Conflito de estado (HTTP 409)."""


class ArchiveValidationError(ValueError):
    """Filtro ou plano inválido (HTTP 422)."""


@dataclass(frozen=True)
class ArchiveSourceSpec:
    id: str
    label: str
    description: str
    endpoint: str
    models: tuple[str, ...]
    supports_leads: bool
    supports_run: bool
    default_variables: tuple[str, ...]
    attribution: str


ARCHIVE_SOURCES: dict[str, ArchiveSourceSpec] = {
    "reanalysis": ArchiveSourceSpec(
        id="reanalysis",
        label="Reanálise (ERA5 / Historical Weather)",
        description=(
            "Estimativa retrospectiva em grade (não é medição de estação). "
            "Pode incorporar observações posteriores ao instante estimado."
        ),
        endpoint="https://archive-api.open-meteo.com/v1/archive",
        models=("era5", "era5_land"),
        supports_leads=False,
        supports_run=False,
        default_variables=("temperature_2m", "precipitation"),
        attribution="ERA5 via Open-Meteo Historical Weather API (CC BY 4.0)",
    ),
    "stitched_forecast": ArchiveSourceSpec(
        id="stitched_forecast",
        label="Previsão histórica contínua (Historical Forecast)",
        description=(
            "Série contínua montada com trechos de rodadas arquivadas. "
            "Não assume antecedência única."
        ),
        endpoint="https://historical-forecast-api.open-meteo.com/v1/forecast",
        models=("ecmwf_ifs", "gfs_global", "icon_global", "gem_global"),
        supports_leads=False,
        supports_run=False,
        default_variables=("temperature_2m", "precipitation"),
        attribution="Open-Meteo Historical Forecast API (CC BY 4.0)",
    ),
    "fixed_lead_forecast": ArchiveSourceSpec(
        id="fixed_lead_forecast",
        label="Antecedência fixa (Previous Runs)",
        description=(
            "Previsões com antecedência nominal fixa de 1 a 7 dias (_previous_dayN, "
            "normalizado como nominal_lead_hours = 24 * N)."
        ),
        endpoint="https://previous-runs-api.open-meteo.com/v1/forecast",
        models=("ecmwf_ifs", "gfs_global", "icon_global", "gem_global"),
        supports_leads=True,
        supports_run=False,
        default_variables=("temperature_2m", "precipitation"),
        attribution="Open-Meteo Previous Runs API (CC BY 4.0)",
    ),
    "single_run_forecast": ArchiveSourceSpec(
        id="single_run_forecast",
        label="Rodada individual (Single Runs)",
        description=(
            "Previsão de uma única rodada identificada pelo horário de inicialização UTC. "
            "Preserva o horizonte real retornado."
        ),
        endpoint="https://single-runs-api.open-meteo.com/v1/forecast",
        models=("ecmwf_ifs", "gfs_global", "icon_global", "gem_global"),
        supports_leads=False,
        supports_run=True,
        default_variables=("temperature_2m", "precipitation"),
        attribution="Open-Meteo Single Runs API (CC BY 4.0)",
    ),
}

PROFILES: list[dict[str, Any]] = [
    {
        "id": "piloto",
        "label": "Piloto (diagnóstico)",
        "description": "Dois pontos × quatro serviços de referência (2026-06-01 a 2026-06-02). 8 chamadas nominais.",
        "nominalRequests": 8,
    },
    {
        "id": "base-climatica",
        "label": "Base climática (ERA5 mensal)",
        "description": "Reanálise ERA5 particionada por mês UTC (ex.: 1991–2020), inicialmente temperatura e chuva.",
        "nominalRequests": None,
    },
    {
        "id": "previsoes",
        "label": "Previsões por antecedência (Previous Runs)",
        "description": "Antecedências nominais de 24, 48 e 72 horas (ou 1–7 dias) particionadas por mês.",
        "nominalRequests": None,
    },
    {
        "id": "rodadas",
        "label": "Rodada individual (Single Runs)",
        "description": "Uma rodada UTC específica por chamada, preservando horizonte real retornado.",
        "nominalRequests": None,
    },
]


def _parse_iso_date(value: str, field_name: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except (AttributeError, ValueError) as exc:
        raise ArchiveValidationError(f"Data '{field_name}' inválida: use AAAA-MM-DD.") from exc


def _split_months(start: date, end: date) -> list[tuple[date, date]]:
    if end < start:
        raise ArchiveValidationError("Data final não pode ser anterior à data inicial.")
    blocks: list[tuple[date, date]] = []
    cur = start
    while cur <= end:
        last_day = calendar.monthrange(cur.year, cur.month)[1]
        month_end = date(cur.year, cur.month, last_day)
        block_end = min(month_end, end)
        blocks.append((cur, block_end))
        cur = block_end + timedelta(days=1)
    return blocks


def _canonical_signature(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_archive_url(
    source: str,
    model: str,
    point_id: str,
    fields: list[str],
    start_date: str = "",
    end_date: str = "",
    run_init_at_utc: str = "",
    nominal_lead_hours: int = -1,
) -> str:
    """Monta URL GET dos 4 serviços históricos Open-Meteo com um único `hourly`."""
    if source not in ARCHIVE_SOURCES:
        raise ArchiveValidationError(f"Fonte histórica inválida: {source}")
    if point_id not in POINTS:
        raise ArchiveValidationError(f"Ponto inválido: {point_id}")
    spec = ARCHIVE_SOURCES[source]
    pt = POINTS[point_id]

    if source == "fixed_lead_forecast" and nominal_lead_hours > 0:
        day_n = nominal_lead_hours // 24
        hourly_fields = [f"{f}_previous_day{day_n}" for f in fields]
    else:
        hourly_fields = list(fields)

    params: list[tuple[str, str]] = [
        ("latitude", f"{pt.latitude:.5f}"),
        ("longitude", f"{pt.longitude:.5f}"),
        ("timezone", "GMT"),
        ("timeformat", "unixtime"),
        ("temperature_unit", "celsius"),
        ("wind_speed_unit", "kmh"),
        ("precipitation_unit", "mm"),
        ("models", model),
        ("hourly", ",".join(hourly_fields)),
    ]
    if source == "single_run_forecast":
        run_dt = parse_utc(run_init_at_utc)
        params.append(("run", run_dt.strftime("%Y-%m-%dT%H:%M")))
    else:
        params.append(("start_date", start_date))
        params.append(("end_date", end_date))
    return f"{spec.endpoint}?{urllib.parse.urlencode(params)}"


def sanitize_csv_cell(value: Any) -> str:
    """Preserva vazio vs zero e neutraliza formula injection em células textuais CSV."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        if not math.isfinite(float(value)):
            return ""
        return str(value)
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _is_finite(val: Any) -> bool:
    if isinstance(val, bool):
        return False
    return isinstance(val, (int, float)) and math.isfinite(float(val))


def parse_archive_response(
    raw_body: bytes,
    source: str,
    requested_fields: list[str],
    nominal_lead_hours: int = -1,
) -> dict[str, Any]:
    """Valida JSON histórico isolando campos inválidos, preservando zero/negativos/null."""
    issues: list[str] = []
    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "issues": [f"JSON inválido: {exc}"], "series": {}}

    if not isinstance(data, dict) or data.get("error") is True:
        reason = data.get("reason") if isinstance(data, dict) else "objeto inválido"
        return {"ok": False, "issues": [f"Erro na resposta: {reason}"], "series": {}}

    hourly = data.get("hourly")
    hourly_units = data.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(hourly_units, dict):
        return {"ok": False, "issues": ["Campos hourly/hourly_units ausentes."], "series": {}}

    time_list = hourly.get("time")
    if not isinstance(time_list, list) or not time_list:
        return {"ok": False, "issues": ["Vetor hourly.time vazio ou ausente."], "series": {}}

    returned_lat = float(data["latitude"]) if _is_finite(data.get("latitude")) else None
    returned_lon = float(data["longitude"]) if _is_finite(data.get("longitude")) else None
    elevation_m = float(data["elevation"]) if _is_finite(data.get("elevation")) else None

    day_n = nominal_lead_hours // 24 if (source == "fixed_lead_forecast" and nominal_lead_hours > 0) else 0
    seen_times: set[str] = set()
    parsed_times: list[tuple[int, datetime, str]] = []
    duplicate_times = 0
    for idx, ts in enumerate(time_list):
        if not _is_finite(ts):
            issues.append(f"Timestamp inválido no índice {idx}.")
            continue
        dt = datetime.fromtimestamp(float(ts), tz=UTC).replace(microsecond=0)
        v_str = format_utc(dt)
        if v_str in seen_times:
            duplicate_times += 1
            continue
        seen_times.add(v_str)
        parsed_times.append((idx, dt, v_str))

    series_out: dict[str, dict[str, Any]] = {}
    for var in requested_fields:
        api_key = f"{var}_previous_day{day_n}" if day_n > 0 else var
        spec = VARIABLES.get(var)
        raw_series = hourly.get(api_key)
        raw_unit = hourly_units.get(api_key)

        if not isinstance(raw_series, list) or len(raw_series) != len(time_list):
            issues.append(f"Série '{api_key}' ausente ou desalinhada.")
            series_out[var] = {
                "unit": str(raw_unit or (spec.unit if spec else "")),
                "rows": [],
                "field_ok": False,
            }
            continue

        if spec is not None and raw_unit is not None and str(raw_unit) not in spec.accepted_units:
            issues.append(f"Unidade inesperada em '{api_key}': {raw_unit}")
            series_out[var] = {
                "unit": str(raw_unit),
                "rows": [],
                "field_ok": False,
            }
            continue

        rows = []
        for idx, dt, v_str in parsed_times:
            raw_val = raw_series[idx]
            if spec and spec.temporal_meaning != "instant":
                i_start = format_utc(dt - timedelta(hours=1))
                i_end = v_str
            else:
                i_start = v_str
                i_end = v_str

            if raw_val is None:
                rows.append((v_str, i_start, i_end, None, "null"))
                continue
            if not _is_finite(raw_val):
                rows.append((v_str, i_start, i_end, None, "non_finite"))
                continue
            num = float(raw_val)
            if spec is not None:
                if (spec.min_value is not None and num < spec.min_value) or (
                    spec.max_value is not None and num > spec.max_value
                ):
                    rows.append((v_str, i_start, i_end, None, "out_of_range"))
                    continue
            rows.append((v_str, i_start, i_end, num, "ok"))

        series_out[var] = {
            "unit": str(raw_unit or (spec.unit if spec else "")),
            "rows": rows,
            "field_ok": True,
        }

    return {
        "ok": True,
        "returned_lat": returned_lat,
        "returned_lon": returned_lon,
        "elevation_m": elevation_m,
        "duplicate_times": duplicate_times,
        "issues": issues,
        "series": series_out,
    }


def _compute_gaps(valid_set: set[str], expected_hours: list[str]) -> list[dict[str, Any]]:
    gaps: list[dict[str, Any]] = []
    gap_start: str | None = None
    gap_end: str | None = None
    duration = 0
    for h in expected_hours:
        if h not in valid_set:
            if gap_start is None:
                gap_start = h
                duration = 1
            else:
                duration += 1
            gap_end = h
        else:
            if gap_start is not None and gap_end is not None:
                gaps.append({"startUtc": gap_start, "endUtc": gap_end, "durationHours": duration})
                gap_start = None
                gap_end = None
                duration = 0
    if gap_start is not None and gap_end is not None:
        gaps.append({"startUtc": gap_start, "endUtc": gap_end, "durationHours": duration})
    return gaps


class ArchiveService:
    """Orquestrador de catálogo, planejamento, fila, consultas, cobertura e exportação."""

    def __init__(self, repo: Repository, settings: Settings) -> None:
        self.repo = repo
        self.settings = settings

    # ---------- Catálogo ----------

    def get_catalog(self) -> dict[str, Any]:
        conn = self.repo.connect()
        try:
            cap_rows = conn.execute(
                "SELECT * FROM archive_capabilities ORDER BY source, model, variable, nominal_lead_hours"
            ).fetchall()
        finally:
            conn.close()

        return {
            "verifiedDate": OPEN_METEO_VERIFIED_DATE,
            "sources": [
                {
                    "id": s.id,
                    "label": s.label,
                    "description": s.description,
                    "endpoint": s.endpoint,
                    "models": list(s.models),
                    "supportsLeads": s.supports_leads,
                    "supportsRun": s.supports_run,
                    "defaultVariables": list(s.default_variables),
                    "attribution": s.attribution,
                }
                for s in ARCHIVE_SOURCES.values()
            ],
            "profiles": PROFILES,
            "capabilities": [
                {
                    "id": str(r["id"]),
                    "source": str(r["source"]),
                    "model": str(r["model"]),
                    "variable": str(r["variable"]),
                    "nominalLeadHours": int(r["nominal_lead_hours"]),
                    "status": str(r["status"]),
                    "verifiedFromUtc": r["verified_from_utc"],
                    "verifiedToUtc": r["verified_to_utc"],
                    "checkedAtUtc": str(r["checked_at_utc"]),
                }
                for r in cap_rows
            ],
            "attributions": ATTRIBUTIONS,
        }

    # ---------- Planejamento (zero HTTP, zero escrita no preview) ----------

    def _build_plan_items(self, spec: dict[str, Any]) -> tuple[str, list[dict[str, Any]], list[str]]:
        profile = str(spec.get("profile") or "").strip()
        if profile not in {"piloto", "base-climatica", "previsoes", "rodadas"}:
            raise ArchiveValidationError(
                "Perfil inválido. Use 'piloto', 'base-climatica', 'previsoes' ou 'rodadas'."
            )

        raw_points = spec.get("points")
        if raw_points is None or raw_points == []:
            points = list(POINT_IDS)
        elif isinstance(raw_points, list):
            points = [str(p).strip() for p in raw_points]
        else:
            raise ArchiveValidationError("Campo 'points' deve ser uma lista.")
        for p in points:
            if p not in POINTS:
                raise ArchiveValidationError(f"Ponto inválido no plano: {p}")

        raw_fields = spec.get("fields")
        if not raw_fields:
            fields = ["temperature_2m", "precipitation"]
        else:
            fields = sorted({str(f).strip() for f in raw_fields})
        for f in fields:
            if f not in VARIABLES:
                raise ArchiveValidationError(f"Variável desconhecida: {f}")

        warnings: list[str] = []
        items: list[dict[str, Any]] = []

        if profile == "piloto":
            # 2 pontos × 4 serviços de referência da seção 3.2 (8 chamadas nominais)
            combos = [
                ("reanalysis", "era5", "2026-06-01", "2026-06-02", "", -1),
                ("stitched_forecast", "gfs_global", "2026-06-01", "2026-06-02", "", -1),
                ("fixed_lead_forecast", "gfs_global", "2026-06-01", "2026-06-02", "", 24),
                ("single_run_forecast", "ecmwf_ifs", "", "", "2026-06-01T00:00:00Z", -1),
            ]
            for pt in points:
                for src, mdl, s_dt, e_dt, run_utc, lead_h in combos:
                    sig_obj = {
                        "source": src,
                        "model": mdl,
                        "point_id": pt,
                        "lat": POINTS[pt].latitude,
                        "lon": POINTS[pt].longitude,
                        "config_version": CONFIG_VERSION,
                        "adapter_version": ARCHIVE_ADAPTER_VERSION,
                        "start_date": s_dt,
                        "end_date": e_dt,
                        "run_init_at_utc": run_utc,
                        "nominal_lead_hours": lead_h,
                        "fields": fields,
                    }
                    items.append(
                        {
                            "signature": _canonical_signature(sig_obj),
                            "source": src,
                            "model": mdl,
                            "pointId": pt,
                            "startDate": s_dt,
                            "endDate": e_dt,
                            "runInitAtUtc": run_utc,
                            "nominalLeadHours": lead_h,
                            "fields": fields,
                        }
                    )
        elif profile == "base-climatica":
            model = str(spec.get("model") or "era5").strip()
            if model not in ARCHIVE_SOURCES["reanalysis"].models:
                raise ArchiveValidationError(f"Modelo inválido para reanálise: {model}")
            start = _parse_iso_date(str(spec.get("startDate") or "1991-01-01"), "startDate")
            end = _parse_iso_date(str(spec.get("endDate") or "2020-12-31"), "endDate")
            months = _split_months(start, end)
            for pt in points:
                for m_start, m_end in months:
                    sig_obj = {
                        "source": "reanalysis",
                        "model": model,
                        "point_id": pt,
                        "lat": POINTS[pt].latitude,
                        "lon": POINTS[pt].longitude,
                        "config_version": CONFIG_VERSION,
                        "adapter_version": ARCHIVE_ADAPTER_VERSION,
                        "start_date": m_start.isoformat(),
                        "end_date": m_end.isoformat(),
                        "run_init_at_utc": "",
                        "nominal_lead_hours": -1,
                        "fields": fields,
                    }
                    items.append(
                        {
                            "signature": _canonical_signature(sig_obj),
                            "source": "reanalysis",
                            "model": model,
                            "pointId": pt,
                            "startDate": m_start.isoformat(),
                            "endDate": m_end.isoformat(),
                            "runInitAtUtc": "",
                            "nominalLeadHours": -1,
                            "fields": fields,
                        }
                    )
            if len(items) > 100:
                warnings.append(
                    f"Plano grande ({len(items)} blocos mensais). Recomendado executar por lotes menores."
                )
        elif profile == "previsoes":
            src = str(spec.get("source") or "fixed_lead_forecast").strip()
            if src not in ("fixed_lead_forecast", "stitched_forecast"):
                raise ArchiveValidationError("Para 'previsoes', use source 'fixed_lead_forecast' ou 'stitched_forecast'.")
            model = str(spec.get("model") or "gfs_global").strip()
            if model not in ARCHIVE_SOURCES[src].models:
                raise ArchiveValidationError(f"Modelo inválido para {src}: {model}")
            start = _parse_iso_date(str(spec.get("startDate") or "2026-06-01"), "startDate")
            end = _parse_iso_date(str(spec.get("endDate") or "2026-06-30"), "endDate")
            months = _split_months(start, end)
            leads = spec.get("leads") or ([24, 48, 72] if src == "fixed_lead_forecast" else [-1])
            if src == "fixed_lead_forecast":
                leads = sorted({int(lh) for lh in leads})
                for lh in leads:
                    if lh not in (24, 48, 72, 96, 120, 144, 168):
                        raise ArchiveValidationError(f"Antecedência nominal inválida: {lh}h (use múltiplos de 24 até 168).")
            else:
                leads = [-1]
            for pt in points:
                for lh in leads:
                    for m_start, m_end in months:
                        sig_obj = {
                            "source": src,
                            "model": model,
                            "point_id": pt,
                            "lat": POINTS[pt].latitude,
                            "lon": POINTS[pt].longitude,
                            "config_version": CONFIG_VERSION,
                            "adapter_version": ARCHIVE_ADAPTER_VERSION,
                            "start_date": m_start.isoformat(),
                            "end_date": m_end.isoformat(),
                            "run_init_at_utc": "",
                            "nominal_lead_hours": lh,
                            "fields": fields,
                        }
                        items.append(
                            {
                                "signature": _canonical_signature(sig_obj),
                                "source": src,
                                "model": model,
                                "pointId": pt,
                                "startDate": m_start.isoformat(),
                                "endDate": m_end.isoformat(),
                                "runInitAtUtc": "",
                                "nominalLeadHours": lh,
                                "fields": fields,
                            }
                        )
        else:  # rodadas
            model = str(spec.get("model") or "ecmwf_ifs").strip()
            if model not in ARCHIVE_SOURCES["single_run_forecast"].models:
                raise ArchiveValidationError(f"Modelo inválido para rodadas: {model}")
            run_raw = str(spec.get("runInitAtUtc") or "").strip()
            if not run_raw:
                raise ArchiveValidationError("Parâmetro obrigatório 'runInitAtUtc' (UTC) ausente.")
            run_dt = parse_utc(run_raw)
            run_norm = format_utc(run_dt)
            for pt in points:
                sig_obj = {
                    "source": "single_run_forecast",
                    "model": model,
                    "point_id": pt,
                    "lat": POINTS[pt].latitude,
                    "lon": POINTS[pt].longitude,
                    "config_version": CONFIG_VERSION,
                    "adapter_version": ARCHIVE_ADAPTER_VERSION,
                    "start_date": "",
                    "end_date": "",
                    "run_init_at_utc": run_norm,
                    "nominal_lead_hours": -1,
                    "fields": fields,
                }
                items.append(
                    {
                        "signature": _canonical_signature(sig_obj),
                        "source": "single_run_forecast",
                        "model": model,
                        "pointId": pt,
                        "startDate": "",
                        "endDate": "",
                        "runInitAtUtc": run_norm,
                        "nominalLeadHours": -1,
                        "fields": fields,
                    }
                )

        return profile, items, warnings

    def preview_plan(self, spec: dict[str, Any], now_utc: datetime | None = None) -> dict[str, Any]:
        """Simula o plano sem fazer chamadas HTTP ou gravações no banco."""
        now = now_utc or utc_now()
        profile, items, warnings = self._build_plan_items(spec)

        sigs = [it["signature"] for it in items]
        existing_done: set[str] = set()
        if sigs and self.repo.db_path.exists():
            conn = self.repo.connect()
            try:
                placeholders = ",".join("?" for _ in sigs)
                rows = conn.execute(
                    f"SELECT signature FROM import_chunks WHERE signature IN ({placeholders}) AND status IN ('completed', 'no_data')",
                    sigs,
                ).fetchall()
                existing_done = {str(r["signature"]) for r in rows}
            except sqlite3.Error:
                existing_done = set()
            finally:
                conn.close()

        for it in items:
            it["alreadyCompleted"] = it["signature"] in existing_done

        pending = sum(1 for it in items if not it["alreadyCompleted"])
        reused = len(items) - pending
        disk = self.repo.check_disk_space() if self.repo.db_path.parent.exists() else {"freeBytes": 0, "minFreeBytes": self.settings.min_free_bytes}
        usage = self.repo.get_budget_usage(now) if self.repo.db_path.exists() else {"dailyUsed": 0, "monthlyUsed": 0}
        avail_for_archive = max(
            0, self.settings.daily_request_limit - COLLECTOR_RESERVED_DAILY_MARGIN - usage["dailyUsed"]
        )
        if pending > avail_for_archive:
            warnings.append(
                f"Orçamento diário disponível para arquivo ({avail_for_archive}) menor que os blocos pendentes ({pending}); o worker pausará até liberar cota."
            )

        plan_sig = _canonical_signature({"profile": profile, "items": sorted(sigs)})
        return {
            "planSignature": plan_sig,
            "profile": profile,
            "points": sorted({it["pointId"] for it in items}),
            "items": items,
            "totalChunks": len(items),
            "pendingChunks": pending,
            "reusedChunks": reused,
            "estimatedRequests": pending,
            "estimatedWeightedCost": round(pending * 1.0, 2),
            "freeBytes": int(disk.get("freeBytes", 0)),
            "minFreeBytes": int(disk.get("minFreeBytes", self.settings.min_free_bytes)),
            "budget": {
                "dailyUsed": int(usage["dailyUsed"]),
                "dailyLimit": self.settings.daily_request_limit,
                "reservedForCollector": COLLECTOR_RESERVED_DAILY_MARGIN,
                "availableForArchive": avail_for_archive,
            },
            "warnings": warnings,
        }

    # ---------- Criação e gestão de jobs ----------

    def create_job(
        self,
        spec: dict[str, Any],
        idempotency_key: str | None = None,
        status: str = "queued",
        now_utc: datetime | None = None,
    ) -> tuple[dict[str, Any], bool]:
        self.repo.migrate()
        now = now_utc or utc_now()
        preview = self.preview_plan(spec, now_utc=now)
        idem = (idempotency_key or spec.get("idempotencyKey") or "").strip() or None

        conn = self.repo.connect()
        try:
            if idem is not None:
                existing = conn.execute(
                    "SELECT * FROM import_jobs WHERE idempotency_key = ?", (idem,)
                ).fetchone()
                if existing is not None:
                    return self._format_job(conn, existing, include_chunks=True), False

            job_id = f"job-{now.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
            sources = sorted({it["source"] for it in preview["items"]})
            now_str = format_utc(now)

            # Reutiliza chunks já concluídos sem duplicar chamadas
            pending_items = [it for it in preview["items"] if not it["alreadyCompleted"]]
            job_status = "completed" if preview["totalChunks"] > 0 and not pending_items else status

            with conn:
                conn.execute(
                    """
                    INSERT INTO import_jobs (
                        id, idempotency_key, plan_signature, profile, origin_sources_json,
                        status, plan_json, progress_json, budget_json, requested_by,
                        created_at_utc, finished_at_utc, version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'local', ?, ?, 1)
                    """,
                    (
                        job_id,
                        idem,
                        preview["planSignature"],
                        preview["profile"],
                        json.dumps(sources, ensure_ascii=False),
                        job_status,
                        json.dumps(preview, ensure_ascii=False),
                        json.dumps({"reusedChunks": preview["reusedChunks"]}, ensure_ascii=False),
                        json.dumps({"httpRequests": 0, "bytesRaw": 0, "bytesCompressed": 0}),
                        now_str,
                        now_str if job_status == "completed" else None,
                    ),
                )
                for it in pending_items:
                    chunk_id = f"chk-{uuid.uuid4().hex[:12]}"
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO import_chunks (
                            id, job_id, signature, source, model, point_id,
                            start_date, end_date, run_init_at_utc, fields_json,
                            nominal_lead_hours, status, updated_at_utc
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                        """,
                        (
                            chunk_id,
                            job_id,
                            it["signature"],
                            it["source"],
                            it["model"],
                            it["pointId"],
                            it["startDate"],
                            it["endDate"],
                            it["runInitAtUtc"],
                            json.dumps(it["fields"], ensure_ascii=False),
                            int(it["nominalLeadHours"]),
                            now_str,
                        ),
                    )
            row = conn.execute("SELECT * FROM import_jobs WHERE id = ?", (job_id,)).fetchone()
            return self._format_job(conn, row, include_chunks=True), True
        finally:
            conn.close()

    def _format_job(
        self, conn: sqlite3.Connection, row: sqlite3.Row, include_chunks: bool = False
    ) -> dict[str, Any]:
        job_id = str(row["id"])
        plan = json.loads(row["plan_json"])
        budget = json.loads(row["budget_json"])
        chunk_rows = conn.execute(
            "SELECT * FROM import_chunks WHERE job_id = ? ORDER BY source, model, point_id, start_date, run_init_at_utc",
            (job_id,),
        ).fetchall()

        reused = int(plan.get("reusedChunks", 0))
        completed = sum(1 for c in chunk_rows if c["status"] in ("completed", "no_data"))
        failed = sum(1 for c in chunk_rows if c["status"] in ("failed", "unsupported"))
        pending = sum(1 for c in chunk_rows if c["status"] in ("pending", "running"))
        waiting_quota = sum(1 for c in chunk_rows if c["status"] == "waiting_quota")

        out: dict[str, Any] = {
            "id": job_id,
            "idempotencyKey": row["idempotency_key"],
            "planSignature": str(row["plan_signature"]),
            "profile": str(row["profile"]),
            "status": str(row["status"]),
            "progress": {
                "totalChunks": len(chunk_rows) + reused,
                "completedChunks": completed + reused,
                "reusedChunks": reused,
                "failedChunks": failed,
                "pendingChunks": pending,
                "waitingQuotaChunks": waiting_quota,
                "validValues": sum(int(c["valid_count"]) for c in chunk_rows),
                "nullValues": sum(int(c["null_count"]) for c in chunk_rows),
                "invalidValues": sum(int(c["invalid_count"]) for c in chunk_rows),
                "duplicateValues": sum(int(c["duplicate_count"]) for c in chunk_rows),
                "revisedValues": sum(int(c["revised_count"]) for c in chunk_rows),
            },
            "budget": {
                "httpRequests": int(budget.get("httpRequests", 0)),
                "bytesRaw": int(budget.get("bytesRaw", 0)),
                "bytesCompressed": int(budget.get("bytesCompressed", 0)),
            },
            "errorSummary": row["error_summary"],
            "createdAtUtc": str(row["created_at_utc"]),
            "startedAtUtc": row["started_at_utc"],
            "finishedAtUtc": row["finished_at_utc"],
        }
        if include_chunks:
            out["chunks"] = [
                {
                    "id": str(c["id"]),
                    "signature": str(c["signature"]),
                    "source": str(c["source"]),
                    "model": str(c["model"]),
                    "pointId": str(c["point_id"]),
                    "startDate": str(c["start_date"]),
                    "endDate": str(c["end_date"]),
                    "runInitAtUtc": str(c["run_init_at_utc"]),
                    "nominalLeadHours": int(c["nominal_lead_hours"]),
                    "fields": json.loads(c["fields_json"]),
                    "status": str(c["status"]),
                    "attempts": int(c["attempts"]),
                    "httpStatus": c["http_status"],
                    "validCount": int(c["valid_count"]),
                    "nullCount": int(c["null_count"]),
                    "invalidCount": int(c["invalid_count"]),
                    "errorType": c["error_type"],
                    "errorMessage": c["error_message"],
                    "nextRetryAtUtc": c["next_retry_at_utc"],
                }
                for c in chunk_rows
            ]
        return out

    def list_jobs(self, limit: int = 25) -> dict[str, Any]:
        self.repo.migrate()
        safe_limit = max(1, min(100, int(limit)))
        conn = self.repo.connect()
        try:
            total = int(conn.execute("SELECT COUNT(*) FROM import_jobs").fetchone()[0])
            rows = conn.execute(
                "SELECT * FROM import_jobs ORDER BY created_at_utc DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
            items = [self._format_job(conn, r, include_chunks=False) for r in rows]
            return {"items": items, "totalCount": total}
        finally:
            conn.close()

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        self.repo.migrate()
        conn = self.repo.connect()
        try:
            row = conn.execute("SELECT * FROM import_jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            return self._format_job(conn, row, include_chunks=True)
        finally:
            conn.close()

    def transition_job(self, job_id: str, action: str, now_utc: datetime | None = None) -> dict[str, Any]:
        """Aplica transições válidas: pause, resume, cancel."""
        now_str = format_utc(now_utc or utc_now())
        conn = self.repo.connect()
        try:
            row = conn.execute("SELECT * FROM import_jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                raise ArchiveValidationError("Job de importação não encontrado.")
            current = str(row["status"])

            if action == "pause":
                if current not in ("planned", "queued", "running", "waiting_quota"):
                    raise ArchiveConflictError(f"Não é possível pausar job no estado '{current}'.")
                with conn:
                    conn.execute("UPDATE import_jobs SET status = 'paused' WHERE id = ?", (job_id,))
            elif action == "resume":
                if current not in ("planned", "paused", "waiting_quota", "partial", "failed"):
                    raise ArchiveConflictError(f"Não é possível retomar job no estado '{current}'.")
                with conn:
                    conn.execute(
                        "UPDATE import_jobs SET status = 'queued', finished_at_utc = NULL WHERE id = ?",
                        (job_id,),
                    )
                    conn.execute(
                        """
                        UPDATE import_chunks
                        SET status = 'pending', next_retry_at_utc = NULL, updated_at_utc = ?
                        WHERE job_id = ? AND status IN ('waiting_quota', 'failed')
                        """,
                        (now_str, job_id),
                    )
            elif action == "cancel":
                if current in ("completed", "cancelled"):
                    raise ArchiveConflictError(f"Job já está em estado terminal '{current}'.")
                with conn:
                    conn.execute(
                        "UPDATE import_jobs SET status = 'cancelled', finished_at_utc = ? WHERE id = ?",
                        (now_str, job_id),
                    )
                    conn.execute(
                        """
                        UPDATE import_chunks
                        SET status = 'cancelled', updated_at_utc = ?
                        WHERE job_id = ? AND status IN ('pending', 'waiting_quota', 'running')
                        """,
                        (now_str, job_id),
                    )
            else:
                raise ArchiveValidationError(f"Ação inválida: {action}")

            updated = conn.execute("SELECT * FROM import_jobs WHERE id = ?", (job_id,)).fetchone()
            return self._format_job(conn, updated, include_chunks=True)
        finally:
            conn.close()

    # ---------- Cobertura, séries, resumos e exportação ----------

    def get_coverage(
        self,
        point_id: str | None = None,
        source: str | None = None,
        model: str | None = None,
        from_date: str | None = None,
        to_date: str | None = None,
    ) -> dict[str, Any]:
        self.repo.migrate()
        clauses: list[str] = []
        params: list[Any] = []
        if point_id:
            clauses.append("s.point_id = ?")
            params.append(point_id)
        if source:
            clauses.append("s.source = ?")
            params.append(source)
        if model:
            clauses.append("s.model = ?")
            params.append(model)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = self.repo.connect()
        try:
            s_rows = conn.execute(
                f"SELECT * FROM archive_series s {where} ORDER BY s.source, s.model, s.point_id, s.variable, s.nominal_lead_hours",
                params,
            ).fetchall()

            items = []
            for s in s_rows:
                val_clauses = ["series_id = ?", "is_current = 1"]
                val_params: list[Any] = [str(s["id"])]
                if from_date:
                    val_clauses.append("valid_at_utc >= ?")
                    val_params.append(f"{from_date}T00:00:00Z")
                if to_date:
                    val_clauses.append("valid_at_utc <= ?")
                    val_params.append(f"{to_date}T23:59:59Z")
                rows = conn.execute(
                    f"SELECT valid_at_utc, quality FROM archive_values WHERE {' AND '.join(val_clauses)} ORDER BY valid_at_utc",
                    val_params,
                ).fetchall()

                if not rows:
                    items.append(
                        {
                            "seriesId": str(s["id"]),
                            "source": str(s["source"]),
                            "model": str(s["model"]),
                            "pointId": str(s["point_id"]),
                            "variable": str(s["variable"]),
                            "unit": str(s["unit"]),
                            "nominalLeadHours": int(s["nominal_lead_hours"]),
                            "runInitAtUtc": str(s["run_init_at_utc"]),
                            "windowStartUtc": f"{from_date}T00:00:00Z" if from_date else None,
                            "windowEndUtc": f"{to_date}T23:59:59Z" if to_date else None,
                            "expectedHours": 0,
                            "validUniqueHours": 0,
                            "nullHours": 0,
                            "missingAxisHours": 0,
                            "invalidHours": 0,
                            "duplicateCount": 0,
                            "coveragePct": None,
                            "statusLabel": "nao_aplicavel",
                            "sameCellWarning": bool(s["same_cell_warning"]),
                            "gaps": [],
                        }
                    )
                    continue

                w_start_dt = parse_utc(str(rows[0]["valid_at_utc"]))
                w_end_dt = parse_utc(str(rows[-1]["valid_at_utc"]))
                if from_date and str(s["source"]) != "single_run_forecast":
                    w_start_dt = parse_utc(f"{from_date}T00:00:00Z")
                if to_date and str(s["source"]) != "single_run_forecast":
                    w_end_dt = parse_utc(f"{to_date}T23:00:00Z")

                expected_hours: list[str] = []
                cur = w_start_dt
                while cur <= w_end_dt:
                    expected_hours.append(format_utc(cur))
                    cur += timedelta(hours=1)

                valid_set = {str(r["valid_at_utc"]) for r in rows if r["quality"] == "ok"}
                null_count = sum(1 for r in rows if r["quality"] == "null")
                invalid_count = sum(
                    1 for r in rows if r["quality"] not in ("ok", "null")
                )
                present_set = {str(r["valid_at_utc"]) for r in rows}
                missing_axis = sum(1 for h in expected_hours if h not in present_set)
                expected_n = len(expected_hours)
                cov_pct = round(100.0 * len(valid_set) / expected_n, 2) if expected_n > 0 else None

                if cov_pct is None:
                    label = "nao_aplicavel"
                elif cov_pct == 0.0:
                    label = "sem_dados"
                elif cov_pct >= 99.99:
                    label = "completo"
                else:
                    label = "parcial"

                items.append(
                    {
                        "seriesId": str(s["id"]),
                        "source": str(s["source"]),
                        "model": str(s["model"]),
                        "pointId": str(s["point_id"]),
                        "variable": str(s["variable"]),
                        "unit": str(s["unit"]),
                        "nominalLeadHours": int(s["nominal_lead_hours"]),
                        "runInitAtUtc": str(s["run_init_at_utc"]),
                        "windowStartUtc": expected_hours[0] if expected_hours else None,
                        "windowEndUtc": expected_hours[-1] if expected_hours else None,
                        "expectedHours": expected_n,
                        "validUniqueHours": len(valid_set),
                        "nullHours": null_count,
                        "missingAxisHours": missing_axis,
                        "invalidHours": invalid_count,
                        "duplicateCount": 0,
                        "coveragePct": cov_pct,
                        "statusLabel": label,
                        "sameCellWarning": bool(s["same_cell_warning"]),
                        "gaps": _compute_gaps(valid_set, expected_hours),
                    }
                )
            return {"items": items}
        finally:
            conn.close()

    def get_series_values(
        self,
        point_id: str,
        source: str,
        model: str,
        variable: str,
        from_date: str | None = None,
        to_date: str | None = None,
        lead_hours: int = -1,
        run_init_at_utc: str = "",
        limit: int = 200,
        offset: int = 0,
    ) -> dict[str, Any]:
        self.repo.migrate()
        safe_limit = max(1, min(1000, int(limit)))
        safe_offset = max(0, int(offset))
        conn = self.repo.connect()
        try:
            s_row = conn.execute(
                """
                SELECT * FROM archive_series
                WHERE point_id = ? AND source = ? AND model = ? AND variable = ?
                  AND nominal_lead_hours = ? AND run_init_at_utc = ?
                LIMIT 1
                """,
                (point_id, source, model, variable, int(lead_hours), run_init_at_utc),
            ).fetchone()
            if s_row is None:
                return {"series": None, "items": [], "totalCount": 0, "limit": safe_limit, "offset": safe_offset}

            clauses = ["series_id = ?", "is_current = 1"]
            params: list[Any] = [str(s_row["id"])]
            if from_date:
                clauses.append("valid_at_utc >= ?")
                params.append(f"{from_date}T00:00:00Z")
            if to_date:
                clauses.append("valid_at_utc <= ?")
                params.append(f"{to_date}T23:59:59Z")
            where = " AND ".join(clauses)

            total = int(
                conn.execute(f"SELECT COUNT(*) FROM archive_values WHERE {where}", params).fetchone()[0]
            )
            rows = conn.execute(
                f"""
                SELECT valid_at_utc, interval_start_utc, interval_end_utc, value,
                       quality, revision, payload_sha256, imported_at_utc
                FROM archive_values
                WHERE {where}
                ORDER BY valid_at_utc ASC
                LIMIT ? OFFSET ?
                """,
                (*params, safe_limit, safe_offset),
            ).fetchall()

            return {
                "series": {
                    "id": str(s_row["id"]),
                    "source": str(s_row["source"]),
                    "model": str(s_row["model"]),
                    "pointId": str(s_row["point_id"]),
                    "variable": str(s_row["variable"]),
                    "unit": str(s_row["unit"]),
                    "aggregation": str(s_row["aggregation"]),
                    "nominalLeadHours": int(s_row["nominal_lead_hours"]),
                    "runInitAtUtc": str(s_row["run_init_at_utc"]),
                    "returnedLat": s_row["returned_lat"],
                    "returnedLon": s_row["returned_lon"],
                    "elevationM": s_row["elevation_m"],
                    "sameCellWarning": bool(s_row["same_cell_warning"]),
                    "isRetrospective": True,
                },
                "items": [
                    {
                        "validAtUtc": str(r["valid_at_utc"]),
                        "intervalStartUtc": str(r["interval_start_utc"]),
                        "intervalEndUtc": str(r["interval_end_utc"]),
                        "value": r["value"],
                        "quality": str(r["quality"]),
                        "revision": int(r["revision"]),
                        "payloadSha256": r["payload_sha256"],
                        "importedAtUtc": str(r["imported_at_utc"]),
                    }
                    for r in rows
                ],
                "totalCount": total,
                "limit": safe_limit,
                "offset": safe_offset,
            }
        finally:
            conn.close()

    def get_summary(
        self,
        point_id: str,
        source: str,
        model: str,
        variable: str,
        from_date: str | None = None,
        to_date: str | None = None,
        group: str = "daily",
        tz_name: str = "America/Sao_Paulo",
        lead_hours: int = -1,
        run_init_at_utc: str = "",
    ) -> dict[str, Any]:
        spec = VARIABLES.get(variable)
        if spec is None:
            raise ArchiveValidationError(f"Variável inválida: {variable}")
        if spec.is_angular:
            raise ArchiveValidationError(
                "Resumo agregado (média aritmética) não é permitido para direção angular do vento."
            )
        if group not in ("daily", "monthly"):
            raise ArchiveValidationError("Parâmetro 'group' deve ser 'daily' ou 'monthly'.")

        data = self.get_series_values(
            point_id=point_id,
            source=source,
            model=model,
            variable=variable,
            from_date=from_date,
            to_date=to_date,
            lead_hours=lead_hours,
            run_init_at_utc=run_init_at_utc,
            limit=1000,
            offset=0,
        )
        buckets: dict[str, list[dict[str, Any]]] = {}
        is_precip = spec.temporal_meaning != "instant"
        use_utc = tz_name.upper() == "UTC"

        for row in data["items"]:
            dt = parse_utc(row["validAtUtc"])
            if use_utc:
                day_key = dt.strftime("%Y-%m-%d")
            else:
                day_key = local_date_key(dt, is_precipitation_end=is_precip)
            b_key = day_key if group == "daily" else day_key[:7]
            buckets.setdefault(b_key, []).append(row)

        items = []
        for b_key in sorted(buckets):
            rows = buckets[b_key]
            valid_vals = [float(r["value"]) for r in rows if r["quality"] == "ok" and r["value"] is not None]
            if group == "daily":
                expected_n = 24
            else:
                y, m = int(b_key[:4]), int(b_key[5:7])
                expected_n = calendar.monthrange(y, m)[1] * 24
            cov_pct = round(100.0 * len(valid_vals) / expected_n, 2) if expected_n else None
            is_partial = len(valid_vals) < expected_n
            allow_sum = variable == "precipitation"
            items.append(
                {
                    "bucket": b_key,
                    "expectedHours": expected_n,
                    "validUniqueHours": len(valid_vals),
                    "coveragePct": cov_pct,
                    "isPartial": is_partial,
                    "sum": round(sum(valid_vals), 3) if (allow_sum and valid_vals) else None,
                    "min": min(valid_vals) if valid_vals else None,
                    "mean": round(sum(valid_vals) / len(valid_vals), 3) if valid_vals else None,
                    "max": max(valid_vals) if valid_vals else None,
                    "label": "Subtotal parcial" if is_partial else "Completo",
                }
            )

        return {
            "pointId": point_id,
            "source": source,
            "model": model,
            "variable": variable,
            "unit": spec.unit,
            "group": group,
            "timezone": "UTC" if use_utc else "America/Sao_Paulo",
            "items": items,
        }

    def export_data(
        self,
        fmt: str = "json",
        job_id: str | None = None,
        point_id: str | None = None,
        source: str | None = None,
        model: str | None = None,
        variable: str | None = None,
        from_date: str | None = None,
        to_date: str | None = None,
    ) -> tuple[str, str]:
        """Exporta CSV longo UTF-8 (sanitizado) ou JSON versionado."""
        self.repo.migrate()
        clauses = ["v.is_current = 1"]
        params: list[Any] = []
        if job_id:
            clauses.append("c.job_id = ?")
            params.append(job_id)
        if point_id:
            clauses.append("s.point_id = ?")
            params.append(point_id)
        if source:
            clauses.append("s.source = ?")
            params.append(source)
        if model:
            clauses.append("s.model = ?")
            params.append(model)
        if variable:
            clauses.append("s.variable = ?")
            params.append(variable)
        if from_date:
            clauses.append("v.valid_at_utc >= ?")
            params.append(f"{from_date}T00:00:00Z")
        if to_date:
            clauses.append("v.valid_at_utc <= ?")
            params.append(f"{to_date}T23:59:59Z")

        where = " AND ".join(clauses)
        conn = self.repo.connect()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    s.source, s.model, s.point_id, s.returned_lat, s.returned_lon,
                    s.elevation_m, s.variable, s.unit, s.aggregation,
                    s.nominal_lead_hours, s.run_init_at_utc,
                    v.valid_at_utc, v.interval_start_utc, v.interval_end_utc,
                    v.value, v.quality, v.revision, v.payload_sha256, v.imported_at_utc
                FROM archive_values v
                JOIN archive_series s ON s.id = v.series_id
                LEFT JOIN import_chunks c ON c.id = v.chunk_id
                WHERE {where}
                ORDER BY s.source, s.model, s.point_id, s.variable, v.valid_at_utc ASC
                LIMIT 50000
                """,
                params,
            ).fetchall()
        finally:
            conn.close()

        items = [
            {
                "source": str(r["source"]),
                "origin": "retrospective",
                "model": str(r["model"]),
                "pointId": str(r["point_id"]),
                "returnedLat": r["returned_lat"],
                "returnedLon": r["returned_lon"],
                "elevationM": r["elevation_m"],
                "variable": str(r["variable"]),
                "unit": str(r["unit"]),
                "aggregation": str(r["aggregation"]),
                "nominalLeadHours": int(r["nominal_lead_hours"]) if int(r["nominal_lead_hours"]) >= 0 else None,
                "runInitAtUtc": str(r["run_init_at_utc"]) or None,
                "validAtUtc": str(r["valid_at_utc"]),
                "intervalStartUtc": str(r["interval_start_utc"]),
                "intervalEndUtc": str(r["interval_end_utc"]),
                "value": r["value"],
                "quality": str(r["quality"]),
                "revision": int(r["revision"]),
                "payloadSha256": r["payload_sha256"],
                "importedAtUtc": str(r["imported_at_utc"]),
            }
            for r in rows
        ]

        if fmt.lower() == "csv":
            buf = io.StringIO()
            fieldnames = [
                "source", "origin", "model", "pointId", "returnedLat", "returnedLon",
                "elevationM", "variable", "unit", "aggregation", "nominalLeadHours",
                "runInitAtUtc", "validAtUtc", "intervalStartUtc", "intervalEndUtc",
                "value", "quality", "revision", "payloadSha256", "importedAtUtc",
            ]
            writer = csv.DictWriter(buf, fieldnames=fieldnames)
            writer.writeheader()
            for item in items:
                writer.writerow({k: sanitize_csv_cell(item[k]) for k in fieldnames})
            return buf.getvalue(), "text/csv; charset=utf-8"

        payload = {
            "schemaVersion": SCHEMA_VERSION,
            "appVersion": APP_VERSION,
            "origin": "retrospective",
            "exportedAtUtc": format_utc(utc_now()),
            "count": len(items),
            "attributions": ATTRIBUTIONS,
            "items": items,
        }
        return json.dumps(payload, indent=2, ensure_ascii=False), "application/json; charset=utf-8"


class ArchiveWorker:
    """Worker persistente em fila única (1 requisição por vez, prioridade ao coletor)."""

    def __init__(
        self,
        repo: Repository,
        settings: Settings,
        transport: HttpTransport | None = None,
        clock: Callable[[], datetime] = utc_now,
        sleep_fn: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self.repo = repo
        self.settings = settings
        self.transport: HttpTransport = transport or UrllibTransport()
        self.clock = clock
        self.sleep_fn = sleep_fn
        self.rng = rng or random.Random()
        self.max_retries = 2

    def _claim_next_chunk(self, owner_id: str, now_utc: datetime) -> sqlite3.Row | None:
        now_str = format_utc(now_utc)
        expires_str = format_utc(now_utc + timedelta(seconds=300))
        conn = self.repo.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                """
                SELECT c.*
                FROM import_chunks c
                JOIN import_jobs j ON j.id = c.job_id
                WHERE j.status IN ('queued', 'running')
                  AND (
                    c.status = 'pending'
                    OR (c.status = 'running' AND c.lease_expires_at_utc <= ?)
                  )
                  AND (c.next_retry_at_utc IS NULL OR c.next_retry_at_utc <= ?)
                ORDER BY j.created_at_utc ASC, c.source, c.model, c.point_id, c.start_date
                LIMIT 1
                """,
                (now_str, now_str),
            ).fetchone()
            if row is None:
                conn.execute("COMMIT;")
                return None
            conn.execute(
                """
                UPDATE import_chunks
                SET status = 'running', lease_owner = ?, lease_expires_at_utc = ?,
                    attempts = attempts + 1, updated_at_utc = ?
                WHERE id = ?
                """,
                (owner_id, expires_str, now_str, str(row["id"])),
            )
            conn.execute(
                """
                UPDATE import_jobs
                SET status = 'running', started_at_utc = COALESCE(started_at_utc, ?)
                WHERE id = ?
                """,
                (now_str, str(row["job_id"])),
            )
            conn.execute("COMMIT;")
            return conn.execute(
                "SELECT * FROM import_chunks WHERE id = ?", (str(row["id"]),)
            ).fetchone()
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def _persist_chunk_result(
        self,
        chunk: sqlite3.Row,
        owner_id: str,
        raw_body: bytes,
        media_type: str,
        http_status: int,
        parsed: dict[str, Any],
        now_utc: datetime,
    ) -> dict[str, int]:
        """Persiste payload deduplicado, séries e valores (preservando revisões anteriores)."""
        digest = sha256_bytes(raw_body)
        compressed = gzip.compress(raw_body, mtime=0)
        now_str = format_utc(now_utc)
        chunk_id = str(chunk["id"])
        source = str(chunk["source"])
        model = str(chunk["model"])
        point_id = str(chunk["point_id"])
        lead_h = int(chunk["nominal_lead_hours"])
        run_init = str(chunk["run_init_at_utc"])

        valid_cnt = 0
        null_cnt = 0
        invalid_cnt = 0
        dup_cnt = 0
        rev_cnt = 0

        conn = self.repo.connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cur_row = conn.execute(
                "SELECT lease_owner FROM import_chunks WHERE id = ?", (chunk_id,)
            ).fetchone()
            if cur_row is None or cur_row["lease_owner"] != owner_id:
                conn.execute("ROLLBACK;")
                raise ArchiveConflictError("Trava do bloco perdida antes do commit.")

            existing_p = conn.execute(
                "SELECT sha256 FROM payloads WHERE sha256 = ?", (digest,)
            ).fetchone()
            comp_added = 0
            if existing_p is None:
                conn.execute(
                    """
                    INSERT INTO payloads (
                        sha256, content_gzip, raw_bytes, compressed_bytes, media_type, inserted_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (digest, compressed, len(raw_body), len(compressed), media_type, now_str),
                )
                comp_added = len(compressed)

            r_lat = parsed.get("returned_lat")
            r_lon = parsed.get("returned_lon")
            elev = parsed.get("elevation_m")

            # Verifica se outro ponto já caiu na mesma célula para mesma fonte/modelo
            other_cell = None
            if r_lat is not None and r_lon is not None:
                other_cell = conn.execute(
                    """
                    SELECT id FROM archive_series
                    WHERE source = ? AND model = ? AND point_id != ?
                      AND ABS(returned_lat - ?) < 0.0001
                      AND ABS(returned_lon - ?) < 0.0001
                    LIMIT 1
                    """,
                    (source, model, point_id, r_lat, r_lon),
                ).fetchone()
            same_cell_flag = 1 if other_cell is not None else 0

            any_ok_in_chunk = False
            for var, info in parsed["series"].items():
                if not info.get("field_ok", False):
                    continue
                logical_key = f"{source}|{model}|{point_id}|{var}|{lead_h}|{run_init}"
                spec = VARIABLES.get(var)
                unit = str(info.get("unit") or (spec.unit if spec else ""))
                agg = spec.aggregation if spec else "unknown"

                s_row = conn.execute(
                    "SELECT id FROM archive_series WHERE logical_key = ?", (logical_key,)
                ).fetchone()
                if s_row is None:
                    series_id = f"aser-{uuid.uuid4().hex[:14]}"
                    conn.execute(
                        """
                        INSERT INTO archive_series (
                            id, logical_key, point_id, point_config_version,
                            returned_lat, returned_lon, elevation_m, same_cell_warning,
                            source, model, variable, unit, aggregation,
                            nominal_lead_hours, run_init_at_utc, adapter_version, created_at_utc
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            series_id, logical_key, point_id, CONFIG_VERSION,
                            r_lat, r_lon, elev, same_cell_flag,
                            source, model, var, unit, agg,
                            lead_h, run_init, ARCHIVE_ADAPTER_VERSION, now_str,
                        ),
                    )
                else:
                    series_id = str(s_row["id"])
                    if same_cell_flag:
                        conn.execute(
                            "UPDATE archive_series SET same_cell_warning = 1 WHERE id = ?",
                            (series_id,),
                        )

                if same_cell_flag and r_lat is not None and r_lon is not None:
                    conn.execute(
                        """
                        UPDATE archive_series SET same_cell_warning = 1
                        WHERE source = ? AND model = ? AND ABS(returned_lat - ?) < 0.0001
                          AND ABS(returned_lon - ?) < 0.0001
                        """,
                        (source, model, r_lat, r_lon),
                    )

                rows = info["rows"]
                for valid_str, i_start, i_end, val, qual in rows:
                    id_key = f"{logical_key}|{valid_str}"
                    if qual == "ok":
                        valid_cnt += 1
                        any_ok_in_chunk = True
                    elif qual == "null":
                        null_cnt += 1
                    else:
                        invalid_cnt += 1

                    existing_v = conn.execute(
                        "SELECT id, value, quality, revision FROM archive_values WHERE identity_key = ? AND is_current = 1",
                        (id_key,),
                    ).fetchone()

                    if existing_v is None:
                        conn.execute(
                            """
                            INSERT INTO archive_values (
                                identity_key, series_id, valid_at_utc, interval_start_utc,
                                interval_end_utc, value, quality, revision, is_current,
                                chunk_id, payload_sha256, imported_at_utc
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, ?)
                            """,
                            (id_key, series_id, valid_str, i_start, i_end, val, qual, chunk_id, digest, now_str),
                        )
                    else:
                        same_val = existing_v["value"] == val and existing_v["quality"] == qual
                        if same_val:
                            dup_cnt += 1
                            continue
                        # Resposta incompleta (null) não apaga valor válido anterior
                        if qual != "ok" and existing_v["quality"] == "ok":
                            continue
                        # Correção legítima -> cria nova revisão preservando a anterior
                        next_rev = int(existing_v["revision"]) + 1
                        conn.execute(
                            "UPDATE archive_values SET is_current = 0 WHERE id = ?",
                            (int(existing_v["id"]),),
                        )
                        conn.execute(
                            """
                            INSERT INTO archive_values (
                                identity_key, series_id, valid_at_utc, interval_start_utc,
                                interval_end_utc, value, quality, revision, is_current,
                                chunk_id, payload_sha256, imported_at_utc
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                            """,
                            (id_key, series_id, valid_str, i_start, i_end, val, qual, next_rev, chunk_id, digest, now_str),
                        )
                        rev_cnt += 1

                # Registra capacidade confirmada ou sem dados
                cap_id = f"{source}|{model}|{var}|{lead_h}"
                cap_status = "confirmed" if any(r[4] == "ok" for r in rows) else "no_data"
                first_v = rows[0][0] if rows else None
                last_v = rows[-1][0] if rows else None
                conn.execute(
                    """
                    INSERT INTO archive_capabilities (
                        id, source, model, variable, nominal_lead_hours,
                        verified_from_utc, verified_to_utc, status, evidence_json, checked_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        status = excluded.status,
                        verified_from_utc = COALESCE(excluded.verified_from_utc, archive_capabilities.verified_from_utc),
                        verified_to_utc = COALESCE(excluded.verified_to_utc, archive_capabilities.verified_to_utc),
                        checked_at_utc = excluded.checked_at_utc
                    """,
                    (
                        cap_id, source, model, var, lead_h, first_v, last_v, cap_status,
                        json.dumps({"sha256": digest, "httpStatus": http_status}), now_str,
                    ),
                )

            final_status = "completed" if any_ok_in_chunk else "no_data"
            conn.execute(
                """
                UPDATE import_chunks
                SET status = ?, payload_sha256 = ?, http_status = ?,
                    raw_bytes = ?, compressed_bytes = ?,
                    valid_count = ?, null_count = ?, invalid_count = ?,
                    duplicate_count = ?, revised_count = ?,
                    lease_owner = NULL, lease_expires_at_utc = NULL,
                    error_type = NULL, error_message = NULL, updated_at_utc = ?
                WHERE id = ?
                """,
                (
                    final_status, digest, http_status, len(raw_body), comp_added,
                    valid_cnt, null_cnt, invalid_cnt, dup_cnt, rev_cnt, now_str, chunk_id,
                ),
            )
            conn.execute("COMMIT;")
            return {
                "rawBytes": len(raw_body),
                "compressedBytes": comp_added,
                "valid": valid_cnt,
                "null": null_cnt,
                "invalid": invalid_cnt,
                "duplicate": dup_cnt,
                "revised": rev_cnt,
            }
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def _finalize_job_if_done(self, job_id: str, now_utc: datetime, add_req: int = 0, add_raw: int = 0, add_comp: int = 0) -> None:
        conn = self.repo.connect()
        try:
            row = conn.execute("SELECT * FROM import_jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return
            budget = json.loads(row["budget_json"])
            budget["httpRequests"] = int(budget.get("httpRequests", 0)) + add_req
            budget["bytesRaw"] = int(budget.get("bytesRaw", 0)) + add_raw
            budget["bytesCompressed"] = int(budget.get("bytesCompressed", 0)) + add_comp

            statuses = [
                str(r["status"])
                for r in conn.execute("SELECT status FROM import_chunks WHERE job_id = ?", (job_id,)).fetchall()
            ]
            current_job_status = str(row["status"])
            if current_job_status in ("paused", "cancelled"):
                new_status = current_job_status
                finished = row["finished_at_utc"]
            elif any(s == "waiting_quota" for s in statuses):
                new_status = "waiting_quota"
                finished = None
            elif any(s in ("pending", "running") for s in statuses):
                new_status = "running"
                finished = None
            elif statuses and all(s in ("completed", "no_data") for s in statuses):
                new_status = "completed"
                finished = format_utc(now_utc)
            elif any(s in ("completed", "no_data") for s in statuses):
                new_status = "partial"
                finished = format_utc(now_utc)
            else:
                new_status = "failed"
                finished = format_utc(now_utc)

            with conn:
                conn.execute(
                    "UPDATE import_jobs SET status = ?, budget_json = ?, finished_at_utc = ? WHERE id = ?",
                    (new_status, json.dumps(budget), finished, job_id),
                )
        finally:
            conn.close()

    def run_until_idle(self, max_chunks: int = 500) -> dict[str, Any]:
        """Processa a fila histórica (1 requisição por vez) até esvaziar ou pausar por cota."""
        self.repo.migrate()
        owner_id = f"archive-worker-{uuid.uuid4().hex[:10]}"
        processed = 0
        succeeded = 0
        failed = 0
        paused_quota = False

        for _ in range(max_chunks):
            now = self.clock()
            self.repo.clear_quota_pause_if_expired(now)
            state = self.repo.get_scheduler_state()
            if state.get("quota_paused_until_utc"):
                if parse_utc(str(state["quota_paused_until_utc"])) > now:
                    paused_quota = True
                    break

            # Reserva margem do orçamento compartilhado para o coletor ao vivo
            usage = self.repo.get_budget_usage(now)
            if usage["dailyUsed"] >= (self.settings.daily_request_limit - COLLECTOR_RESERVED_DAILY_MARGIN):
                paused_quota = True
                break

            chunk = self._claim_next_chunk(owner_id, now)
            if chunk is None:
                break

            chunk_id = str(chunk["id"])
            job_id = str(chunk["job_id"])
            fields = json.loads(chunk["fields_json"])
            url = build_archive_url(
                source=str(chunk["source"]),
                model=str(chunk["model"]),
                point_id=str(chunk["point_id"]),
                fields=fields,
                start_date=str(chunk["start_date"]),
                end_date=str(chunk["end_date"]),
                run_init_at_utc=str(chunk["run_init_at_utc"]),
                nominal_lead_hours=int(chunk["nominal_lead_hours"]),
            )
            _ = sanitize_url(url)

            req_count = 0
            raw_bytes = 0
            comp_bytes = 0
            resp: HttpResponse | None = None
            err_type: str | None = None
            err_msg: str | None = None

            try:
                resp = self.transport.get(url, timeout_seconds=self.settings.request_timeout_seconds)
            except (TimeoutError, urllib.error.URLError, OSError) as exc:
                err_type = "timeout" if isinstance(exc, TimeoutError) else "network_error"
                err_msg = str(exc)

            req_end = self.clock()
            req_count += 1
            self.repo.record_budget_event(
                at_utc=req_end,
                cycle_id=job_id,
                point_id=str(chunk["point_id"]),
                product=f"{chunk['source']}:{chunk['model']}",
                http_status=resp.status_code if resp else None,
            )

            processed += 1
            attempts_so_far = int(chunk["attempts"])

            if resp is None or (500 <= resp.status_code <= 599):
                failed += 1
                err_type = err_type or "server_error"
                err_msg = err_msg or f"HTTP {resp.status_code if resp else 'erro'}"
                if attempts_so_far <= self.max_retries:
                    backoff = (1.0 * attempts_so_far) + self.rng.uniform(0.1, 0.4)
                    next_at = format_utc(req_end + timedelta(seconds=backoff))
                    new_st = "pending"
                else:
                    next_at = None
                    new_st = "failed"
                conn = self.repo.connect()
                try:
                    with conn:
                        conn.execute(
                            """
                            UPDATE import_chunks
                            SET status = ?, error_type = ?, error_message = ?,
                                next_retry_at_utc = ?, http_status = ?,
                                lease_owner = NULL, lease_expires_at_utc = NULL, updated_at_utc = ?
                            WHERE id = ?
                            """,
                            (new_st, err_type, err_msg[:400], next_at, resp.status_code if resp else None, format_utc(req_end), chunk_id),
                        )
                finally:
                    conn.close()
                self._finalize_job_if_done(job_id, req_end, add_req=req_count)
                continue

            if resp.status_code == 429:
                paused_quota = True
                ra = parse_retry_after_seconds(resp.headers.get("retry-after"), now_utc=req_end)
                pause_sec = ra if ra is not None else self.settings.default_quota_pause_seconds
                pause_until = req_end + timedelta(seconds=pause_sec)
                self.repo.set_quota_pause(pause_until, f"HTTP 429 no importador ({pause_sec}s)")
                conn = self.repo.connect()
                try:
                    with conn:
                        conn.execute(
                            """
                            UPDATE import_chunks
                            SET status = 'waiting_quota', error_type = 'rate_limit',
                                error_message = ?, next_retry_at_utc = ?, http_status = 429,
                                lease_owner = NULL, lease_expires_at_utc = NULL, updated_at_utc = ?
                            WHERE id = ?
                            """,
                            (f"HTTP 429 (Retry-After={pause_sec}s)", format_utc(pause_until), format_utc(req_end), chunk_id),
                        )
                finally:
                    conn.close()
                self._finalize_job_if_done(job_id, req_end, add_req=req_count)
                break

            if resp.status_code == 400:
                failed += 1
                conn = self.repo.connect()
                try:
                    with conn:
                        conn.execute(
                            """
                            UPDATE import_chunks
                            SET status = 'unsupported', error_type = 'bad_request',
                                error_message = ?, http_status = 400,
                                lease_owner = NULL, lease_expires_at_utc = NULL, updated_at_utc = ?
                            WHERE id = ?
                            """,
                            (f"HTTP 400 em {chunk['source']}/{chunk['model']}", format_utc(req_end), chunk_id),
                        )
                finally:
                    conn.close()
                self._finalize_job_if_done(job_id, req_end, add_req=req_count)
                continue

            if not (200 <= resp.status_code < 300):
                failed += 1
                conn = self.repo.connect()
                try:
                    with conn:
                        conn.execute(
                            """
                            UPDATE import_chunks
                            SET status = 'failed', error_type = 'http_error',
                                error_message = ?, http_status = ?,
                                lease_owner = NULL, lease_expires_at_utc = NULL, updated_at_utc = ?
                            WHERE id = ?
                            """,
                            (f"HTTP {resp.status_code}", resp.status_code, format_utc(req_end), chunk_id),
                        )
                finally:
                    conn.close()
                self._finalize_job_if_done(job_id, req_end, add_req=req_count)
                continue

            parsed = parse_archive_response(
                resp.body,
                source=str(chunk["source"]),
                requested_fields=fields,
                nominal_lead_hours=int(chunk["nominal_lead_hours"]),
            )
            if not parsed["ok"]:
                failed += 1
                conn = self.repo.connect()
                try:
                    with conn:
                        conn.execute(
                            """
                            UPDATE import_chunks
                            SET status = 'failed', error_type = 'contract_error',
                                error_message = ?, http_status = ?,
                                lease_owner = NULL, lease_expires_at_utc = NULL, updated_at_utc = ?
                            WHERE id = ?
                            """,
                            ("; ".join(parsed["issues"][:3]), resp.status_code, format_utc(req_end), chunk_id),
                        )
                finally:
                    conn.close()
                self._finalize_job_if_done(job_id, req_end, add_req=req_count)
                continue

            stats = self._persist_chunk_result(
                chunk=chunk,
                owner_id=owner_id,
                raw_body=resp.body,
                media_type=resp.media_type,
                http_status=resp.status_code,
                parsed=parsed,
                now_utc=req_end,
            )
            raw_bytes += stats["rawBytes"]
            comp_bytes += stats["compressedBytes"]
            succeeded += 1
            self._finalize_job_if_done(
                job_id, req_end, add_req=req_count, add_raw=raw_bytes, add_comp=comp_bytes
            )

        return {
            "processed": processed,
            "succeeded": succeeded,
            "failed": failed,
            "pausedQuota": paused_quota,
        }
